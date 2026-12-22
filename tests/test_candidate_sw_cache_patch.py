#!/usr/bin/env python3
import importlib.util
from pathlib import Path

MODULE = Path(__file__).parents[1] / "tools" / "apply_candidate_sw_cache_patch.py"
spec = importlib.util.spec_from_file_location("candidate_sw_cache_patch", MODULE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

source = '''
const CACHE = "iphone-navi-shell-v164-offline";
self.addEventListener("install", event => event.waitUntil(self.skipWaiting()));
self.addEventListener("activate", event => event.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(key => key.startsWith("iphone-navi-shell-v16") && key !== CACHE)
    .map(key => caches.delete(key)));
  await self.clients.claim();
})()));
'''
once = module.patch_source(source)
assert 'const CACHE = "iphone-navi-shell-v165-offline";' in once
assert module.patch_source(once) == once
assert 'iphone-navi-shell-v164-offline' not in once

for bad in ('', source.replace('self.clients.claim()', '/* missing claim */')):
    try:
        module.patch_source(bad)
    except ValueError:
        pass
    else:
        raise AssertionError("patcher must fail closed on unknown or incomplete service worker source")

print("PASS: cache v164->v165 patch, idempotency, old-cache deletion contract and fail-closed behavior")
