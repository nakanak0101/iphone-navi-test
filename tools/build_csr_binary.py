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
MINOR_VERSION = 1
COORDINATE_SCALE = 10_000_000
LENGTH_UNIT_FLOAT32_KM = 1
CHECKSUM_SHA256 = 1
SECTION_NAMES = (
    "longitude_e7", "latitude_e7", "node_edge_offsets", "edge_target",
    "edge_length_km", "edge_speed_kmh", "edge_flags", "edge_way_index",
    "restricted_node_ids", "restriction_offsets", "restriction_from_way",
    "restriction_to_way", "restriction_kind", "restriction_uturn",
    "way_osm_id", "way_name_string_index", "way_highway_string_index",
    "way_bridge_string_index", "way_tunnel_string_index", "way_layer",
    "way_toll", "way_oneway", "string_table_offsets", "string_table_utf8",
    "spatial_cell_x", "spatial_cell_y", "spatial_cell_offsets",
    "spatial_edge_ids", "heuristic_bounds",
)
SECTION_ITEM_SIZES = (
    4, 4, 4, 4, 4, 4, 2, 4, 4, 4, 4, 4, 1, 1,
    8, 4, 4, 4, 4, 2, 1, 1, 4, 1, 4, 4, 4, 4, 8,
)
HEADER_BASE = struct.Struct("<8sHHIIIIIIIIQIIII")

