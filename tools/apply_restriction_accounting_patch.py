#!/usr/bin/env python3
"""Add mutually exclusive OSM turn-restriction accounting to the Chiba builder."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


HELPERS = '''

PRIMARY_TURN_RESTRICTION_DISPOSITIONS = (
    "compiled", "outside_graph", "unsupported_semantics", "malformed",
    "ambiguous", "duplicate", "filtered_by_profile",
)


def classify_turn_restriction_disposition(tags, members, reason):
    """Return one mutually exclusive primary disposition for a relation."""
    if reason == "compiled":
        return "compiled"
    if reason == "except_motorcar":
        return "filtered_by_profile"
    if reason == "same_way_non_uturn_unsupported":
        return "ambiguous"
    if reason == "via_way_or_invalid_members":
        has_via_way = any(
            str(role).lower() == "via" and str(member_type).lower() in ("w", "way")
            for member_type, role, _ in members
        )
        return "unsupported_semantics" if has_via_way else "malformed"
    if reason in ("conditional_unsupported", "restriction_value_unsupported"):
        return "unsupported_semantics"
    return "malformed"


def turn_restriction_dimensions(tags, members):
    """Return overlapping secondary dimensions; these are not primary totals."""
    restriction = (
        tags.get("restriction:motorcar") or tags.get("restriction:motor_vehicle") or
        tags.get("restriction:vehicle") or tags.get("restriction") or ""
    )
    kind = "only" if str(restriction).startswith("only_") else (
        "no" if str(restriction).startswith("no_") else "unknown"
    )
    via_nodes = [m for m in members if str(m[1]).lower() == "via" and str(m[0]).lower() in ("n", "node")]
    via_ways = [m for m in members if str(m[1]).lower() == "via" and str(m[0]).lower() in ("w", "way")]
    from_count = sum(1 for m in members if str(m[1]).lower() == "from" and str(m[0]).lower() in ("w", "way"))
    to_count = sum(1 for m in members if str(m[1]).lower() == "to" and str(m[0]).lower() in ("w", "way"))
    if via_ways:
        via_type = "via_way"
    elif len(via_nodes) == 1:
        via_type = "via_node"
    elif not via_nodes:
        via_type = "missing_via"
    else:
        via_type = "multiple_via_nodes"
    if from_count == 1 and to_count == 1 and len(via_nodes) == 1 and not via_ways:
        member_resolution = "simple_via_node"
    elif via_ways:
        member_resolution = "via_way"
    else:
        member_resolution = "missing_or_multiple_members"
    if "restriction:motorcar" in tags:
        vehicle = "motorcar"
    elif "restriction:motor_vehicle" in tags:
        vehicle = "motor_vehicle"
    elif "restriction:vehicle" in tags:
        vehicle = "vehicle"
    elif "restriction:hgv" in tags:
        vehicle = "hgv"
    elif "restriction:bus" in tags:
        vehicle = "bus"
    elif "restriction:bicycle" in tags:
        vehicle = "bicycle"
    elif "restriction:foot" in tags:
        vehicle = "foot"
    elif any(key.startswith("restriction:") and not key.endswith(":conditional") for key in tags):
        vehicle = "other"
    elif "restriction" in tags:
        vehicle = "generic"
    else:
        vehicle = "unknown"
    conditional = any(str(key).endswith(":conditional") for key in tags)
    return {
        "restrictionKind": kind,
        "viaType": via_type,
        "conditional": "yes" if conditional else "no",
        "vehicleApplicability": vehicle,
        "memberResolution": member_resolution,
    }
'''


def patch_routing_rules(source: str) -> str:
    marker = "def classify_turn_restriction_disposition("
    if marker in source:
        required = (
            'return "filtered_by_profile"',
            'return "ambiguous"',
            'return "unsupported_semantics" if has_via_way else "malformed"',
            '"vehicleApplicability": vehicle',
        )
        missing = [x for x in required if x not in source]
        if missing:
            raise ValueError("Restriction classification helper is incomplete: " + ", ".join(missing))
        return source
    anchor = '''    return {"fromWay": found["from"][0], "toWay": found["to"][0],
            "viaNode": found["via_node"][0], "kind": "only" if restriction.startswith("only_") else "no",
            "restriction": restriction}, "compiled"'''
    if source.count(anchor) != 1:
        raise ValueError("Expected exactly one compile_turn_restriction return anchor")
    return source.replace(anchor, anchor + HELPERS, 1)


def patch_build_region(source: str) -> str:
    marker = "self.turn_restriction_accounting"
    if marker in source:
        required = (
            "classify_turn_restriction_disposition(tags,members,reason)",
            "turnRestrictionAccounting",
            "sum(h.turn_restriction_accounting.values()) != h.restriction_relations",
        )
        missing = [x for x in required if x not in source]
        if missing:
            raise ValueError("Builder accounting patch is incomplete: " + ", ".join(missing))
        return source

    new_import = "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction, classify_turn_restriction_disposition, turn_restriction_dimensions, barrier_blocks_motor_vehicle"
    import_lines = [line for line in source.splitlines() if line.strip().startswith("from routing_rules import ")]
    if len(import_lines) != 1:
        raise ValueError("Expected exactly one routing_rules import; found " + str(len(import_lines)))
    patched = source.replace(import_lines[0], new_import, 1)

    new_init = """        super().__init__()
        self.poly=poly;self.bounds=poly.bounds;self.ways=[];self.pois=[];self.addresses=[]
        self.restriction_relations=0;self.turn_restrictions=[];self.unsupported_turn_restrictions=0
        self.unsupported_access_ways=0;self.unsupported_oneway_ways=0;self.blocked_barrier_nodes=set()
        self.turn_restriction_accounting={key:0 for key in ("compiled","outside_graph","unsupported_semantics","malformed","ambiguous","duplicate","filtered_by_profile")}
        self.turn_restriction_reasons={}
        self.turn_restriction_dimensions={key:{} for key in ("restrictionKind","viaType","conditional","vehicleApplicability","memberResolution")}"""
    init_lines = [line for line in patched.splitlines() if "self.restriction_relations=0" in line and "self.turn_restrictions=[]" in line]
    if len(init_lines) != 1:
        raise ValueError("Expected exactly one Collector initializer; found " + str(len(init_lines)))
    patched = patched.replace(init_lines[0], new_init, 1)

    old_relation = """    def relation(self,r):
        tags=dict(r.tags)
        if tags.get("type")!="restriction":return
        self.restriction_relations += 1
        members=[(str(m.type),str(m.role),str(m.ref)) for m in r.members]
        rule,reason=compile_turn_restriction(tags,members)
        if rule:
            self.turn_restrictions.append(rule)
        elif reason not in ("except_motorcar",):
            self.unsupported_turn_restrictions += 1"""
    new_relation = """    def relation(self,r):
        tags=dict(r.tags)
        if tags.get("type")!="restriction":return
        self.restriction_relations += 1
        members=[(str(m.type),str(m.role),str(m.ref)) for m in r.members]
        rule,reason=compile_turn_restriction(tags,members)
        disposition=classify_turn_restriction_disposition(tags,members,reason)
        self.turn_restriction_accounting[disposition] += 1
        self.turn_restriction_reasons[reason]=self.turn_restriction_reasons.get(reason,0)+1
        for key,value in turn_restriction_dimensions(tags,members).items():
            counts=self.turn_restriction_dimensions[key]
            counts[value]=counts.get(value,0)+1
        if rule:
            self.turn_restrictions.append(rule)
        elif disposition not in ("filtered_by_profile",):
            self.unsupported_turn_restrictions += 1"""
    if patched.count(old_relation) != 1:
        raise ValueError("Expected exactly one Collector.relation handler")
    patched = patched.replace(old_relation, new_relation, 1)

    old_outside = "    turn_restrictions_outside_graph=len(h.turn_restrictions)-len(turn_restrictions)"
    new_outside = """    turn_restrictions_outside_graph=len(h.turn_restrictions)-len(turn_restrictions)
    h.turn_restriction_accounting["compiled"] -= turn_restrictions_outside_graph
    h.turn_restriction_accounting["outside_graph"] += turn_restrictions_outside_graph
    if sum(h.turn_restriction_accounting.values()) != h.restriction_relations:
        raise SystemExit("Turn restriction accounting does not reconcile: " + json.dumps({
            "found": h.restriction_relations, "primary": h.turn_restriction_accounting
        }, ensure_ascii=False))"""
    if patched.count(old_outside) != 1:
        raise ValueError("Expected exactly one outside-graph calculation")
    patched = patched.replace(old_outside, new_outside, 1)

    old_field = '"turnRestrictionsOutsideGraph":turn_restrictions_outside_graph,'
    new_field = old_field + (
        '\n       "sourcePbfRestrictionRelationsSeen":h.restriction_relations,'
        '\n       "turnRestrictionsUnsupportedScope":"source_pbf_all_restriction_relations",'
        '\n       "turnRestrictionsOutsideGraphScope":"compiled_candidates_not_in_regional_graph",'
        '\n       "turnRestrictionAccounting":{"scope":"source_pbf_all_restriction_relations","found":h.restriction_relations,'
        '"primary":h.turn_restriction_accounting,"reasons":h.turn_restriction_reasons,"dimensions":h.turn_restriction_dimensions,'
        '"regionalGraph":{"compiled":len(turn_restrictions),"compiledOutsideGraph":turn_restrictions_outside_graph}},'
    )
    if patched.count(old_field) != 2:
        raise ValueError("Expected metadata and build-report restriction fields")
    patched = patched.replace(old_field, new_field)
    return patched


def patch_app(source: str) -> str:
    marker = "未対応形式 ${unsupported}件（取得元PBF全域の集計）"
    if marker in source:
        return source
    old = "if(restrictions) status(`右左折規制 ${compiled}件を適用 · 未対応形式 ${unsupported}件 · 道路網外 ${outside}件。標識・現地規制を優先してください`);"
    new = "if(restrictions) status(`右左折規制 ${compiled}件を適用 · 未対応形式 ${unsupported}件（取得元PBF全域の集計） · コンパイル候補の地域グラフ外 ${outside}件。標識・現地規制を優先してください`);"
    if source.count(old) != 1:
        raise ValueError("Expected exactly one legacy restriction status line")
    return source.replace(old, new, 1)


def patch_app_dir(app_dir: Path) -> bool:
    tools = app_dir / "tools"
    rules_path = tools / "routing_rules.py"
    builder_path = tools / "build_region.py"
    app_path = app_dir / "js" / "app.js"
    required_paths = (rules_path, builder_path, app_path)
    missing = [str(path) for path in required_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("Expected runtime/builder files: " + ", ".join(missing))
    rules_old = rules_path.read_text(encoding="utf-8")
    builder_old = builder_path.read_text(encoding="utf-8")
    app_old = app_path.read_text(encoding="utf-8")
    rules_new = patch_routing_rules(rules_old)
    builder_new = patch_build_region(builder_old)
    app_new = patch_app(app_old)
    if rules_new != rules_old:
        rules_path.write_text(rules_new, encoding="utf-8")
    if builder_new != builder_old:
        builder_path.write_text(builder_new, encoding="utf-8")
    if app_new != app_old:
        app_path.write_text(app_new, encoding="utf-8")
    return rules_new != rules_old or builder_new != builder_old or app_new != app_old


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("OSM restriction accounting patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
