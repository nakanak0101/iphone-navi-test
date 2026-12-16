"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const swPath = process.argv[2];
if (!swPath) throw new Error("Usage: node test_stage_diagnostics_package_policy.js <sw.js>");
const source = fs.readFileSync(swPath, "utf8");

function check(label, fn) {
  try {
    fn();
    console.log("PASS: " + label);
  } catch (error) {
    console.error("FAIL: " + label + " — " + error.message);
    process.exitCode = 1;
  }
}

check("Service Worker syntax", () => { new vm.Script(source, { filename: swPath }); });

const cacheMatch = source.match(/const CACHE\s*=\s*["']([^"']+)["']/);
check("cache namespace bumped to v164", () => {
  assert(cacheMatch);
  assert.equal(cacheMatch[1], "iphone-navi-shell-v164-offline");
});

const shellMatch = source.match(/const SHELL\s*=\s*\[([\s\S]*?)\];/);
check("SHELL array is present", () => assert(shellMatch));
const shellEntries = shellMatch
  ? [...shellMatch[1].matchAll(/["']([^"']+)["']/g)].map(match => match[1])
  : [];
check("stage-diagnostics.js is in SHELL", () => {
  assert(shellEntries.includes("./js/stage-diagnostics.js"));
});

check("regional data remains network-only", () => {
  assert(source.includes('url.pathname.includes("/data/regions/")'));
  assert(source.includes("if (isNetworkOnlyDataRequest(req))"));
  assert(source.includes('fetch(req, { cache: "no-store" })'));
});

if (process.exitCode) process.exit(process.exitCode);
console.log(JSON.stringify({
  pass: true,
  cacheName: cacheMatch?.[1] || null,
  shellEntries: shellEntries.length,
  stageDiagnosticsCached: shellEntries.includes("./js/stage-diagnostics.js")
}, null, 2));
