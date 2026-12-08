# Chiba regional catalog integrity patch (experiment)

Status: isolated build-pipeline correction. It is not a production release and has not been deployed.

## Finding from the real Actions artifact

The Chiba package artifact `16059829091` (`iphone-navi-chiba-offline-package`, created 2026-12-07) was downloaded and inspected. The actual `data/catalog.json` and `data/regions/chiba/build-report.json` contained four regional entries.

The routing gzip, POI gzip, and address gzip entries had SHA-256 values that matched their actual bytes and matched between catalog and build report. The PMTiles entry had its size but no SHA-256 in either generated manifest.

The source cause was confirmed in the extracted `tools/build_region.py`:
```python
if p.suffix!=".pmtiles":entry["sha256"]=sha256(p)
```
The explicit suffix condition excluded PMTiles from the shared file metadata used by both the build report and catalog. The builder already computed a PMTiles hash for the package version string, so the omission was not needed to avoid hashing; it only omitted the digest field.

## Correction

`tools/apply_catalog_integrity_patch.py` changes the one verified source line to:
```python
entry["sha256"]=sha256(p)
```

It fails closed if the known source anchor is missing or ambiguous, verifies the result, and is idempotent. The experiment's Chiba build workflow applies it to the extracted source archive, checks repeat application, verifies the exclusion is gone, and runs its fixture regression before building.

The existing release validator already checks catalog file sizes and SHA-256 fields. Once PMTiles has a digest, it is covered by the same integrity check rather than being an unchecked exception.

## Artifact values used by the regression fixture

The fixture `tests/offline-cache/fixtures/chiba-catalog-20261207.json` records the actual artifact's region version, paths, sizes and three original hashes. It also records the independently computed PMTiles SHA-256 from the downloaded PMTiles bytes:

| File | Bytes | SHA-256 |
|---|---:|---|
| `chiba-routing.json.gz` | 77,200,937 | `a64e0bc4e707a51c4f59212ee3e6bab485e295afe42c05f64c0910a65282566b` |
| `chiba-poi.json.gz` | 4,802,398 | `c85e1ca1e9245515aff9dcb2e9ab9f04414445ed369c179afe003242c406ad84` |
| `chiba-addresses.json.gz` | 502,175 | `de4415489115ad1b89089346f29132db1443d80af5bf4441ba202236c84a30db` |
| `chiba.pmtiles` | 98,901,147 | `1fbf8b1614a4cd9976b6983b010ce6a8c57e90b2904d030cd144b73b64281730` |

The fixture comment distinguishes the original generated catalog (PMTiles digest absent) from the independently computed digest. The adapter tests require the missing digest to fail closed until the corrected builder emits it, and then verify that the normalized manifest works without an external hash override.

## Validation scope and remaining gates

- Patcher fixture checks exact source transformation, Python syntax, PMTiles and gzip digest generation, repeat-application stability, and unknown-source fail-closed behavior.
- JavaScript tests use the captured Chiba catalog shape and exact artifact sizes/hashes to verify adapter normalization and connection to the atomic package store.
- These are deterministic tests. They do not prove a newly rebuilt OSM/PMTiles artifact, browser Range/CORS behavior, iPhone Safari IndexedDB durability, or memory safety.
- The production source archive, production branch, PR #2, GitHub Pages and deployment remain untouched by this experiment. PR #2 remains Draft/open/unmerged.
