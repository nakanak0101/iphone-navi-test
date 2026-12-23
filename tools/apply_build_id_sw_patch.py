#!/usr/bin/env python3
"""Patch Run #169 app-shell SW to isolate cache keys and expose build identity."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

OLD_CACHE = 'const CACHE = "iphone-navi-shell-v164-offline";'
NEW_CACHE = 'const BUILD_ID = "__BUILD_ID__";\nconst CACHE = "iphone-navi-shell-" + (BUILD_ID === "__BUILD_ID__" ? "dev" : BUILD_ID);'
OLD_SHELL = 'const SHELL = [\n  "./js/stage-diagnostics.js",'
NEW_SHELL = 'const SHELL = [\n  "./js/build-id.js",\n  "./js/stage-diagnostics.js",'
OLD_ACTIVATE = """self.addEventListener("activate", event => event.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(key => key.startsWith("iphone-navi-shell-v16") && key !== CACHE)
    .map(key => caches.delete(key)));
  const currentCache = await caches.open(CACHE);
  const currentRequests = await currentCache.keys();
  await Promise.all(currentRequests.filter(isNetworkOnlyDataRequest)
    .map(request => currentCache.delete(request)));
  await self.clients.claim();
})()));"""
NEW_ACTIVATE = """self.addEventListener("activate", event => event.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(key => key.startsWith("iphone-navi-shell-") && key !== CACHE)
    .map(key => caches.delete(key)));
  const currentCache = await caches.open(CACHE);
  const currentRequests = await currentCache.keys();
  await Promise.all(currentRequests.filter(isNetworkOnlyDataRequest)
    .map(request => currentCache.delete(request)));
  await self.clients.claim();
})()));"""
OLD_NETWORK_ONLY = """function isNetworkOnlyDataRequest(request) {
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return false;
  return url.pathname.includes("/data/regions/") ||
    url.pathname.endsWith("/data/catalog.json");
}"""
NEW_NETWORK_ONLY = """function isNetworkOnlyDataRequest(request) {
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return false;
  return url.pathname.includes("/data/regions/") ||
    url.pathname.endsWith("/data/catalog.json") ||
    url.pathname.endsWith("/data/build-info.json");
}"""
OLD_FETCH = """self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;
  if (isNetworkOnlyDataRequest(req)) {
    event.respondWith(fetch(req, { cache: "no-store" }));
    return;
  }
  event.respondWith((async () => {
    const cached = await caches.match(req);
    if (cached) return cached;
    try {
      const response = await fetch(req);
      if (response.ok || response.type === "opaque") {
        const copy = response.clone();
        event.waitUntil(caches.open(CACHE).then(cache => cache.put(req, copy)));
      }
      return response;
    } catch (_) {
      if (req.mode === "navigate") return (await caches.match("./index.html")) || Response.error();
      return Response.error();
    }
  })());
});"""
NEW_FETCH = """self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;
  if (isNetworkOnlyDataRequest(req)) {
    event.respondWith(fetch(req, { cache: "no-store" }));
    return;
  }
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(req);
    if (cached) return cached;
    try {
      const response = await fetch(req);
      if (response.ok || response.type === "opaque") {
        const copy = response.clone();
        event.waitUntil(cache.put(req, copy));
      }
      return response;
    } catch (_) {
      if (req.mode === "navigate") return (await cache.match("./index.html")) || Response.error();
      return Response.error();
    }
  })());
});"""
MESSAGE_HANDLER = """
self.addEventListener("message", event => {
  if (!event.data || event.data.type !== "get-build") return;
  const reply = { type: "build-info", buildId: BUILD_ID === "__BUILD_ID__" ? "dev" : BUILD_ID, cache: CACHE };
  if (event.ports && event.ports[0]) event.ports[0].postMessage(reply);
  else if (event.source && typeof event.source.postMessage === "function") event.source.postMessage(reply);
});
"""
OLD_REGISTER = """  if("serviceWorker" in navigator && location.protocol!=="file:"){
    navigator.serviceWorker.register("./sw.js").then(()=>$("systemStatus").textContent="オフラインキャッシュ対応")
      .catch(()=>$("systemStatus").textContent="キャッシュ登録失敗");
  } else $("systemStatus").textContent="HTTPS環境で利用してください";"""
NEW_REGISTER = """  if("serviceWorker" in navigator && location.protocol!=="file:"){
    const hadServiceWorkerController=!!navigator.serviceWorker.controller;
    let naviSwRegistration=null, naviSwLastUpdateCheck=0;
    const naviSwUpdateInterval=10*60*1000;
    const naviSwUpdateBanner=$("swUpdateBanner");
    const naviSwUpdateMessage=$("swUpdateMessage");
    function showNaviSwUpdate(message){
      naviSwUpdateMessage.textContent=message;
      naviSwUpdateBanner.hidden=false;
    }
    function naviSwReloadIsSafe(){
      let bootProtected=true;
      try{bootProtected=localStorage.getItem("iphone-navi:graph-boot:v1")!==null;}catch(_){bootProtected=true;}
      return !activeRoute&&!watching&&!bootProtected;
    }
    $("swReloadBtn").addEventListener("click",()=>{
      if(!naviSwReloadIsSafe()){status("案内・道路データ読み込みの終了後に更新してください");return;}
      location.reload();
    });
    async function checkNaviServiceWorkerUpdate(force){
      if(!naviSwRegistration||document.visibilityState==="hidden")return;
      const now=Date.now();
      if(!force&&now-naviSwLastUpdateCheck<naviSwUpdateInterval)return;
      naviSwLastUpdateCheck=now;
      try{await naviSwRegistration.update();}catch(_){/* Retry on the next visible check. */}
    }
    navigator.serviceWorker.addEventListener("controllerchange",()=>{
      if(hadServiceWorkerController)showNaviSwUpdate("新しい版があります。案内・読み込み終了後に再読み込みしてください。");
    });
    document.addEventListener("visibilitychange",()=>{
      if(document.visibilityState==="visible")checkNaviServiceWorkerUpdate(false);
    });
    navigator.serviceWorker.register("./sw.js",{updateViaCache:"none"}).then(registration=>{
      naviSwRegistration=registration;
      $("systemStatus").textContent="オフラインキャッシュ対応";
      registration.addEventListener("updatefound",()=>{
        const worker=registration.installing;
        if(!worker)return;
        worker.addEventListener("statechange",()=>{
          if(worker.state==="installed"&&navigator.serviceWorker.controller)
            showNaviSwUpdate("新しい版があります。案内・読み込み終了後に再読み込みしてください。");
          else if(worker.state==="redundant")
            showNaviSwUpdate("更新に失敗しました（次回起動時に再試行します）。");
        });
      });
      checkNaviServiceWorkerUpdate(true);
    }).catch(()=>$("systemStatus").textContent="キャッシュ登録失敗");
  } else $("systemStatus").textContent="HTTPS環境で利用してください";"""

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 0 and new in source:
        return source
    if count != 1:
        raise ValueError(f"{label}: expected one source anchor, found {count}")
    return source.replace(old, new, 1)

def patch_sw(source: str) -> str:
    source = replace_once(source, OLD_CACHE, NEW_CACHE, "build identity")
    source = replace_once(source, OLD_SHELL, NEW_SHELL, "build-id shell entry")
    source = replace_once(source, OLD_ACTIVATE, NEW_ACTIVATE, "activate cache cleanup")
    source = replace_once(source, OLD_NETWORK_ONLY, NEW_NETWORK_ONLY, "network-only data routes")
    source = replace_once(source, OLD_FETCH, NEW_FETCH, "current-cache-only fetch")
    if 'self.addEventListener("message"' not in source:
        source = source.rstrip() + "\n" + MESSAGE_HANDLER
    elif 'event.data.type !== "get-build"' not in source:
        raise ValueError("Unexpected message handler already exists")
    required = [
        "caches.open(CACHE)", "cache.match(req)",
        'key.startsWith("iphone-navi-shell-") && key !== CACHE',
        "/data/build-info.json",
        "self.clients.claim()", 'event.data.type !== "get-build"'
    ]
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError("Service Worker patch incomplete: " + ", ".join(missing))
    if "caches.match(req)" in source or 'caches.match("./index.html")' in source:
        raise ValueError("Global CacheStorage.match remains; refusing to write")
    return source

def patch_index(source: str) -> str:
    old_script = '<script src="js/graph.js"></script>'
    new_script = '<script src="js/build-id.js"></script>\n<script src="js/graph.js"></script>'
    if new_script not in source:
        source = replace_once(source, old_script, new_script, "build-id script tag")
    banner = """  <div id="swUpdateBanner" class="sw-update-banner" role="status" hidden>
    <span id="swUpdateMessage">新しい版があります。</span>
    <button id="swReloadBtn" type="button">再読み込み</button>
  </div>"""
    new_fragment = "</dialog>\n" + banner + "\n</div>"
    if new_fragment not in source:
        source = replace_once(source, "</dialog>\n</div>", new_fragment, "update banner markup")
    return source

def patch_app(source: str) -> str:
    return replace_once(source, OLD_REGISTER, NEW_REGISTER, "Service Worker registration/update controller")

def patch_css(source: str) -> str:
    marker = ".sw-update-banner{"
    if marker in source:
        return source
    return source.rstrip() + "\n\n" + ".sw-update-banner{position:fixed;top:8px;left:8px;right:8px;z-index:20;display:flex;gap:10px;align-items:center;justify-content:space-between;padding:10px 12px;border:1px solid #6e9db8;border-radius:10px;background:#102a3a;color:#fff;box-shadow:0 3px 14px #0007;font-size:12px}.sw-update-banner[hidden]{display:none}.sw-update-banner button{flex:0 0 auto;padding:8px 12px;font-size:12px}"

def write_atomic(path: Path, data: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.app_dir
    targets = {
        "sw.js": (patch_sw, root / "sw.js"),
        "index.html": (patch_index, root / "index.html"),
        "js/app.js": (patch_app, root / "js/app.js"),
        "css/navi.css": (patch_css, root / "css/navi.css"),
    }
    for label, (fn, path) in targets.items():
        if not path.is_file():
            raise SystemExit(f"Missing {label}")
        original = path.read_text(encoding="utf-8")
        try:
            updated = fn(original)
        except ValueError as error:
            raise SystemExit(f"{label}: {error}") from error
        if updated != original:
            write_atomic(path, updated)
    build_id_js = root / "js/build-id.js"
    if not build_id_js.exists():
        write_atomic(build_id_js, 'window.NAVI_BUILD_ID = "dev";\n')
    print("Applied BUILD_ID Service Worker/cache/update candidate overlay")

if __name__ == "__main__":
    main()
