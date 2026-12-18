#!/usr/bin/env python3
"""Add bounded way-ID/geometry samples for road-policy review (diagnostic only)."""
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
    required = (
        '"regionalEffectiveAccessByHighway"',
        '"regionalTrackSurfaceEffectiveAccessJoint"',
        '"regionalServiceSurfaceEffectiveAccessJoint"',
    )
    if not all(marker in source for marker in required):
        raise ValueError("Way-candidate audit requires the completed effective-access diagnostic patch")

    marker = '"regionalWayCandidateAudit"'
    if marker in source:
        return source
    if "self.regional_way_candidate_samples" in source:
        raise ValueError("Partial way-candidate audit patch detected")

    source = replace_once(
        source,
        "        self.regional_service_surface_access_joint={}\n",
        "        self.regional_service_surface_access_joint={}\n"
        "        self.regional_way_candidate_sample_limit=1000\n"
        "        self.regional_way_candidate_counts={}\n"
        "        self.regional_way_candidate_reason_counts={}\n"
        "        self.regional_way_candidate_samples={}\n"
        "        self.regional_way_candidate_truncated={}\n",
        "way-candidate audit initializers",
    )

    helper_anchor = "    def _serialize_joint_counts(self,table):\n"
    helpers = '''    def _regional_way_candidate_reasons(self,tags,closed_value):
        highway=str(tags.get("highway") or "")
        reasons=[]
        feature_classes={"services","rest_area","platform","corridor","elevator",
                         "bus_stop","crossing"}
        if highway in feature_classes:
            reasons.append("feature_or_nonroad_highway_review")
        if highway=="busway":
            reasons.append("implied_bus_only_access_review")
        if highway in {"planned","proposed"}:
            reasons.append("not_yet_built_highway_review")
        if highway=="raceway":
            reasons.append("special_purpose_access_review")
        if highway=="yes":
            reasons.append("unknown_highway_value_review")

        selected_key,selected_value,conditional_keys,decision=self._effective_access_components(tags)
        if selected_value in {"destination","customers","delivery"}:
            reasons.append("purpose_limited_access_review")

        if highway=="track":
            tracktype=str(tags.get("tracktype") or "").strip().lower()
            if tracktype in {"grade3","grade4","grade5","grade6"}:
                reasons.append("tracktype_grade3_plus_review")
            surface=str(tags.get("surface") or "").strip().lower()
            nonsealed_surfaces={"unpaved","ground","gravel","dirt","grass","wood",
                                "fine_gravel","mud","earth","sand","pebblestone",
                                "metal_grid","steel"}
            if surface in nonsealed_surfaces:
                reasons.append("nonsealed_surface_review")

        if highway=="service":
            subtype=str(tags.get("service") or "").strip().lower()
            special_subtypes={"drive-through","emergency_access","slipway","busstop",
                              "bus","taxi","pipestem"}
            if subtype in special_subtypes:
                reasons.append("special_service_subtype_review")
            if closed_value=="yes" and str(tags.get("area") or "").strip().lower()=="yes":
                reasons.append("closed_area_service_geometry_review")

        return reasons

    def _record_regional_way_candidate_audit(self,way_id,tags,valid_coords,closed_value):
        reasons=self._regional_way_candidate_reasons(tags,closed_value)
        if not reasons:
            return
        highway=str(tags.get("highway") or "(missing)")
        self.regional_way_candidate_counts[highway]=(
            self.regional_way_candidate_counts.get(highway,0)+1)
        reason_counts=self.regional_way_candidate_reason_counts.setdefault(highway,{})
        for reason in reasons:
            reason_counts[reason]=reason_counts.get(reason,0)+1

        samples=self.regional_way_candidate_samples.setdefault(highway,[])
        if len(samples)>=self.regional_way_candidate_sample_limit:
            self.regional_way_candidate_truncated[highway]=(
                self.regional_way_candidate_truncated.get(highway,0)+1)
            return

        lons=[float(node[1]) for node in valid_coords]
        lats=[float(node[2]) for node in valid_coords]
        bbox=[
            round(min(lons),7),round(min(lats),7),
            round(max(lons),7),round(max(lats),7),
        ]
        tag_keys=("tracktype","surface","smoothness","service","access","vehicle",
                  "motor_vehicle","motorcar","oneway","oneway:vehicle",
                  "oneway:motor_vehicle","oneway:motorcar","area","indoor",
                  "access:conditional","vehicle:conditional",
                  "motor_vehicle:conditional","motorcar:conditional")
        tag_snapshot={key:str(tags[key]) for key in tag_keys if key in tags}
        selected_key,selected_value,conditional_keys,decision=self._effective_access_components(tags)
        samples.append({
            "wayId":str(way_id),
            "highway":highway,
            "reasonCodes":reasons,
            "closedWay":closed_value,
            "validNodeCount":len(valid_coords),
            "endpointNodeIds":[str(valid_coords[0][0]),str(valid_coords[-1][0])],
            "bboxLonLat":bbox,
            "tagSnapshot":tag_snapshot,
            "effectiveAccess":{
                "selectedKey":selected_key,
                "selectedValue":selected_value,
                "conditionalKeys":conditional_keys,
                "currentHelperDecision":decision,
            },
        })

    def _regional_way_candidate_audit_report(self):
        return {
            "scope":"regional_bbox_retained_ways_only",
            "selectionRulesVersion":"v1",
            "reasonsAreOverlapping":True,
            "sampleLimitPerHighway":self.regional_way_candidate_sample_limit,
            "candidateWaysByHighway":dict(sorted(self.regional_way_candidate_counts.items())),
            "reasonCountsByHighway":{
                highway:dict(sorted(reasons.items()))
                for highway,reasons in sorted(self.regional_way_candidate_reason_counts.items())
            },
            "sampledWaysByHighway":{
                highway:rows
                for highway,rows in sorted(self.regional_way_candidate_samples.items())
            },
            "truncatedSampleCountsByHighway":dict(sorted(self.regional_way_candidate_truncated.items())),
            "note":"Review samples only; no way is excluded, reclassified, or changed by this diagnostic.",
        }

'''
    source = replace_once(
        source, helper_anchor, helpers + helper_anchor,
        "way-candidate audit helper insertion",
    )

    source = replace_once(
        source,
        "            self.ways.append((str(w.id),tags,coords))\n",
        "            self._record_regional_way_candidate_audit(str(w.id),tags,valid_coords,closed_value)\n"
        "            self.ways.append((str(w.id),tags,coords))\n",
        "regional retained-way audit hook",
    )

    report_anchor = '''            "regionalServiceSurfaceEffectiveAccessJoint":
                self._serialize_joint_counts(self.regional_service_surface_access_joint),
'''
    report_replacement = report_anchor + '''            "regionalWayCandidateAudit":self._regional_way_candidate_audit_report(),
'''
    source = replace_once(
        source, report_anchor, report_replacement,
        "way-candidate audit report field",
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
    print("Regional way-candidate audit " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
