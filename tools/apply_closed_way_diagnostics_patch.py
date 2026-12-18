#!/usr/bin/env python3
"""Add read-only closed-way and area-tag diagnostics to the routed-way collector."""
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
    if '"sourcePbfGeometryDimensions"' in source:
        required = (
            "self._count_highway_geometry_dimension",
            "first_way_node_ref",
            "closedWayByAreaTag",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Existing geometry diagnostic patch is incomplete: " + ", ".join(missing))
        return source

    source = replace_once(
        source,
        "        self.highway_tag_dimensions={}\n",
        "        self.highway_tag_dimensions={}\n        self.highway_geometry_dimensions={}\n",
        "highway geometry counter initializer",
    )
    source = replace_once(
        source,
        "    def record_compiled_way(self,tags,way_edges):\n",
        '''    def _count_highway_geometry_dimension(self,dimension,highway,value):
        highway_key=str(highway)
        dimensions=self.highway_geometry_dimensions.setdefault(highway_key,{})
        counts=dimensions.setdefault(dimension,{})
        key=str(value).strip() or "(empty)"
        counts[key]=counts.get(key,0)+1

    def record_compiled_way(self,tags,way_edges):
''',
        "highway geometry counter method",
    )
    source = replace_once(
        source,
        '''        coords=[]
        for n in w.nodes:
            if n.location.valid():coords.append((n.ref,n.location.lon,n.location.lat))
            else:coords.append(None)
        valid_coords=[c for c in coords if c is not None]
''',
        '''        coords=[]
        first_way_node_ref=None
        last_way_node_ref=None
        way_node_count=0
        for n in w.nodes:
            if way_node_count==0:first_way_node_ref=n.ref
            last_way_node_ref=n.ref
            way_node_count += 1
            if n.location.valid():coords.append((n.ref,n.location.lon,n.location.lat))
            else:coords.append(None)
        if hw:
            closed_way=way_node_count>=4 and first_way_node_ref==last_way_node_ref
            closed_value="yes" if closed_way else "no"
            area_value=tags.get("area") or "(missing)"
            self._count_highway_geometry_dimension("closedWay",hw,closed_value)
            self._count_highway_geometry_dimension("areaTag",hw,area_value)
            self._count_highway_geometry_dimension(
                "closedWayByAreaTag",hw,"closed="+closed_value+"|area="+area_value)
        valid_coords=[c for c in coords if c is not None]
''',
        "way node geometry scan",
    )
    source = replace_once(
        source,
        '''            "sourcePbfTagDimensions":{key:dict(sorted(values.items()))
                                      for key,values in sorted(self.highway_tag_dimensions.items())},
''',
        '''            "sourcePbfTagDimensions":{key:dict(sorted(values.items()))
                                      for key,values in sorted(self.highway_tag_dimensions.items())},
            "sourcePbfGeometryDimensions":{
                highway:{dimension:dict(sorted(values.items()))
                         for dimension,values in sorted(dimensions.items())}
                for highway,dimensions in sorted(self.highway_geometry_dimensions.items())
            },
''',
        "geometry diagnostic report field",
    )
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
    print("OSM closed-way geometry diagnostics " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
