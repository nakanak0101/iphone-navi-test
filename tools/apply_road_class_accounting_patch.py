#!/usr/bin/env python3
"""Additive OSM highway-class accounting; deliberately does not change routing filters."""
from __future__ import annotations

import argparse
from pathlib import Path


INIT_ANCHOR = '''        self.turn_restriction_dimensions={key:{} for key in ("restrictionKind","viaType","conditional","vehicleApplicability","memberResolution")}
'''
INIT_REPLACEMENT = INIT_ANCHOR + '''        self.highway_class_accounting={key:{} for key in (
            "sourcePbfWaysSeen", "excludedByHighwayExclusion", "rejectedByAccess",
            "rejectedByOneway", "rejectedByInsufficientGeometry", "outsideRegionalBBox",
            "retainedInRegionalBBox", "compiledDirectedEdges", "retainedInRegionalBBoxZeroEdgeWays",
            "serviceSubtypeSourceWaysSeen", "serviceSubtypeRetainedWays", "serviceSubtypeCompiledDirectedEdges",
            "tracktypeSourceWaysSeen", "tracktypeRetainedWays", "tracktypeCompiledDirectedEdges",
        )}
        self.missing_highway_tag_ways_seen=0
        self.highway_tag_dimensions={}
'''

METHODS = '''    def _count_highway_class(self,bucket,value,amount=1):
        key=str(value).strip() or "(missing)"
        counts=self.highway_class_accounting[bucket]
        counts[key]=counts.get(key,0)+amount

    def _count_highway_tag_dimension(self,tag,value):
        key=str(value).strip() or "(empty)"
        counts=self.highway_tag_dimensions.setdefault(tag,{})
        counts[key]=counts.get(key,0)+1

    def record_compiled_way(self,tags,way_edges):
        highway=tags.get("highway")
        if way_edges:
            self._count_highway_class("compiledDirectedEdges",highway,len(way_edges))
            if highway=="service":
                subtype=tags.get("service") or "(missing)"
                self._count_highway_class("serviceSubtypeCompiledDirectedEdges",subtype,len(way_edges))
            if highway=="track":
                tracktype=tags.get("tracktype") or "(missing)"
                self._count_highway_class("tracktypeCompiledDirectedEdges",tracktype,len(way_edges))
        else:
            self._count_highway_class("retainedInRegionalBBoxZeroEdgeWays",highway)

    def highway_class_accounting_report(self):
        dispositions=("excludedByHighwayExclusion", "rejectedByAccess", "rejectedByOneway",
                      "rejectedByInsufficientGeometry", "outsideRegionalBBox", "retainedInRegionalBBox")
        seen=self.highway_class_accounting["sourcePbfWaysSeen"]
        for highway,count in seen.items():
            accounted=sum(self.highway_class_accounting[key].get(highway,0) for key in dispositions)
            if accounted!=count:
                raise RuntimeError("Highway-class accounting does not reconcile for " + highway +
                                   ": seen=" + str(count) + ", accounted=" + str(accounted))
        def ordered(key):
            return dict(sorted(self.highway_class_accounting[key].items()))
        regional=("outsideRegionalBBox", "retainedInRegionalBBox", "compiledDirectedEdges",
                  "retainedInRegionalBBoxZeroEdgeWays")
        service=("serviceSubtypeSourceWaysSeen", "serviceSubtypeRetainedWays", "serviceSubtypeCompiledDirectedEdges")
        track=("tracktypeSourceWaysSeen", "tracktypeRetainedWays", "tracktypeCompiledDirectedEdges")
        return {
            "scope":"source_pbf_all_osm_way_callbacks; regional_bbox_and_graph_fields_are_nested",
            "sourcePbfHighwayWaysSeen":ordered("sourcePbfWaysSeen"),
            "sourcePbfHighwayWaysSeenTotal":sum(seen.values()),
            "sourcePbfWaysWithoutHighwayTagSeen":self.missing_highway_tag_ways_seen,
            "sourcePbfDispositionCounts":{key:ordered(key) for key in dispositions},
            "regionalAndGraph":{key:ordered(key) for key in regional},
            "serviceSubtype":{key:ordered(key) for key in service},
            "tracktype":{key:ordered(key) for key in track},
            "sourcePbfTagDimensions":{key:dict(sorted(values.items()))
                                      for key,values in sorted(self.highway_tag_dimensions.items())},
        }

'''


def _replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"Expected exactly one {label} anchor; found {count}")
    return source.replace(old, new, 1)


