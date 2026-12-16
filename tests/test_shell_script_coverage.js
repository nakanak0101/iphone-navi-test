"use strict";
const fs = require("node:fs");
const assert = require("node:assert/strict");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node test_shell_script_coverage.js <app-dir>");
const html = fs.readFileSync(appDir + "/index.html", "utf8");
const sw = fs.readFileSync(appDir + "/sw.js", "utf8");
const readList = name => {
  const begin = "const " + name + " = [";
  const start = sw.indexOf(begin);
  if (start < 0) throw new Error("Service Worker " + name + " array not found");
  const close = sw.indexOf("];", start + begin.length);
  if (close < 0) throw new Error("Service Worker " + name + " array is unterminated");
  return [...sw.slice(start + begin.length, close).matchAll(/["']([^"']+)["']/g)].map(m => m[1]);
};
const shell = readList("SHELL");
const required = readList("REQUIRED_RUNTIME");
const cached = new Set([...shell, ...required]);
const scripts = [...html.matchAll(/<script\\\\b[^>]*\\\\bsrc\\\\s*=\\\\s*["']([^"']+)["'][^>]*>/gi)]
  .map(m => m[1].replace(/\\\\?.*$/, ""));
const missing = scripts.filter(src => !cached.has(src) && !cached.has("./" + src.replace(/^\\\\.\\\\//, "")));
assert.equal(missing.length, 0, "HTML scripts missing from SHELL/REQUIRED_RUNTIME: " + missing.join(", "));
assert(scripts.includes("js/stage-diagnostics.js"), "index.html must load stage-diagnostics.js");
assert(cached.has("./js/stage-diagnostics.js"), "stage-diagnostics.js must be pre-cached");
console.log(JSON.stringify({pass:true,scriptCount:scripts.length,shellScriptCount:scripts.filter(s=>cached.has(s)||cached.has("./"+s)).length,cacheName:(sw.match(/const CACHE = "([^"]+)"/)||[])[1]},null,2));
