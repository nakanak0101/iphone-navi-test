#!/usr/bin/env python3
"""Add measurement-only counts for the exact speed source used by compiled edges."""
from __future__ import annotations

import argparse
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"Expected exactly one {label} anchor; found {count}")
    return source.replace(old, new, 1)


def patch_build_region(source: str) -> str:
    marker = '"compiledSpeedSourceByHighway"'
    if marker in source:
        return source
    if "self.compiled_speed_source_by_highway" in source:
        raise ValueError("Partial speed-source patch detected")

    source = replace_once(
        source,
        "import argparse, gzip, hashlib, json, math, shutil, subprocess, sys\n",
        "import argparse, gzip, hashlib, json, math, re, shutil, subprocess, sys\n",
        "regular-expression import",
    )
    source = replace_once(
        source,
        "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, ALLOWED, compile_way_segments, compile_turn_restriction, classify_turn_restriction_disposition, turn_restriction_dimensions, barrier_blocks_motor_vehicle\n",
        "from routing_rules import access_allowed, oneway_direction, speed_kmh, SPEED, EXCLUDED, ALLOWED, compile_way_segments, compile_turn_restriction, classify_turn_restriction_disposition, turn_restriction_dimensions, barrier_blocks_motor_vehicle\n",
        "speed table import",
    )
    source = replace_once(
        source,
        "        self.regional_way_candidate_truncated={}\n",
        "        self.regional_way_candidate_truncated={}\n"
        "        self.compiled_speed_source_by_highway={}\n",
        "compiled speed-source table initializer",
    )

    helper_anchor = "    def record_compiled_way(self,tags,way_edges):\n"
    helpers = '''    def _speed_source_for_direction(self,tags,direction):
        specific_value=tags.get("maxspeed:"+direction)
        generic_value=tags.get("maxspeed")
        selected_value=specific_value if specific_value else generic_value
        if selected_value:
            raw=str(selected_value).lower().strip()
            if re.search(r"\\d+(?:\\.\\d+)?",raw):
                if specific_value:
                    return "direction_specific_maxspeed"
                return "generic_maxspeed"
        highway=tags.get("highway")
        if highway in SPEED:
            return "highway_class_default"
        return "final_25_kmh_fallback"

    def _record_compiled_speed_source(self,tags,way_edges):
        if not way_edges:
            return
        direction=oneway_direction(tags)
        if direction=="forward":
            directions=["forward"]*len(way_edges)
        elif direction=="reverse":
            directions=["backward"]*len(way_edges)
        elif direction=="both":
            if len(way_edges)%2:
                raise RuntimeError("Bidirectional way emitted an odd edge count; cannot attribute speed direction")
            directions=["forward" if index%2==0 else "backward"
                        for index in range(len(way_edges))]
        else:
            raise RuntimeError("Unsupported oneway direction reached compiled speed-source audit")

        highway=str(tags.get("highway") or "(missing)")
        entry=self.compiled_speed_source_by_highway.setdefault(highway,{
            "directedEdges":0,
            "edgeCountBySource":{},
            "edgeCountBySpeedKmh":{},
            "edgeCountBySourceAndSpeedKmh":{},
        })
        for edge,way_direction in zip(way_edges,directions):
            expected=float(speed_kmh(tags,way_direction))
            actual=float(edge.get("speed",float("nan")))
            if not math.isclose(actual,expected,rel_tol=0.0,abs_tol=1e-6):
                raise RuntimeError(
                    "Speed-source audit disagrees with compile_way_segments for "+
                    highway+"/"+way_direction+": edge="+str(actual)+", rules="+str(expected)
                )
            source=self._speed_source_for_direction(tags,way_direction)
            speed_key=format(actual,".8g")
            entry["directedEdges"]+=1
            entry["edgeCountBySource"][source]=entry["edgeCountBySource"].get(source,0)+1
            entry["edgeCountBySpeedKmh"][speed_key]=entry["edgeCountBySpeedKmh"].get(speed_key,0)+1
            pair=source+"|"+speed_key
            entry["edgeCountBySourceAndSpeedKmh"][pair]=(
                entry["edgeCountBySourceAndSpeedKmh"].get(pair,0)+1
            )

    def _compiled_speed_source_report(self):
        report={}
        for highway,entry in sorted(self.compiled_speed_source_by_highway.items()):
            observed=sum(entry["edgeCountBySource"].values())
            if observed!=entry["directedEdges"]:
                raise RuntimeError(
                    "Compiled speed-source histogram does not reconcile for "+
                    highway+": edges="+str(entry["directedEdges"])+", observed="+str(observed)
                )
            speed_total=sum(entry["edgeCountBySpeedKmh"].values())
            if speed_total!=entry["directedEdges"]:
                raise RuntimeError(
                    "Compiled speed histogram does not reconcile for "+
                    highway+": edges="+str(entry["directedEdges"])+", observed="+str(speed_total)
                )
            report[highway]={
                "directedEdges":entry["directedEdges"],
                "edgeCountBySource":dict(sorted(entry["edgeCountBySource"].items())),
                "edgeCountBySpeedKmh":dict(sorted(entry["edgeCountBySpeedKmh"].items())),
                "edgeCountBySourceAndSpeedKmh":dict(sorted(entry["edgeCountBySourceAndSpeedKmh"].items())),
            }
        return report

'''
    source = replace_once(source, helper_anchor, helpers + helper_anchor, "speed-source helper insertion")

    source = replace_once(
        source,
        "    def record_compiled_way(self,tags,way_edges):\n        highway=tags.get(\"highway\")\n",
        "    def record_compiled_way(self,tags,way_edges):\n        self._record_compiled_speed_source(tags,way_edges)\n        highway=tags.get(\"highway\")\n",
        "compiled speed-source hook",
    )

    report_anchor = '''            "regionalWayCandidateAudit":self._regional_way_candidate_audit_report(),
'''
    report_replacement = report_anchor + '''            "compiledSpeedSourceByHighway":self._compiled_speed_source_report(),
'''
    source = replace_once(source, report_anchor, report_replacement, "speed-source report field")
    return source


def patch_app_dir(app_dir: Path) -> bool:
    path = app_dir / "tools" / "build_region.py"
    if not path.is_file():
        raise FileNotFoundError(f"Missing expected builder file: {path}")
    original = path.read_text(encoding="utf-8")
    updated = patch_build_region(original)
    if updated != original:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Compiled speed-source audit " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
