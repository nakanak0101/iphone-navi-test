# iPhone NAVI temporary preview and local data import

This branch is isolated from main and production. It does not enable GitHub Pages,
change deployment configuration, merge a PR, or publish a release.

## Temporary HTTPS preview

This branch contains a GitHub Codespaces devcontainer configured with a private
forwarded port 4173. Open the branch in GitHub, create a Codespace, and in its
terminal run:

```bash
bash .devcontainer/start-preview.sh
```

The script downloads the existing Run #165 Actions artifact by its run ID and
serves the app on port 4173. The Codespace must stay running. Its forwarded
HTTPS address is temporary and private. Never change the port visibility to Public.

Codespaces usage/availability is subject to the account's plan and quota.

## Local iPhone ZIP import — proposed next code phase

The intended user flow is:
1. Open this private HTTPS preview in Safari on iPhone.
2. Tap Settings -> Local data -> Select ZIP from Files.
3. Select a previously downloaded Chiba offline package ZIP.
4. Validate ZIP entry paths, required files, manifest/schema, byte sizes and checksums.
5. Show a preview/confirmation before writing.
6. Import to an isolated staging namespace in IndexedDB.
7. Verify read-back and asset inventory, then atomically mark the region installed.
8. On any failure, discard staging data and preserve the current installed region.
9. Keep normal online package download unchanged; expose local ZIP import as a separate action.

**Not implemented yet:** the current Run #165 app does not yet have a verified ZIP
file picker/import pipeline. iOS Safari File API / ZIP parsing / IndexedDB import
needs implementation and tests before this flow can be used. Do not claim that
selecting the ZIP already works.

## Safety

- Use existing schemaVersion 3 package format as authoritative.
- No road graph, MapLibre, PMTiles, routing, CSR defaults or online download behavior changes.
- No Pages, deployment, merge, release, or production branch modification.
- Do not import untrusted ZIPs without strict path traversal, duplicate entry,
  decompression size and checksum validation.
- Do not replace an existing region until staging validation and read-back pass.
