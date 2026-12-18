#!/usr/bin/env python3
"""Add exact effective-access and targeted joint-tag diagnostics (no routing changes)."""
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
    cross_tab_markers = (
        '"sourcePbfTagDimensionsByHighway"',
        '"regionalTagDimensionsByHighway"',
        '"regionalGeometryDimensionsByHighway"',
    )
    if not all(marker in source for marker in cross_tab_markers):
        raise ValueError("Effective-access patch requires the completed regional tag cross-tab patch")

    new_markers = (
        '"sourcePbfEffectiveAccessByHighway"',
        '"regionalEffectiveAccessByHighway"',
        '"sourceTrackSurfaceEffectiveAccessJoint"',
        '"regionalTrackSurfaceEffectiveAccessJoint"',
        '"sourceServiceSurfaceEffectiveAccessJoint"',
        '"regionalServiceSurfaceEffectiveAccessJoint"',
    )
    if all(marker in source for marker in new_markers):
        return source
    if any(marker in source for marker in new_markers):
        raise ValueError("Existing effective-access patch is incomplete")

    source = replace_once(
        source,
        "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction, classify_turn_restriction_disposition, turn_restriction_dimensions, barrier_blocks_motor_vehicle\n",
        "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, ALLOWED, compile_way_segments, compile_turn_restriction, classify_turn_restriction_disposition, turn_restriction_dimensions, barrier_blocks_motor_vehicle\n",
        "routing ALLOWED import",
    )

    source = replace_once(
        source,
        "        self.regional_highway_geometry_dimensions={}\n",
        "        self.regional_highway_geometry_dimensions={}\n"
        "        self.source_effective_access_by_highway={}\n"
        "        self.regional_effective_access_by_highway={}\n"
        "        self.source_track_surface_access_joint={}\n"
        "        self.regional_track_surface_access_joint={}\n"
        "        self.source_service_surface_access_joint={}\n"
        "        self.regional_service_surface_access_joint={}\n",
        "effective access table initializers",
    )

    helper_anchor = "    def _count_nested_dimension(self,table,highway,dimension,value):\n"
    helpers = '''    def _effective_access_components(self,tags):
        conditional_keys=tuple(
            key for key in ("access:conditional","vehicle:conditional",
                            "motor_vehicle:conditional","motorcar:conditional")
            if key in tags
        )
        selected_key="(none)"
        selected_value="(missing)"
        for key in ("motorcar","motor_vehicle","vehicle","access"):
            value=str(tags.get(key,"")).strip().lower()
            if value:
                selected_key=key
                selected_value=value
                break
        if conditional_keys:
            decision="rejected_conditional_key_present"
        elif selected_key=="(none)":
            decision="allowed_no_explicit_access"
        elif selected_value in ALLOWED:
            decision="allowed_by_current_helper"
        else:
            decision="rejected_by_current_helper"
        return (
            selected_key, selected_value,
            ",".join(conditional_keys) if conditional_keys else "(none)",
            decision,
        )

    def _increment_json_tuple(self,table,values):
        key=json.dumps(list(values),ensure_ascii=False,separators=(",",":"))
        table[key]=table.get(key,0)+1

    def _record_effective_access_by_highway(self,table,highway,tags):
        values=self._effective_access_components(tags)
        counts=table.setdefault(str(highway),{})
        self._increment_json_tuple(counts,values)

    def _record_track_surface_access_joint(self,table,tags):
        access=self._effective_access_components(tags)
        self._increment_json_tuple(
            table,(
                str(tags.get("tracktype") or "(missing)").strip(),
                str(tags.get("surface") or "(missing)").strip(),
                *access,
            )
        )

    def _record_service_surface_access_joint(self,table,tags):
        access=self._effective_access_components(tags)
        self._increment_json_tuple(
            table,(
                str(tags.get("service") or "(missing)").strip(),
                str(tags.get("surface") or "(missing)").strip(),
                *access,
            )
        )

    def _serialize_joint_counts(self,table):
        return [
            {"tuple":json.loads(key),"count":count}
            for key,count in sorted(table.items())
        ]

'''
    source = replace_once(source, helper_anchor, helpers + helper_anchor, "effective access helper insertion")

    source = replace_once(
        source,
        '            self._record_highway_tag_dimensions(self.source_highway_tag_dimensions,hw,tags)\n',
        '            self._record_highway_tag_dimensions(self.source_highway_tag_dimensions,hw,tags)\n'
        '            self._record_effective_access_by_highway(self.source_effective_access_by_highway,hw,tags)\n'
        '            if hw=="track":\n'
        '                self._record_track_surface_access_joint(self.source_track_surface_access_joint,tags)\n'
        '            elif hw=="service":\n'
        '                self._record_service_surface_access_joint(self.source_service_surface_access_joint,tags)\n',
        "source effective-access hooks",
    )

    source = replace_once(
        source,
        '            self._record_regional_geometry_dimensions(hw,closed_value,area_value)\n',
        '            self._record_regional_geometry_dimensions(hw,closed_value,area_value)\n'
        '            self._record_effective_access_by_highway(self.regional_effective_access_by_highway,hw,tags)\n'
        '            if hw=="track":\n'
        '                self._record_track_surface_access_joint(self.regional_track_surface_access_joint,tags)\n'
        '            elif hw=="service":\n'
        '                self._record_service_surface_access_joint(self.regional_service_surface_access_joint,tags)\n',
        "regional effective-access hooks",
    )

    report_anchor = '''            "regionalGeometryDimensionsByHighway":{
                highway:{dimension:dict(sorted(values.items()))
                         for dimension,values in sorted(dimensions.items())}
                for highway,dimensions in sorted(self.regional_highway_geometry_dimensions.items())
            },
'''
    report_replacement = report_anchor + '''            "sourcePbfEffectiveAccessByHighway":{
                highway:self._serialize_joint_counts(values)
                for highway,values in sorted(self.source_effective_access_by_highway.items())
            },
            "regionalEffectiveAccessByHighway":{
                highway:self._serialize_joint_counts(values)
                for highway,values in sorted(self.regional_effective_access_by_highway.items())
            },
            "sourceTrackSurfaceEffectiveAccessJoint":
                self._serialize_joint_counts(self.source_track_surface_access_joint),
            "regionalTrackSurfaceEffectiveAccessJoint":
                self._serialize_joint_counts(self.regional_track_surface_access_joint),
            "sourceServiceSurfaceEffectiveAccessJoint":
                self._serialize_joint_counts(self.source_service_surface_access_joint),
            "regionalServiceSurfaceEffectiveAccessJoint":
                self._serialize_joint_counts(self.regional_service_surface_access_joint),
'''
    source = replace_once(source, report_anchor, report_replacement, "effective access report fields")

    validation_anchor = '''        def ordered(key):
            return dict(sorted(self.highway_class_accounting[key].items()))
'''
    validation = '''        for highway,count in seen.items():
            observed=sum(self.source_effective_access_by_highway.get(highway,{}).values())
            if observed!=count:
                raise RuntimeError("Source effective-access summary does not reconcile for "+
                                   highway+": ways="+str(count)+", observed="+str(observed))
        for highway,count in regional_kept.items():
            observed=sum(self.regional_effective_access_by_highway.get(highway,{}).values())
            if observed!=count:
                raise RuntimeError("Regional effective-access summary does not reconcile for "+
                                   highway+": ways="+str(count)+", observed="+str(observed))
        for highway,table,count in (
            ("track",self.source_track_surface_access_joint,seen.get("track",0)),
            ("service",self.source_service_surface_access_joint,seen.get("service",0)),
            ("regional track",self.regional_track_surface_access_joint,regional_kept.get("track",0)),
            ("regional service",self.regional_service_surface_access_joint,regional_kept.get("service",0)),
        ):
            observed=sum(table.values())
            if observed!=count:
                raise RuntimeError("Joint surface/effective-access table does not reconcile for "+
                                   highway+": ways="+str(count)+", observed="+str(observed))

        def ordered(key):
            return dict(sorted(self.highway_class_accounting[key].items()))
'''
    source = replace_once(source, validation_anchor, validation, "effective access reconciliation block")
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
    print("Effective-access joint tag diagnostics " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
