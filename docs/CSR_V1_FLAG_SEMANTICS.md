# NAVICSR1 v1 edge flag semantics

Status: documentation-only clarification of the currently implemented CSR 1.0 format. This document does not change bytes, section layout, loader behavior, or the production routing format.

## Canonical edge_flags definition

The current CSR binary builder and `experiments/csr-graph.js` use the same bit assignments:

| Bit | Mask | Meaning | Source JSON field |
|---:|---:|---|---|
| 0 | 0x0001 | Toll road | `edge.toll === true` |
| 1 | 0x0002 | Bridge | `edge.bridge` is present and not `"no"` |
| 2 | 0x0004 | Tunnel | `edge.tunnel` is present and not `"no"` |
| 3–15 | — | Reserved; must be zero in v1 | — |

The values are defined by `tools/build_csr_binary.py` and exported as `FLAG_TOLL=1`, `FLAG_BRIDGE=2`, and `FLAG_TUNNEL=4` in `experiments/csr-graph.js`. Any previous prose suggesting bridge=1, tunnel=2, toll=4 is incorrect for this implementation and must not be copied forward.

## Attribute ownership

In v1.0, flags are edge-level attributes. The CSR builder populates them from each source JSON edge. Way-level metadata is not stored as an alternative source of truth in the binary sections.

If a future format adds way-level flags, precedence must be explicit:
1. edge-level value is authoritative for routing behavior;
2. way-level value may be a compact fallback only if the builder proves that all edges for that way agree;
3. conflicting edge/way values must fail validation or set a documented conflict marker; never silently overwrite edge data.

Do not add a second representation until tests cover agreement, edge override, missing way metadata, and conflict behavior.

## Compatibility / scope

- Format remains NAVICSR1 1.0.
- No section order or byte layout changes.
- `schemaVersion: 3` JSON.gz remains the production routing format.
- CSR remains an isolated experiment and default-off.
- This document is not a claim of turn-restriction legality or iPhone Safari performance.
