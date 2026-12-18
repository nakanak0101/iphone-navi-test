# Streaming way-candidate to routing-edge crosswalk

## Purpose

The tool compares the bounded regional OSM way-candidate IDs in Chiba build-report.json with the way_id values actually emitted in chiba-routing.json.gz. It is a diagnostic only; it does not change the builder, route graph or eligibility rules.

## Build

Requires Go 1.24 or later.

```sh
go build -o audit_candidate_way_edge_presence tools/audit_candidate_way_edge_presence.go
```

## Run

```sh
./audit_candidate_way_edge_presence \
  --build-report /path/to/chiba-build-report.json \
  --routing /path/to/chiba-routing.json.gz \
  --out way-candidate-edge-crosswalk.json
```

The routing JSON.gz is read incrementally. The program first loads the comparatively small candidate-way sample ID set, then scans the root edges array one directed edge at a time. It does not decode the full routing graph into one in-memory JSON object.

## Validation and failure behavior

The tool fails closed if:
- the report does not explicitly set dataSnapshot.freshSourceBuild to true or false;
- the way audit scope is not regional_bbox_retained_ways_only;
- sampled candidate way IDs are empty, duplicated, or inconsistent with their highway bucket;
- the routing JSON has no root edges array, the gzip stream is corrupt/truncated, or total scanned edges disagree with build-report.directedEdges.

The output preserves source PBF, source date, fresh/reused flag, selection-rule version, full candidate counts, exported sample counts, truncated sample counts, matched/absent way IDs, emitted directed-edge counts, edge highway values and speeds.

## Interpretation

This is an existence crosswalk only. A way ID present in routing edges is not proof that a route selected the way, that the way is legal for motorcar use, or that it is physically passable. An absent way ID does not explain why the builder omitted it. Track sample ratios must not be extrapolated to all track candidates when the per-highway sample cap truncates the list.

The Run #158 crosswalk results are recorded in docs/RUN158_WAY_CANDIDATE_REVIEW.md. The tool is intentionally independent from the Chiba build workflow; it does not trigger a PBF rebuild or alter any package.
