# POI tag slimming — Run #169 measurement

## Runtime compatibility contract

The Run #169 production search reads only:
- NAME_KEYS: name, alt_name, brand, official_name, short_name, old_name, name:ja, name:ja-Hira, name:ja_kana, operator.
- ADDRESS_PARTS: addr:province, addr:state, addr:city, addr:suburb, addr:quarter, addr:district, addr:place, addr:street, addr:housenumber.
- Postcode: postcode and addr:postcode.
- category is a top-level field and is preserved unchanged.

The slimming tool preserves all top-level record fields and the tags object shape, removing only unused tag keys and top-level duplicate tag values. The POI JSON array and gzip delivery format remain unchanged.

## Exact Run #169 before/after measurement

Input: Run #169 chiba-poi.json.gz, 90,734 records.

- Expanded JSON: 29,449,657 B -> 14,278,073 B (51.5% smaller).
- gzip file: 4,811,538 B -> 2,760,473 B.
- Node/V8 heapUsed after JSON.parse + global.gc(): 108.4 MiB -> 51.9 MiB.
- Node process RSS after parse: 212.0 MiB -> 108.9 MiB.

These are host Node/V8 measurements, not iPhone JavaScriptCore or total WebKit process memory.

The search equivalence harness completed 168 exact ordered-ID comparisons on Run #169 (84 queries x limits 1 and 12; 90,734 POIs + 17,394 addresses): PASS. The original 300 random sample variant exceeded the five-minute local execution window; CI uses 30 deterministic random samples for a repeatable bounded gate. Larger samples can be requested separately.

## Current boundary

This PR adds an offline transformation tool and tests against the exact Run #169 package. It does not yet alter the OSM PBF builder or the published package build workflow. Do not treat the tool as integrated into production generation until the builder invocation point is added and the next package rebuild passes manifest/hash checks. No iPhone memory reduction is claimed.
