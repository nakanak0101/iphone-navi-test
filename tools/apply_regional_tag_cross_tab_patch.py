#!/usr/bin/env python3
"""Add highway x tag x value cross-tabs for source-PBF and Chiba-retained ways."""
from __future__ import annotations

import argparse
from pathlib import Path


TAG_KEYS = (
    "service", "tracktype", "surface", "smoothness", "access", "vehicle",
    "motor_vehicle", "motorcar", "oneway", "access:conditional",
    "vehicle:conditional", "motor_vehicle:conditional",
    "motorcar:conditional", "oneway:conditional", "area", "indoor",
)


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"Expected exactly one {label} anchor; found {count}")
    return source.replace(old, new, 1)


def patch_build_region(source: str) -> str:
    if '"sourcePbfTagDimensionsByHighway"' in source:
        required = (
            "regionalTagDimensionsByHighway",
            "regionalGeometryDimensionsByHighway",
            "def _record_highway_tag_dimensions",
            "def _record_regional_geometry_dimensions",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Existing regional cross-tab patch is incomplete: " + ", ".join(missing))
        return source

    source = replace_once(
        source,
        "        self.highway_geometry_dimensions={}\n",
        "        self.highway_geometry_dimensions={}\n"
        "        self.source_highway_tag_dimensions={}\n"
        "        self.regional_highway_tag_dimensions={}\n"
        "        self.regional_highway_geometry_dimensions={}\n",
        "regional cross-tab table initializers",
    )

    source = replace_once(
        source,
        "    def record_compiled_way(self,tags,way_edges):\n",
        '''    def _count_nested_dimension(self,table,highway,dimension,value):
        highway_key=str(highway)
        dimensions=table.setdefault(highway_key,{})
        counts=dimensions.setdefault(dimension,{})
        key=str(value).strip() or "(empty)"
        counts[key]=counts.get(key,0)+1

    def _record_highway_tag_dimensions(self,table,highway,tags):
        for tag_key in ("service","tracktype","surface","smoothness","access","vehicle",
                        "motor_vehicle","motorcar","oneway","access:conditional",
                        "vehicle:conditional","motor_vehicle:conditional",
                        "motorcar:conditional","oneway:conditional","area","indoor"):
            value=tags[tag_key] if tag_key in tags else "(missing)"
            self._count_nested_dimension(table,highway,tag_key,value)

    def _record_regional_geometry_dimensions(self,highway,closed_value,area_value):
        self._count_nested_dimension(
            self.regional_highway_geometry_dimensions,highway,"closedWay",closed_value)
        self._count_nested_dimension(
            self.regional_highway_geometry_dimensions,highway,"areaTag",area_value)
        self._count_nested_dimension(
            self.regional_highway_geometry_dimensions,highway,"closedWayByAreaTag",
            "closed="+closed_value+"|area="+area_value)

    def record_compiled_way(self,tags,way_edges):
''',
        "nested dimension methods",
    )

    source = replace_once(
        source,
        '            self._count_highway_class("sourcePbfWaysSeen",hw)\n',
        '            self._count_highway_class("sourcePbfWaysSeen",hw)\n'
        '            self._record_highway_tag_dimensions(self.source_highway_tag_dimensions,hw,tags)\n',
        "source highway cross-tab hook",
    )

    source = replace_once(
        source,
        '            if hw=="track":\n'
        '                self._count_highway_class("tracktypeRetainedWays",tags.get("tracktype") or "(missing)")\n'
        '            self.ways.append((str(w.id),tags,coords))\n',
        '            if hw=="track":\n'
        '                self._count_highway_class("tracktypeRetainedWays",tags.get("tracktype") or "(missing)")\n'
        '            self._record_highway_tag_dimensions(self.regional_highway_tag_dimensions,hw,tags)\n'
        '            self._record_regional_geometry_dimensions(hw,closed_value,area_value)\n'
        '            self.ways.append((str(w.id),tags,coords))\n',
        "regional cross-tab and geometry hook",
    )

    report_anchor = '''            "sourcePbfGeometryDimensions":{
                highway:{dimension:dict(sorted(values.items()))
                         for dimension,values in sorted(dimensions.items())}
                for highway,dimensions in sorted(self.highway_geometry_dimensions.items())
            },
'''
    report_replacement = report_anchor + '''            "sourcePbfTagDimensionsByHighway":{
                highway:{tag:dict(sorted(values.items()))
                         for tag,values in sorted(dimensions.items())}
                for highway,dimensions in sorted(self.source_highway_tag_dimensions.items())
            },
            "regionalTagDimensionsByHighway":{
                highway:{tag:dict(sorted(values.items()))
                         for tag,values in sorted(dimensions.items())}
                for highway,dimensions in sorted(self.regional_highway_tag_dimensions.items())
            },
            "regionalGeometryDimensionsByHighway":{
                highway:{dimension:dict(sorted(values.items()))
                         for dimension,values in sorted(dimensions.items())}
                for highway,dimensions in sorted(self.regional_highway_geometry_dimensions.items())
            },
'''
    source = replace_once(source, report_anchor, report_replacement, "cross-tab report fields")

    validation_anchor = '''        def ordered(key):
            return dict(sorted(self.highway_class_accounting[key].items()))
'''
    validation = '''        for highway,count in seen.items():
            dimensions=self.source_highway_tag_dimensions.get(highway,{})
            for tag_key in ("service","tracktype","surface","smoothness","access","vehicle",
                            "motor_vehicle","motorcar","oneway","access:conditional",
                            "vehicle:conditional","motor_vehicle:conditional",
                            "motorcar:conditional","oneway:conditional","area","indoor"):
                observed=sum(dimensions.get(tag_key,{}).values())
                if observed!=count:
                    raise RuntimeError("Source tag cross-tab does not reconcile for "+
                                       highway+"/"+tag_key+": ways="+str(count)+
                                       ", observed="+str(observed))
        regional_kept=self.highway_class_accounting["retainedInRegionalBBox"]
        for highway,count in regional_kept.items():
            tag_dimensions=self.regional_highway_tag_dimensions.get(highway,{})
            for tag_key in ("service","tracktype","surface","smoothness","access","vehicle",
                            "motor_vehicle","motorcar","oneway","access:conditional",
                            "vehicle:conditional","motor_vehicle:conditional",
                            "motorcar:conditional","oneway:conditional","area","indoor"):
                observed=sum(tag_dimensions.get(tag_key,{}).values())
                if observed!=count:
                    raise RuntimeError("Regional tag cross-tab does not reconcile for "+
                                       highway+"/"+tag_key+": ways="+str(count)+
                                       ", observed="+str(observed))
            geometry=self.regional_highway_geometry_dimensions.get(highway,{})
            for dimension in ("closedWay","areaTag","closedWayByAreaTag"):
                observed=sum(geometry.get(dimension,{}).values())
                if observed!=count:
                    raise RuntimeError("Regional geometry cross-tab does not reconcile for "+
                                       highway+"/"+dimension+": ways="+str(count)+
                                       ", observed="+str(observed))

        def ordered(key):
            return dict(sorted(self.highway_class_accounting[key].items()))
'''
    source = replace_once(source, validation_anchor, validation, "cross-tab reconciliation block")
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
    print("Regional highway tag cross-tabs " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
