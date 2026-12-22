# Passenger-car highway allow-list candidate

Status: isolated builder patch candidate; no PBF rebuild or routing-default change in this PR.

## Run #138 observed highway mix (user-supplied evidence bundle)

Run #138 had 4,173,284 directed routing edges. The deny-list allowed through:
track 637,485; raceway 3,056; corridor 438; platform 296; bus_stop 166; elevator 80; planned 52; yes 8; crossing 2; busway 1.

The allow-list candidate classifies 4,099 of those edges (0.098%) as non-car highway values. This is a routing correctness cleanup, not a meaningful memory optimization.

## Track handling

track is 637,485 edges (15.275%). The candidate supports:
- NAVI_TRACK_POLICY=all (default; preserve current inclusion),
- paved_or_good,
- none.

The default remains all. Do not choose a stricter default before rebuilding from PBF and re-running the Chiba golden routes / rural reachability checks under each policy.

## Validation scope

CI extracts the repository's pinned V1.6.1 source archive, applies the exact anchored patch to a temporary copy, checks idempotency and unknown-source fail-closed behavior, compiles synthetic road ways, and runs the existing routing_rules_test.py suite.

No actual PBF rebuild, new edge-count report or production path comparison is claimed in this PR. The 4,099 / 0.098% measurement is from the supplied Run #138 results, not Run #169.
