#!/usr/bin/env python3
"""Build an experimental NAVICSR1 binary from schema-v3 routing JSON.

This is a build-time compiler, not an iPhone-side PBF parser. It uses mmap and
compiled byte regular expressions to avoid materializing the full routing
object tree. The PWA continues to use the verified JSON graph.
"""
from __future__ import annotations

import argparse
import array
import gzip
import hashlib
import json
import math
import mmap
import os
import re
import struct
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

MAGIC = b"NAVICSR1"
MAJOR_VERSION = 1
MINOR_VERSION = 0
COORDINATE_SCALE = 10_000_000
LENGTH_UNIT_FLOAT32_KM = 1
CHECKSUM_SHA256 = 1
SECTION_NAMES = (
    "longitude_e7", "latitude_e7", "node_edge_offsets", "edge_target",
    "edge_length_km", "edge_speed_kmh", "edge_flags", "edge_way_index",
    "restricted_node_ids", "restriction_offsets", "restriction_from_way",
    "restriction_to_way", "restriction_kind", "restriction_uturn",
)
SECTION_ITEM_SIZES = (4, 4, 4, 4, 4, 4, 2, 4, 4, 4, 4, 4, 1, 1)
HEADER_BASE = struct.Struct("<8sHHIIIIIIIIQIIII")

# Strict patterns match the deterministic schema-v3 collector output.
# Token counters fail closed if any top-level record changes shape/order.
SCHEMA_RE = re.compile(rb'^\{"schemaVersion":(\d+),"region":"([^"\\]*(?:\\.[^"\\]*)*)"')
NODE_RE = re.compile(rb'"(\d+)":\{"lon":(-?[0-9.eE+\-]+),"lat":(-?[0-9.eE+\-]+)\}')
EDGE_RE = re.compile(
    rb'\{"from":"(\d+)","to":"(\d+)","km":([0-9.eE+\-]+),"speed":([0-9.eE+\-]+),'
    rb'"highway":"(?:\\.|[^"\\])*","name":"(?:\\.|[^"\\])*",'
    rb'"way_id":"(\d+)","oneway":(true|false),"bridge":"([^"]*)",'
    rb'"tunnel":"([^"]*)","layer":"([^"]*)","toll":(true|false)\}'
)
TURN_RE = re.compile(
    rb'\{"fromWay":"(\d+)","toWay":"(\d+)","viaNode":"(\d+)",'
    rb'"kind":"(no|only)","restriction":"([^"]+)"\}'
)
NODE_TOKEN_RE = re.compile(rb'"lon":')
EDGE_TOKEN_RE = re.compile(rb'\{"from":')
TURN_TOKEN_RE = re.compile(rb'\{"fromWay":')


def count_top_level_array_items(data, start: int, end: int) -> int:
    """Count JSON array values without counting braces inside strings/nested values."""
    stack: list[int] = []
    in_string = False
    escaped = False
    item_started = False
    count = 0
    matching = {ord("}"): ord("{"), ord("]"): ord("[")}
    whitespace = {9, 10, 13, 32}

    for index in range(start, end):
        byte = data[index]
        if in_string:
            if escaped:
                escaped = False
            elif byte == ord("\\\\"):
                escaped = True
            elif byte == ord('"'):
                in_string = False
            continue

        if byte == ord('"'):
            if not stack and not item_started:
                count += 1
                item_started = True
            in_string = True
        elif byte in (ord("{"), ord("[")):
            if not stack and not item_started:
                count += 1
                item_started = True
            stack.append(byte)
        elif byte in (ord("}"), ord("]")):
            if not stack or stack[-1] != matching[byte]:
                raise ValueError("malformed turnRestrictions JSON nesting")
            stack.pop()
            if not stack:
                item_started = False
        elif byte == ord(",") and not stack:
            item_started = False
        elif byte in whitespace:
            continue
        elif not stack and not item_started:
            count += 1
            item_started = True

    if in_string or stack:
        raise ValueError("unterminated turnRestrictions JSON value")
    return count


def js_round(value: float) -> int:
    # ECMAScript Math.round semantics, including negative coordinates.
    return math.floor(value + 0.5)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def locate_sections(data: mmap.mmap):
    nodes_marker = b'"nodes":{'
    edges_marker = b'},"edges":['
    turns_marker = b'],"turnRestrictions":['
    nodes_start = data.find(nodes_marker)
    if nodes_start < 0:
        raise ValueError("nodes section is missing")
    nodes_start += len(nodes_marker)
    nodes_end = data.find(edges_marker, nodes_start)
    if nodes_end < 0:
        raise ValueError("nodes section terminator is missing")
    edges_start = nodes_end + len(edges_marker)
    edges_end = data.find(turns_marker, edges_start)
    if edges_end < 0:
        raise ValueError("edges section terminator is missing")
    turns_start = edges_end + len(turns_marker)
    turns_end = data.find(b"]}", turns_start)
    if turns_end < 0:
        raise ValueError("turnRestrictions section terminator is missing")
    return (nodes_start, nodes_end), (edges_start, edges_end), (turns_start, turns_end)


