# CSR connectivity analysis — Run #138 reference

The included result is copied from the user-supplied navi-claude-improvements-20261222.zip and refers specifically to Run #138, not the current Run #169 package.

Reported values:
- 1,944,978 nodes, 4,173,284 directed edges.
- 5,403 strongly connected components.
- Largest SCC: 1,922,802 nodes (98.86%).
- Outside largest SCC: 22,176 nodes (1.14%).
- Singleton components: 4,127.
- Other components containing 100+ nodes: 22.
- 20 reference anchors checked; none outside the largest SCC.
- Largest-component membership bitset: 243,123 bytes, little-bit-order, SHA-256 a52dd60048cd1cedc48e1138a8b64a379611c226ab0b91e02b73de90cbe2a56b.

Interpretation:
- The outer 1.14% is not automatically erroneous. It includes region-boundary clipping, genuinely disconnected private roads and directed dead ends.
- SCC membership is a reachability signal, not a legal-access or physical-passability decision.
- A future nearest-node/nearest-segment experiment may prefer candidates in the largest SCC, but must retain a fallback to avoid rejecting valid one-way destinations.
- Do not wire this into the production JSON router. NAVICSR1 remains experimental/default-off.

This PR adds a reproducible CSR connectivity report CLI and a synthetic test only. It does not have the original Run #138 CSR binary to rerun the historic metric; the JSON reference is user supplied. A new report should be generated only when the matching CSR artifact and manifest are available.
