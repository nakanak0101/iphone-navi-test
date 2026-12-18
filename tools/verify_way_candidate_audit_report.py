#!/usr/bin/env python3
"""Verify that regional way-candidate measurements match the source snapshot provenance."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def build_status(report: dict[str, Any]) -> dict[str, Any]:
    snapshot = report.get("dataSnapshot")
    if not isinstance(snapshot, dict):
        raise ValueError("build-report.json is missing dataSnapshot provenance")

    fresh = snapshot.get("freshSourceBuild")
    if not isinstance(fresh, bool):
        raise ValueError("dataSnapshot.freshSourceBuild must be an explicit boolean")

    accounting = report.get("highwayClassAccounting")
    if not isinstance(accounting, dict):
        accounting = {}
    audit = accounting.get("regionalWayCandidateAudit")
    audit_available = isinstance(audit, dict)

    if fresh:
        if not audit_available:
            raise ValueError(
                "fresh source build is missing highwayClassAccounting.regionalWayCandidateAudit"
            )
        if audit.get("scope") != "regional_bbox_retained_ways_only":
            raise ValueError("way-candidate audit has an unexpected or missing scope")
        counts = audit.get("candidateWaysByHighway")
        samples = audit.get("sampledWaysByHighway")
        if not isinstance(counts, dict) or not isinstance(samples, dict):
            raise ValueError("way-candidate audit is missing count/sample maps")
        status = "measured_fresh_source"
        reason = "Regional OSM way candidates were measured from this fresh source build."
    elif audit_available:
        status = "measurement_present_on_reused_snapshot"
        reason = (
            "The reused source snapshot contains a prior way-candidate measurement; "
            "it is not a fresh measurement for this workflow run."
        )
        counts = audit.get("candidateWaysByHighway")
        counts = counts if isinstance(counts, dict) else {}
    else:
        status = "not_measured_reused_source_snapshot"
        reason = (
            "The OSM source was not freshly built and the reused package has no "
            "way-candidate audit. Do not treat this run as a regional way-ID measurement."
        )
        counts = {}

    return {
        "schemaVersion": 1,
        "status": status,
        "measurementAvailable": bool(audit_available),
        "freshSourceBuild": fresh,
        "sourcePbf": snapshot.get("sourcePbf"),
        "sourcePbfDate": snapshot.get("sourcePbfDate"),
        "sourceWorkflowRunId": snapshot.get("sourceWorkflowRunId"),
        "candidateHighwayClasses": len(counts),
        "reason": reason,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--status-output", required=True, type=Path)
    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError("build-report.json root must be an object")
    status = build_status(report)

    args.status_output.parent.mkdir(parents=True, exist_ok=True)
    args.status_output.write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