def patch_build_region(source: str) -> str:
    if "def highway_class_accounting_report(self):" in source:
        required = (
            '"sourcePbfHighwayWaysSeen"',
            '"compiledDirectedEdges"',
            '"sourcePbfTagDimensions"',
            'self._count_highway_tag_dimension',
            'h.record_compiled_way(tags,way_edges)',
            '"highwayClassAccounting":highway_class_accounting',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Existing highway accounting patch is incomplete: " + ", ".join(missing))
        return source

    patched = _replace_once(source, INIT_ANCHOR, INIT_REPLACEMENT, "Collector accounting initializer")
    patched = _replace_once(patched, "    def node(self,n):\n", METHODS + "    def node(self,n):\n", "Collector methods")

    old = '        tags=dict(w.tags);hw=tags.get("highway")\n'
    new = old + '''        if hw:
            self._count_highway_class("sourcePbfWaysSeen",hw)
            for tag_key in ("service","tracktype","surface","smoothness","access","vehicle",
                            "motor_vehicle","motorcar","oneway","access:conditional",
                            "vehicle:conditional","motor_vehicle:conditional",
                            "motorcar:conditional","oneway:conditional","area","indoor"):
                if tag_key in tags:
                    self._count_highway_tag_dimension(tag_key,tags[tag_key])
            if hw=="service":
                self._count_highway_class("serviceSubtypeSourceWaysSeen",tags.get("service") or "(missing)")
            if hw=="track":
                self._count_highway_class("tracktypeSourceWaysSeen",tags.get("tracktype") or "(missing)")
        else:
            self.missing_highway_tag_ways_seen += 1
'''
    patched = _replace_once(patched, old, new, "Collector way tag read")

    old = "        if not hw or hw in EXCLUDED:return\n"
    new = '''        if not hw:return
        if hw in EXCLUDED:
            self._count_highway_class("excludedByHighwayExclusion",hw)
            return
'''
    patched = _replace_once(patched, old, new, "highway exclusion gate")

    old = '''        if not access_allowed(tags):
            self.unsupported_access_ways += 1
            return
'''
    new = old.replace("            return\n", '            self._count_highway_class("rejectedByAccess",hw)\n            return\n')
    patched = _replace_once(patched, old, new, "access rejection")

    old = '''        if oneway_direction(tags)=="unsupported":
            self.unsupported_oneway_ways += 1
            return
'''
    new = old.replace("            return\n", '            self._count_highway_class("rejectedByOneway",hw)\n            return\n')
    patched = _replace_once(patched, old, new, "oneway rejection")

    old = "        if len(valid_coords)>=2:\n"
    new = '''        if len(valid_coords)<2:
            self._count_highway_class("rejectedByInsufficientGeometry",hw)
            return
        if len(valid_coords)>=2:
'''
    patched = _replace_once(patched, old, new, "valid coordinate gate")

    old = '''            if max_lon < west or min_lon > east or max_lat < south or min_lat > north:
                return
            self.ways.append((str(w.id),tags,coords))
'''
    new = '''            if max_lon < west or min_lon > east or max_lat < south or min_lat > north:
                self._count_highway_class("outsideRegionalBBox",hw)
                return
            self._count_highway_class("retainedInRegionalBBox",hw)
            if hw=="service":
                self._count_highway_class("serviceSubtypeRetainedWays",tags.get("service") or "(missing)")
            if hw=="track":
                self._count_highway_class("tracktypeRetainedWays",tags.get("tracktype") or "(missing)")
            self.ways.append((str(w.id),tags,coords))
'''
    patched = _replace_once(patched, old, new, "regional bbox and retained-way counters")

    old = '''        graph_nodes.update(way_nodes)
        edges.extend(way_edges)
    if not edges:raise SystemExit("No routable edges found; check PBF and boundary polygon")
'''
    new = '''        h.record_compiled_way(tags,way_edges)
        graph_nodes.update(way_nodes)
        edges.extend(way_edges)
    highway_class_accounting=h.highway_class_accounting_report()
    if not edges:raise SystemExit("No routable edges found; check PBF and boundary polygon")
'''
    patched = _replace_once(patched, old, new, "regional graph compilation loop")

    metadata_anchor = '"unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways,'
    metadata_replacement = metadata_anchor + '\n       "highwayClassAccounting":highway_class_accounting,'
    report_anchor = '"unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways}'
    report_replacement = '"unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways,\n      "highwayClassAccounting":highway_class_accounting}'
    patched = _replace_once(patched, metadata_anchor, metadata_replacement, "metadata highway accounting field")
    patched = _replace_once(patched, report_anchor, report_replacement, "build-report highway accounting field")
    return patched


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
    print("OSM highway-class accounting patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