# Strict patterns match the deterministic schema-v3 collector output.
# Token counters fail closed if any top-level record changes shape/order.
SCHEMA_RE = re.compile(rb'^\{"schemaVersion":(\d+),"region":"([^"\\]*(?:\\.[^"\\]*)*)"')
NODE_RE = re.compile(rb'"(\d+)":\{"lon":(-?[0-9.eE+\-]+),"lat":(-?[0-9.eE+\-]+)\}')
EDGE_RE = re.compile(
    rb'\{"from":"(\d+)","to":"(\d+)","km":([0-9.eE+\-]+),"speed":([0-9.eE+\-]+),'
    rb'"highway":"((?:\\.|[^"\\])*)","name":"((?:\\.|[^"\\])*)",'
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
def top_level_object_spans(data: Any, start: int, end: int) -> list[tuple[int, int]]:
    """Return spans for each top-level object in a JSON array payload."""
    spans: list[tuple[int, int]] = []
    index = start
    whitespace = (32, 9, 13, 10)

    while True:
        while index < end and data[index] in whitespace:
            index += 1
        if index >= end:
            return spans
        if data[index] != ord("{"):
            raise ValueError("turnRestrictions array contains a non-object value")

        object_start = index
        depth = 0
        in_string = False
        escaped = False
        while index < end:
            byte = data[index]
            if in_string:
                if escaped:
                    escaped = False
                elif byte == 92:
                    escaped = True
                elif byte == ord('"'):
                    in_string = False
            else:
                if byte == ord('"'):
                    in_string = True
                elif byte == ord("{"):
                    depth += 1
                elif byte == ord("}"):
                    depth -= 1
                    if depth == 0:
                        index += 1
                        break
                    if depth < 0:
                        raise ValueError("turnRestrictions contains an unmatched closing brace")
            index += 1

        if depth != 0 or in_string:
            raise ValueError("turnRestrictions contains an unterminated JSON object")
        spans.append((object_start, index))

        while index < end and data[index] in whitespace:
            index += 1
        if index >= end:
            return spans
        if data[index] != ord(","):
            raise ValueError("turnRestrictions array entries must be comma-separated")
        index += 1
        while index < end and data[index] in whitespace:
            index += 1
        if index >= end:
            raise ValueError("turnRestrictions array has a trailing comma")




def js_round(value: float) -> int:
    # ECMAScript Math.round semantics, including negative coordinates.
    return math.floor(value + 0.5)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def decode_json_string(raw: bytes) -> str:
    # Decode an individual JSON string token without materializing the full document.
    return json.loads(b'"' + raw + b'"')


def add_spatial_pairs(pairs: list[int], lon1: int, lat1: int, lon2: int, lat2: int, edge_id: int) -> None:
    # NAVICSR1 uses the same 0.005-degree cells and long-edge sampling rule as
    # NaviOSMGraph.nearestSegments(). Coordinates are already rounded to E7.
    cell = 50000  # 0.005 degrees * 10^7
    bias = 1 << 31
    x0, x1 = math.floor(min(lon1, lon2) / cell), math.floor(max(lon1, lon2) / cell)
    y0, y1 = math.floor(min(lat1, lat2) / cell), math.floor(max(lat1, lat2) / cell)
    area = (x1 - x0 + 1) * (y1 - y0 + 1)

    def pack(cx: int, cy: int) -> int:
        if not (-bias <= cx < bias and -bias <= cy < bias):
            raise ValueError("Spatial cell coordinate exceeds signed Int32 range")
        return ((cx + bias) << 64) | ((cy + bias) << 32) | edge_id

    if area <= 64:
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                pairs.append(pack(cx, cy))
        return

    # Sample every half cell and include the surrounding 3x3 cells, matching
    # the long-segment fallback in the legacy object graph.
    steps = max(2, math.ceil(max(abs(lon2 - lon1), abs(lat2 - lat1)) / 25000))
    seen: set[tuple[int, int]] = set()
    for i in range(steps + 1):
        t = i / steps
        x = math.floor((lon1 + (lon2 - lon1) * t) / cell)
        y = math.floor((lat1 + (lat2 - lat1) * t) / cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                candidate = (x + dx, y + dy)
                if candidate not in seen:
                    seen.add(candidate)
                    pairs.append(pack(*candidate))


def build_string_table(strings: list[str]):
    offsets = array.array("I", [0])
    data = array.array("B")
    for value in strings:
        encoded = value.encode("utf-8")
        if len(data) + len(encoded) > 0xFFFFFFFF:
            raise ValueError("NAVICSR1 UTF-8 string table exceeds Uint32 offsets")
        data.extend(encoded)
        offsets.append(len(data))
    return offsets, data


def haversine_km(lon1_e7: int, lat1_e7: int, lon2_e7: int, lat2_e7: int) -> float:
    r = 6371.0088
    p1 = (lat1_e7 / COORDINATE_SCALE) * math.pi / 180
    p2 = (lat2_e7 / COORDINATE_SCALE) * math.pi / 180
    dp = ((lat2_e7 - lat1_e7) / COORDINATE_SCALE) * math.pi / 180
    dl = ((lon2_e7 - lon1_e7) / COORDINATE_SCALE) * math.pi / 180
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(max(0.0, min(1.0, x))))


def build_heuristic_bounds(longitude, latitude, offsets, targets, lengths, speeds):
    minimum_ratio = math.inf
    maximum_effective_speed = 0.0
    for source in range(len(offsets) - 1):
        lon1, lat1 = longitude[source], latitude[source]
        for edge in range(offsets[source], offsets[source + 1]):
            target = targets[edge]
            geo = haversine_km(lon1, lat1, longitude[target], latitude[target])
            if geo <= 0:
                continue
            length = float(lengths[edge])  # Float32-quantized payload value
            speed = float(speeds[edge])    # Float32-quantized payload value
            minimum_ratio = min(minimum_ratio, length / geo)
            # The production router divides by max(5 km/h, source speed).
            effective_speed = max(5.0, speed)
            maximum_effective_speed = max(maximum_effective_speed, geo * effective_speed / length)
    if not math.isfinite(minimum_ratio):
        minimum_ratio = 0.0
    # Make the shortest lower bound smaller and the fastest upper speed larger.
    return array.array("d", [
        max(0.0, minimum_ratio * (1.0 - 1e-6)),
        maximum_effective_speed * (1.0 + 1e-6) if maximum_effective_speed else 0.0,
    ])


def build_spatial_sections(pairs):
    pairs.sort()
    cell_x, cell_y = array.array("i"), array.array("i")
    offsets, edge_ids = array.array("I", [0]), array.array("I")
    last_code = None
    current_cell = None
    bias = 1 << 31
    for code in pairs:
        if code == last_code:
            continue
        last_code = code
        cx = (code >> 64) - bias
        cy = ((code >> 32) & 0xFFFFFFFF) - bias
        edge_id = code & 0xFFFFFFFF
        cell = (cx, cy)
        if cell != current_cell:
            if current_cell is not None:
                offsets.append(len(edge_ids))
            cell_x.append(cx)
            cell_y.append(cy)
            current_cell = cell
        edge_ids.append(edge_id)
    if current_cell is not None:
        offsets.append(len(edge_ids))
    return cell_x, cell_y, offsets, edge_ids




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
        "uniqueStrings": counts["unique_strings"],
        "spatialCells": counts["spatial_cells"],
        "spatialEdgeReferences": counts["spatial_edge_references"],
        "heuristicBounds": {
            "minimumLengthRatio": arrays[-1][0],
            "maximumEffectiveSpeedKmh": arrays[-1][1],
            "safetyFactor": 0.000001,
            "basis": "Float32 edge costs/speeds and E7-quantized node coordinates"
        },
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
            "NAVICSR1 minor version 1 remains experimental; production routing is not switched on.",
            "The way table includes name, highway, bridge, tunnel, layer, toll and oneway attributes.",
            "The 0.005-degree cell-to-edge index supports local nearest-segment lookup but is not yet proven equivalent on all real-device queries.",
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
                way_osm_id = array.array("Q", [0])
                way_name_string_index = array.array("I", [0])
                way_highway_string_index = array.array("I", [0])
                way_bridge_string_index = array.array("I", [0])
                way_tunnel_string_index = array.array("I", [0])
                way_layer = array.array("h", [0])
                way_toll = array.array("B", [0])
                way_oneway = array.array("B", [0])
                strings = [""]
                string_index = {"": 0}
                way_metadata_seen: dict[int, tuple] = {}
                spatial_pairs: list[int] = []

                def intern_string(value: str) -> int:
                    existing = string_index.get(value)
                    if existing is not None:
                        return existing
                    new_index = len(strings)
                    if new_index > 0xFFFFFFFF:
                        raise ValueError("NAVICSR1 string table has too many entries")
                    string_index[value] = new_index
                    strings.append(value)
                    return new_index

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
                    way_id = int(match.group(7))
                    highway = decode_json_string(match.group(5))
                    name = decode_json_string(match.group(6))
                    oneway = 1 if match.group(8) == b"true" else 0
                    bridge = match.group(9).decode("utf-8")
                    tunnel = match.group(10).decode("utf-8")
                    try:
                        layer_value = float(match.group(11))
                    except ValueError as error:
                        raise ValueError(f"invalid OSM layer value: {match.group(11)!r}") from error
                    if not math.isfinite(layer_value) or not layer_value.is_integer() or not -32768 <= layer_value <= 32767:
                        raise ValueError(f"OSM layer cannot be represented as Int16: {match.group(11)!r}")
                    layer = int(layer_value)
                    toll = 1 if match.group(12) == b"true" else 0

                    way_values = (name, highway, bridge, tunnel, layer, toll, oneway)
                    if way_id not in way_index:
                        if way_id <= 0 or way_id > 0xFFFFFFFFFFFFFFFF:
                            raise ValueError(f"OSM way ID is outside Uint64 range: {way_id}")
                        way_index[way_id] = way_count
                        way_osm_id.append(way_id)
                        way_name_string_index.append(intern_string(name))
                        way_highway_string_index.append(intern_string(highway))
                        way_bridge_string_index.append(intern_string(bridge))
                        way_tunnel_string_index.append(intern_string(tunnel))
                        way_layer.append(layer)
                        way_toll.append(toll)
                        way_oneway.append(oneway)
                        way_metadata_seen[way_id] = way_values
                        way_count += 1
                    elif way_metadata_seen[way_id] != way_values:
                        raise ValueError(f"inconsistent way metadata for OSM way {way_id}")
                    edge_way[at] = way_index[way_id]
                    flags = 0
                    if toll:
                        flags |= 1
                    if bridge and bridge != "no":
                        flags |= 2
                    if tunnel and tunnel != "no":
                        flags |= 4
                    edge_flags[at] = flags

                    add_spatial_pairs(
                        spatial_pairs,
                        longitude[from_index], latitude[from_index],
                        longitude[to_index], latitude[to_index], at,
                    )
                    second_pass += 1
                if second_pass != edge_count:
                    raise ValueError("edge count changed between CSR passes")
                if any(cursor[i] != edge_offsets[i + 1] for i in range(node_count)):
                    raise ValueError("CSR edge fill cursor mismatch")

                turn_spans = top_level_object_spans(data, *turn_section)
                turn_tokens = sum(
                    1 for span_start, span_end in turn_spans
                    if TURN_TOKEN_RE.search(data, span_start, span_end)
                )
                rows = []
                skipped = {"viaNodeMissing": 0, "fromWayMissing": 0, "toWayMissing": 0}
                turn_count = 0
                for span_start, span_end in turn_spans:
                    match = TURN_RE.fullmatch(data[span_start:span_end])
                    if match is None:
                        continue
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
                if len(turn_spans) != turn_count and strict_restrictions:
                    raise ValueError(
                        "strict restriction mode rejected unparsed turn restriction records: "
                        f"{len(turn_spans) - turn_count} objects do not match the supported via-node schema"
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

                string_offsets, string_bytes = build_string_table(strings)
                spatial_cell_x, spatial_cell_y, spatial_offsets, spatial_edge_ids = build_spatial_sections(spatial_pairs)
                heuristic_bounds = build_heuristic_bounds(
                    longitude, latitude, edge_offsets, edge_target, edge_length, edge_speed
                )
                arrays = (
                    longitude, latitude, edge_offsets, edge_target, edge_length, edge_speed,
                    edge_flags, edge_way, restriction_node_ids, restriction_offsets,
                    array.array("I", (row[1] for row in rows)),
                    array.array("I", (row[2] for row in rows)),
                    array.array("B", (row[3] for row in rows)),
                    array.array("B", (row[4] for row in rows)),
                    way_osm_id, way_name_string_index, way_highway_string_index,
                    way_bridge_string_index, way_tunnel_string_index, way_layer,
                    way_toll, way_oneway, string_offsets, string_bytes,
                    spatial_cell_x, spatial_cell_y, spatial_offsets, spatial_edge_ids,
                    heuristic_bounds,
                )
                counts = {
                    "nodes": node_count,
                    "directed_edges": edge_count,
                    "ways": way_count,
                    "turn_relations_seen": turn_count,
                    "compiled_turn_rows": len(rows),
                    "turn_relations_skipped": turn_count - len(rows),
                    "restricted_via_nodes": len(restricted),
                    "unique_strings": len(strings),
                    "spatial_cells": len(spatial_cell_x),
                    "spatial_edge_references": len(spatial_edge_ids),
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
