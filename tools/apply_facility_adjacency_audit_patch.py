#!/usr/bin/env python3
"""Add a shared-OSM-node adjacency audit for regional PA/SA feature outlines."""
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
    marker = '"regionalFacilityAdjacencyAudit"'
    if marker in source:
        return source
    if "def _regional_facility_adjacency_audit_report" in source:
        raise ValueError("Partial facility-adjacency patch detected")
    if '"regionalWayCandidateAudit"' not in source:
        raise ValueError("Facility adjacency audit requires the regional way-candidate diagnostic")

    helper_anchor = "    def _regional_way_candidate_audit_report(self):\n"
    helpers = '''    def _regional_facility_adjacency_audit_report(self):
        feature_highways={"services","rest_area"}
        road_highways={
            "motorway","motorway_link","trunk","trunk_link","primary","primary_link",
            "secondary","secondary_link","tertiary","tertiary_link","unclassified",
            "residential","living_street","service","track","road",
        }
        sample_limit_per_facility=50
        features={}
        node_to_facilities={}

        for way_id,tags,coords in self.ways:
            highway=str(tags.get("highway") or "")
            if highway not in feature_highways:
                continue
            refs=[str(row[0]) for row in coords if row is not None]
            if len(refs)<4:
                continue
            closed=refs[0]==refs[-1]
            feature={
                "facilityWayId":str(way_id),
                "highway":highway,
                "name":str(tags.get("name") or ""),
                "areaTag":str(tags.get("area") or "(missing)"),
                "closedWay":closed,
                "validNodeCount":len(refs),
                "sharedNodeRoadWayCount":0,
                "sampledRoadWays":[],
                "truncatedRoadWaySamples":0,
            }
            features[str(way_id)]=feature
            for node_id in set(refs):
                node_to_facilities.setdefault(node_id,[]).append(str(way_id))

        for way_id,tags,coords in self.ways:
            highway=str(tags.get("highway") or "")
            if highway not in road_highways:
                continue
            refs=[str(row[0]) for row in coords if row is not None]
            if not refs:
                continue
            road_nodes=set(refs)
            matched={}
            for node_id in road_nodes:
                for facility_id in node_to_facilities.get(node_id,()):
                    matched.setdefault(facility_id,[]).append(node_id)
            if not matched:
                continue

            first_node=refs[0]
            last_node=refs[-1]
            access_key,access_value,conditional_keys,access_decision=(
                self._effective_access_components(tags)
            )
            road_record={
                "roadWayId":str(way_id),
                "highway":highway,
                "name":str(tags.get("name") or ""),
                "serviceSubtype":str(tags.get("service") or "(missing)"),
                "onewayDirection":oneway_direction(tags),
                "endpointNodeIds":[first_node,last_node],
                "selectedAccess":{
                    "key":access_key,
                    "value":access_value,
                    "conditionalKeys":conditional_keys,
                    "currentHelperDecision":access_decision,
                },
            }
            for facility_id,shared_nodes in matched.items():
                feature=features[facility_id]
                feature["sharedNodeRoadWayCount"]+=1
                if len(feature["sampledRoadWays"])>=sample_limit_per_facility:
                    feature["truncatedRoadWaySamples"]+=1
                    continue
                record=dict(road_record)
                record["sharedNodeIds"]=sorted(shared_nodes)[:20]
                record["sharedNodeCount"]=len(shared_nodes)
                record["sharedAtRoadEndpoint"]=(
                    first_node in shared_nodes or last_node in shared_nodes
                )
                feature["sampledRoadWays"].append(record)

        by_highway={}
        for feature in features.values():
            highway=feature["highway"]
            by_highway[highway]=by_highway.get(highway,0)+1

        return {
            "scope":"regional_bbox_retained_ways_only",
            "featureWaysByHighway":dict(sorted(by_highway.items())),
            "facilitySampleCount":len(features),
            "facilities":[features[key] for key in sorted(features)],
            "sampleLimitPerFacility":sample_limit_per_facility,
            "interpretation":"A shared OSM node is topology adjacency only. It is not proof of a drivable entrance, legal access, correct carriageway direction, or a valid route.",
        }

'''
    source = replace_once(
        source, helper_anchor, helpers + helper_anchor,
        "facility adjacency helper insertion",
    )
    report_anchor = '''            "regionalWayCandidateAudit":self._regional_way_candidate_audit_report(),
'''
    report_replacement = report_anchor + '''            "regionalFacilityAdjacencyAudit":self._regional_facility_adjacency_audit_report(),
'''
    source = replace_once(
        source, report_anchor, report_replacement,
        "facility adjacency report field",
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
    print("Regional PA/SA shared-node adjacency audit " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
