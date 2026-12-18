#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_restriction_accounting_patch import patch_app_dir  # noqa: E402


def load_rules(path: Path):
    spec = importlib.util.spec_from_file_location("audited_routing_rules", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main() -> None:
    archive = ROOT / "iphone_navi_v1_6.zip"
    with tempfile.TemporaryDirectory(prefix="navi-restriction-accounting-test-") as temp:
        target = Path(temp)
        with zipfile.ZipFile(archive) as package:
            package.extractall(target)
        app_dir = target / "iphone_navi_v1_6"
        builder = app_dir / "tools" / "build_region.py"
        rules_path = app_dir / "tools" / "routing_rules.py"
        original = builder.read_text(encoding="utf-8")

        assert patch_app_dir(app_dir), "first patch must modify builder and routing rules"
        patched_builder = builder.read_text(encoding="utf-8")
        patched_rules = rules_path.read_text(encoding="utf-8")
        compile(patched_builder, str(builder), "exec")
        compile(patched_rules, str(rules_path), "exec")
        assert "turnRestrictionAccounting" in patched_builder
        assert '"scope":"source_pbf_all_restriction_relations"' in patched_builder
        assert '"sourcePbfRestrictionRelationsSeen":h.restriction_relations' in patched_builder
        assert '"turnRestrictionsUnsupportedScope":"source_pbf_all_restriction_relations"' in patched_builder
        assert "sum(h.turn_restriction_accounting.values()) != h.restriction_relations" in patched_builder
        app_path = app_dir / "js" / "app.js"
        patched_app = app_path.read_text(encoding="utf-8")
        assert "未対応形式 ${unsupported}件（取得元PBF全域の集計）" in patched_app
        assert "コンパイル候補の地域グラフ外" in patched_app
        assert patch_app_dir(app_dir) is False, "patch must be idempotent"
        assert builder.read_text(encoding="utf-8") == patched_builder
        assert original != patched_builder

        rules = load_rules(rules_path)
        simple_members = [("w", "from", "1"), ("n", "via", "2"), ("w", "to", "3")]
        fixtures = [
            ({"type":"restriction","restriction":"no_left_turn"}, simple_members, "compiled", "compiled"),
            ({"type":"restriction","restriction":"no_left_turn","except":"motorcar"}, simple_members, "except_motorcar", "filtered_by_profile"),
            ({"type":"restriction","restriction":"no_left_turn","restriction:conditional":"no_left_turn @ (Mo-Fr)"}, simple_members, "conditional_unsupported", "unsupported_semantics"),
            ({"type":"restriction","restriction":"no_left_turn"}, [("w","from","1"),("n","via","2"),("w","to","1")], "same_way_non_uturn_unsupported", "ambiguous"),
            ({"type":"restriction","restriction":"no_left_turn"}, [("w","from","1"),("w","via","2"),("w","to","3")], "via_way_or_invalid_members", "unsupported_semantics"),
            ({"type":"restriction","restriction":"no_left_turn"}, [("n","via","2"),("w","to","3")], "via_way_or_invalid_members", "malformed"),
            ({"type":"restriction","restriction":"no_entry"}, simple_members, "restriction_value_unsupported", "unsupported_semantics"),
        ]
        primary = {key:0 for key in rules.PRIMARY_TURN_RESTRICTION_DISPOSITIONS}
        for tags, members, reason, expected in fixtures:
            actual = rules.classify_turn_restriction_disposition(tags, members, reason)
            assert actual == expected, (reason, actual, expected)
            primary[actual] += 1
        assert sum(primary.values()) == len(fixtures), "primary dispositions must be mutually exclusive and exhaustive"
        assert primary["duplicate"] == 0
        dims = rules.turn_restriction_dimensions(
            {"type":"restriction","restriction":"only_right_turn","restriction:motorcar":"only_right_turn"},
            simple_members
        )
        assert dims["restrictionKind"] == "only"
        assert dims["viaType"] == "via_node"
        assert dims["vehicleApplicability"] == "motorcar"
        assert dims["conditional"] == "no"
        for tag, expected_vehicle in (
            ("restriction:hgv", "hgv"), ("restriction:bus", "bus"),
            ("restriction:bicycle", "bicycle"), ("restriction:foot", "foot"),
            ("restriction:taxi", "other"), ("restriction", "generic")
        ):
            vehicle_dims = rules.turn_restriction_dimensions(
                {"type":"restriction",tag:"no_left_turn"}, simple_members
            )
            assert vehicle_dims["vehicleApplicability"] == expected_vehicle
        assert rules.turn_restriction_dimensions({"type":"restriction"}, simple_members)["vehicleApplicability"] == "unknown"
        print("PASS: OSM restriction dispositions reconcile every fixture and secondary dimensions are recorded")


if __name__ == "__main__":
    main()
