# Safe Mode UI string corrections

Status: isolated string-only candidate based on the exact Run #169 package.

Changes:
- Replace the corrupted legend with: オフライン地図のみ · 道路データは未読込（Safe Mode）
- Remove the repeated-failure hint that suggests enabling a CSR runtime experiment flag, because this package does not ship a production CSR routing runtime.

Validation:
- CI proves tests/ui-strings.test.js fails on the unmodified Run #169 artifact.
- The exact two-string patcher is idempotent and fails closed if the expected source anchors drift.
- The same UI string test and node --check pass after patching.

No routing behavior, GPS, graph payload, SchemaVersion 3 JSON.gz, CSR default, data files or map controls are changed. No real iPhone visual test is claimed.
