# Temporary HTTPS test access for iPhone Safari

Status: helper scripts and instructions only. PowerShell execution has not yet been run on a Windows PC, and no physical iPhone test is claimed. This does not deploy the app, publish GitHub Pages, or change Firebase.

## Goal

Open a successfully built Chiba offline package on a real iPhone using Safari over HTTPS, while the static files remain in an extracted directory on the Windows PC. The PC serves only that directory on `127.0.0.1`; Cloudflare Quick Tunnel provides a temporary HTTPS URL and email check.

## Requirements

- A Chiba offline package ZIP from a **successful** GitHub Actions run.
- Windows PowerShell and Python 3.7 or later (required by the threaded test server).
- `cloudflared` installed and available in PATH, version **2026.9.2 or later**. The minimum version is required for Quick Tunnel email protection.
- An email inbox that can receive Cloudflare's one-time PIN.

Official Cloudflare documentation:
- [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- [cloudflared downloads](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)

## 1. Extract and verify the package

Download the `iphone-navi-chiba-offline-package` artifact from a successful workflow run and extract it to a dedicated folder, for example:

`C:\\iPhoneNaviTest\\chiba-package`

The folder passed to the script must contain `index.html` directly, not another nested folder containing it. Do not point the server at Downloads, the repository root, or a general-purpose folder.

Before serving it, run the package verifier from the repository checkout:

```powershell
.\tools\iphone-test-https\verify-offline-package.ps1 -PackageDir "C:\iPhoneNaviTest\chiba-package"
```

The verifier checks the Chiba catalog entry, `build-info.json` provenance (source commit and Actions run ID), and the exact top-level `js/*.js` inventory. It rejects both JavaScript files missing from `runtimeJs` and unlisted extra JavaScript files, then verifies every listed file's byte size and SHA-256. Do not continue to the tunnel step unless it prints `PASS`. This is an integrity/provenance check; it does not prove the iPhone has enough storage or that Safari can keep the PWA alive offline.

## 2. Start the local static server

Open PowerShell in the repository checkout and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\tools\iphone-test-https\start-local-server.ps1 -PackageDir "C:\iPhoneNaviTest\chiba-package"
```

Keep this PowerShell window open. The script checks for core package files and starts the repository's `range_static_server.py` on `127.0.0.1:8080` only. Unlike Python's basic `http.server` command, this helper supports single-byte HTTP Range requests with `206 Partial Content`, which the PMTiles reader needs to fetch archive sections. It streams the requested byte interval in bounded 256 KiB reads, answers HEAD metadata requests, rejects malformed/unsatisfiable ranges, blocks path traversal and symlinks escaping the extracted package, and never binds to `0.0.0.0` or the PC's LAN address.

To use another port, add `-Port 8090` to this command and use the same port in the tunnel command.

## 3. Start the email-protected HTTPS tunnel

Open a **second** PowerShell window in the repository checkout and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\tools\iphone-test-https\start-quick-tunnel.ps1 -AllowedEmail "YOUR_EMAIL@example.com"
```

Use the same email address that will receive the one-time PIN. The script checks the installed `cloudflared` version and confirms the local server is listening. It refuses to start if email protection is not supported, rather than silently creating an unprotected public tunnel.

Cloudflare prints a temporary URL similar to `https://random-words.trycloudflare.com`. The exact hostname changes when a new Quick Tunnel is started.

## 4. Open it on iPhone

1. On the iPhone, open the printed HTTPS URL in Safari.
2. Complete Cloudflare's email PIN check.
3. Confirm the app shell loads and the browser can retrieve the package files.
4. Continue with the real-device checklist in [IPHONE_SAFARI_FIELD_TEST_2026-12-15.md](IPHONE_SAFARI_FIELD_TEST_2026-12-15.md).
5. For Home Screen/PWA testing, add the HTTPS site to the Home Screen only after the shell has loaded successfully.

The package ZIP itself is not a PWA host; extract it first and serve the folder containing `index.html`.

## 5. Stop and clean up

Press **Ctrl+C** in the tunnel window, then press **Ctrl+C** in the local-server window. The temporary URL stops working when the Quick Tunnel process exits. Delete the extracted test folder when it is no longer needed.

## Safety boundaries

- The tunnel exposes the selected static package to the Internet, protected by Cloudflare's email check. Anyone who can pass that email check can access the package while the tunnel is running.
- Serve only the extracted test package. Never point this server at a folder containing credentials, private documents, source-control secrets, or unrelated files.
- Keep the email-protected tunnel and local server running only for the test session. Do not treat a Quick Tunnel as production hosting.
- The local server binds to loopback; do not change it to `0.0.0.0` or a LAN address.
- Do not put personal information, tokens, API keys, or private user data in the package.
- This route does not publish to GitHub Pages or Firebase and does not modify production deployment settings.


## Upstream authentication caveat (checked 2026-12-15)

Cloudflare's official documentation now describes email PIN protection for Quick Tunnels through `--allowed-mail` (cloudflared 2026.9.2 or later):
https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/

However, the upstream cloudflared issue [#1752](https://github.com/cloudflare/cloudflared/issues/1752) remains open as checked on 2026-12-15. It reports that an email-authenticated Quick Tunnel can challenge the same browser again only seconds after a successful PIN login. Later comments include Windows and iPhone reproductions; the exact root cause and a verified fixed release are not established.

Therefore, treat this route as **not yet confirmed reliable for the full PWA test**. After completing the PIN step, verify that the app shell, JavaScript, CSS, manifest, and subsequent requests all continue loading. If Safari is repeatedly redirected to the email check or receives authentication errors, stop both processes and record the result. **Do not remove `--allowed-mail` to work around the problem**, because that would expose the package to anyone holding the temporary URL.

A private alternative candidate is Tailscale Serve: it can proxy a loopback HTTP server to an HTTPS URL available only within the same tailnet, with access governed by tailnet ACLs. It requires Tailscale on both the PC and iPhone and HTTPS certificates enabled for the tailnet. It is a separate option, not part of these scripts:
https://tailscale.com/docs/use-cases/application-testing/share-local-dev-server-with-team

Tailscale is not a guaranteed iPhone fallback either: upstream issue [#19147](https://github.com/tailscale/tailscale/issues/19147) records Safari HTTPS/DNS failures on some iOS devices; a comment dated 2026-12-12 reports iPhone 13 / iOS 27.2.1 and a tailnet-policy workaround. Test the actual iPhone before relying on this route. Do not change broad tailnet ACLs or DNS policy just to make the test work; keep any policy change narrow to the intended device and revert it afterward.

## Known limitations

Quick Tunnels are for development/testing and have no uptime guarantee. The URL is temporary and changes on restart. This is a test access route, not a permanent hosting design. Cloudflare documents a 200 in-flight-request limit per Quick Tunnel and no Server-Sent Events support; the current static PWA test does not require SSE.