def write_binary(output: Path, arrays, counts, region: str, schema_version: int,
                 source_path: Path, skipped: dict[str, int], elapsed: float):
    if sys.byteorder != "little":
        raise RuntimeError("NAVICSR1 writer currently requires a little-endian host")
    for name, data, expected_size in zip(SECTION_NAMES, arrays, SECTION_ITEM_SIZES):
        if data.itemsize != expected_size:
            raise RuntimeError(f"{name}: item size {data.itemsize} != {expected_size}")

    section_count = len(arrays)
    header_size = (HEADER_BASE.size + section_count * 16 + 7) & ~7
    descriptors = []
    offset = header_size
    for data in arrays:
        offset = (offset + 7) & ~7
        byte_length = len(data) * data.itemsize
        descriptors.append((offset, byte_length))
        offset += byte_length
    total_bytes = offset

    fixed_header = HEADER_BASE.pack(
        MAGIC, MAJOR_VERSION, MINOR_VERSION, header_size, 0,
        counts["nodes"], counts["directed_edges"], counts["restricted_via_nodes"],
        counts["compiled_turn_rows"], counts["ways"], section_count, total_bytes,
        COORDINATE_SCALE, LENGTH_UNIT_FLOAT32_KM, CHECKSUM_SHA256, 0,
    )
    descriptor_bytes = b"".join(struct.pack("<QQ", start, size) for start, size in descriptors)
    header = (fixed_header + descriptor_bytes).ljust(header_size, b"\0")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    try:
        with temporary.open("wb") as stream:
            stream.write(header)
            cursor = len(header)
            for data, (start, size) in zip(arrays, descriptors):
                if cursor < start:
                    stream.write(b"\0" * (start - cursor))
                    cursor = start
                data.tofile(stream)
                cursor += size
            stream.truncate(total_bytes)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)

    payload_bytes = sum(size for _, size in descriptors)
    manifest: dict[str, Any] = {
        "format": "NAVICSR1",
        "formatVersion": f"{MAJOR_VERSION}.{MINOR_VERSION}",
        "schemaVersion": schema_version,
        "region": region,
        "headerBytes": header_size,
        "nodes": counts["nodes"],
        "directedEdges": counts["directed_edges"],
        "ways": counts["ways"],
        "turnRelationsSeen": counts["turn_relations_seen"],
        "turnRowsCompiled": counts["compiled_turn_rows"],
        "turnRelationsSkipped": counts["turn_relations_skipped"],
        "turnRelationsSkippedByReason": skipped,
        "restrictedViaNodes": counts["restricted_via_nodes"],
        "payloadBytes": payload_bytes,
        "fileBytes": output.stat().st_size,
        "sha256": sha256_file(output),
        "sourceFile": source_path.name,
        "sourceFileBytes": source_path.stat().st_size,
        "sourceSha256": sha256_file(source_path),
        "elapsedSeconds": round(elapsed, 3),
        "coordinateScale": COORDINATE_SCALE,
        "edgeLengthEncoding": "Float32 kilometres",
        "edgeSpeedEncoding": "Float32 kilometres per hour; fractional source values preserved",
        "sectionOrder": list(SECTION_NAMES),
        "sections": {
            name: {"offset": start, "bytes": size}
            for name, (start, size) in zip(SECTION_NAMES, descriptors)
        },
        "limitations": [
            "Experimental binary only; not consumed by the PWA runtime yet.",
            "Road names, route geometry and GPS spatial index are not included.",
            "Via-way and conditional turn restrictions are not encoded.",
            "Vehicle dimensions and weight restrictions are not encoded.",
            "The production JSON route graph remains authoritative.",
        ],
    }
    output.with_suffix(output.suffix + ".json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def build_csr_binary(input_path: Path, output_path: Path, *, expected_nodes=None,
                     expected_edges=None, expected_turn_relations=None,
                     strict_restrictions: bool = False):
    started = time.perf_counter()
    temporary_json = None
    json_path = input_path
    try:
        if input_path.suffix.lower() == ".gz":
            fd, temporary_name = tempfile.mkstemp(prefix="navi-csr-input-", suffix=".json")
            os.close(fd)
            temporary_json = Path(temporary_name)
            with gzip.open(input_path, "rb") as source, temporary_json.open("wb") as target:
                while chunk := source.read(8 * 1024 * 1024):
                    target.write(chunk)
            json_path = temporary_json

        with json_path.open("rb") as source_file:
            if json_path.stat().st_size == 0:
                raise ValueError("routing JSON is empty")
            with mmap.mmap(source_file.fileno(), 0, access=mmap.ACCESS_READ) as data:
                schema_match = SCHEMA_RE.match(data[:256])
                if not schema_match:
                    raise ValueError("unsupported routing JSON header; expected schemaVersion and region")
                schema_version = int(schema_match.group(1))
                region = schema_match.group(2).decode("utf-8")
                if schema_version != 3:
                    raise ValueError(f"unsupported routing schema version: {schema_version}")
                node_section, edge_section, turn_section = locate_sections(data)

                node_tokens = sum(1 for _ in NODE_TOKEN_RE.finditer(data, *node_section))
                node_index: dict[int, int] = {}
                longitude = array.array("i")
                latitude = array.array("i")
                for match in NODE_RE.finditer(data, *node_section):
                    external_id = int(match.group(1))
                    if external_id in node_index:
                        raise ValueError(f"duplicate node ID: {external_id}")
                    node_index[external_id] = len(node_index)
                    longitude.append(js_round(float(match.group(2)) * COORDINATE_SCALE))
                    latitude.append(js_round(float(match.group(3)) * COORDINATE_SCALE))
                node_count = len(node_index)
                if node_tokens != node_count:
                    raise ValueError(f"unparsed node records: {node_tokens - node_count}")
                if expected_nodes is not None and node_count != expected_nodes:
                    raise ValueError(f"node count mismatch: {node_count} != {expected_nodes}")

                edge_tokens = sum(1 for _ in EDGE_TOKEN_RE.finditer(data, *edge_section))
                degrees = array.array("I", [0]) * node_count
                edge_count = 0
                for match in EDGE_RE.finditer(data, *edge_section):
                    from_external, to_external = int(match.group(1)), int(match.group(2))
                    from_index, to_index = node_index.get(from_external), node_index.get(to_external)
                    if from_index is None or to_index is None:
                        raise ValueError(f"edge endpoint missing: {from_external}->{to_external}")
                    length_km = float(match.group(3))
                    if not math.isfinite(length_km) or length_km <= 0:
                        raise ValueError(f"invalid edge length: {length_km}")
                    degrees[from_index] += 1
                    edge_count += 1
                if edge_tokens != edge_count:
                    raise ValueError(f"unparsed edge records: {edge_tokens - edge_count}")
                if expected_edges is not None and edge_count != expected_edges:
                    raise ValueError(f"edge count mismatch: {edge_count} != {expected_edges}")

                edge_offsets = array.array("I", [0])
                total = 0
                for degree in degrees:
                    total += degree
                    edge_offsets.append(total)
                if total != edge_count:
                    raise ValueError("CSR edge offsets do not sum to directed edge count")
                cursor = array.array("I", edge_offsets[:-1])
                edge_target = array.array("I", [0]) * edge_count
                edge_length = array.array("f", [0.0]) * edge_count
                edge_speed = array.array("f", [0.0]) * edge_count
                edge_flags = array.array("H", [0]) * edge_count
                edge_way = array.array("I", [0]) * edge_count
                way_index: dict[int, int] = {0: 0}
                way_count = 1

                second_pass = 0
                for match in EDGE_RE.finditer(data, *edge_section):
                    from_index = node_index[int(match.group(1))]
                    to_index = node_index[int(match.group(2))]
                    at = cursor[from_index]
                    cursor[from_index] += 1
                    edge_target[at] = to_index
                    edge_length[at] = float(match.group(3))
                    raw_speed = float(match.group(4))
                    edge_speed[at] = raw_speed if math.isfinite(raw_speed) and raw_speed > 0 else 25.0
                    way_id = int(match.group(5))
                    if way_id not in way_index:
                        way_index[way_id] = way_count
                        way_count += 1
                    edge_way[at] = way_index[way_id]
                    flags = 0
                    if match.group(10) == b"true":
                        flags |= 1
                    if match.group(7) and match.group(7) != b"no":
                        flags |= 2
                    if match.group(8) and match.group(8) != b"no":
                        flags |= 4
                    edge_flags[at] = flags
                    second_pass += 1
                if second_pass != edge_count:
                    raise ValueError("edge count changed between CSR passes")
                if any(cursor[i] != edge_offsets[i + 1] for i in range(node_count)):
                    raise ValueError("CSR edge fill cursor mismatch")

                turn_tokens = sum(1 for _ in TURN_TOKEN_RE.finditer(data, *turn_section))
                # Count top-level array values, not raw braces: braces inside escaped
                # strings and nested unknown payloads must not alter the record count.
                turn_item_count = count_top_level_array_items(data, *turn_section)
                rows = []
                skipped = {"viaNodeMissing": 0, "fromWayMissing": 0, "toWayMissing": 0}
                turn_count = 0
                for match in TURN_RE.finditer(data, *turn_section):
                    turn_count += 1
                    from_way, to_way, via_external = int(match.group(1)), int(match.group(2)), int(match.group(3))
                    via = node_index.get(via_external)
                    from_idx, to_idx = way_index.get(from_way), way_index.get(to_way)
                    if via is None or from_idx is None or to_idx is None:
                        if via is None:
                            skipped["viaNodeMissing"] += 1
                        if from_idx is None:
                            skipped["fromWayMissing"] += 1
                        if to_idx is None:
                            skipped["toWayMissing"] += 1
                        continue
                    rows.append((
                        via, from_idx, to_idx, 1 if match.group(4) == b"only" else 0,
                        1 if match.group(5).endswith(b"u_turn") else 0,
                    ))
                if turn_tokens != turn_count:
                    if strict_restrictions:
                        raise ValueError(
                            "strict restriction mode rejected unparsed turn restriction records: "
                            f"{turn_tokens - turn_count} records do not match the supported via-node schema"
                        )
                    raise ValueError(f"unparsed turn restriction records: {turn_tokens - turn_count}")
                if turn_item_count != turn_count and strict_restrictions:
                    raise ValueError(
                        "strict restriction mode rejected unparsed turn restriction records: "
                        f"{turn_item_count - turn_count} top-level items do not match the supported via-node schema"
                    )
                if expected_turn_relations is not None and turn_count != expected_turn_relations:
                    raise ValueError(f"turn relation count mismatch: {turn_count} != {expected_turn_relations}")

                if strict_restrictions and turn_count != len(rows):
                    raise ValueError(
                        "strict restriction mode rejected unresolved turn restrictions: "
                        f"{turn_count - len(rows)} rows skipped ({skipped})"
                    )

                rows.sort(key=lambda row: row[0])
                restricted = []
                for row in rows:
                    if not restricted or restricted[-1] != row[0]:
                        restricted.append(row[0])
                restriction_node_ids = array.array("I", restricted)
                restriction_offsets = array.array("I", [0])
                row_cursor = 0
                for via in restricted:
                    while row_cursor < len(rows) and rows[row_cursor][0] == via:
                        row_cursor += 1
                    restriction_offsets.append(row_cursor)

                arrays = (
                    longitude, latitude, edge_offsets, edge_target, edge_length, edge_speed,
                    edge_flags, edge_way, restriction_node_ids, restriction_offsets,
                    array.array("I", (row[1] for row in rows)),
                    array.array("I", (row[2] for row in rows)),
                    array.array("B", (row[3] for row in rows)),
                    array.array("B", (row[4] for row in rows)),
                )
                counts = {
                    "nodes": node_count,
                    "directed_edges": edge_count,
                    "ways": way_count,
                    "turn_relations_seen": turn_count,
                    "compiled_turn_rows": len(rows),
                    "turn_relations_skipped": turn_count - len(rows),
                    "restricted_via_nodes": len(restricted),
                }
                return write_binary(output_path, arrays, counts, region, schema_version,
                                    input_path, skipped, time.perf_counter() - started)
    finally:
        if temporary_json is not None:
            temporary_json.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="schema-v3 routing JSON or .json.gz")
    parser.add_argument("output", type=Path, help="NAVICSR1 binary output")
    parser.add_argument("--expected-nodes", type=int)
    parser.add_argument("--expected-edges", type=int)
    parser.add_argument("--expected-turn-relations", type=int)
    parser.add_argument(
        "--strict-restrictions", action="store_true",
        help="fail if any turn restriction cannot be represented in NAVICSR1",
    )
    args = parser.parse_args()
    report = build_csr_binary(
        args.input, args.output, expected_nodes=args.expected_nodes,
        expected_edges=args.expected_edges, expected_turn_relations=args.expected_turn_relations,
        strict_restrictions=args.strict_restrictions
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
