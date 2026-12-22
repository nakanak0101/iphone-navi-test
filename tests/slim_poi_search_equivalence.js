// Usage: node slim_poi_search_equivalence.js <osm-graph.js> <poi-before.json.gz> <poi-after.json.gz> [addresses.json.gz] [random-samples]
// Compares exact ordered result IDs for the production searchName() function.
"use strict";
const fs = require("node:fs"), vm = require("node:vm"), zlib = require("node:zlib");
const [,, jsPath, beforePath, afterPath, addrPath, sampleArg] = process.argv;
if (!jsPath || !beforePath || !afterPath) throw new Error("Missing required paths");
const randomSamples = sampleArg == null ? 30 : Number(sampleArg);
if (!Number.isSafeInteger(randomSamples) || randomSamples < 0 || randomSamples > 1000) {
  throw new RangeError("random-samples must be an integer from 0 to 1000");
}
const read = path => JSON.parse(zlib.gunzipSync(fs.readFileSync(path)).toString("utf8"));
const context = { window: {}, Math, Number, Object, Array, String, Set, WeakMap };
vm.createContext(context);
vm.runInContext(fs.readFileSync(jsPath, "utf8"), context, { filename: jsPath });
const search = context.window.NaviOSMGraph.searchName;
if (typeof search !== "function") throw new Error("Production searchName() is not exported");
const before = read(beforePath), after = read(afterPath), addresses = addrPath ? read(addrPath) : [];
if (before.length !== after.length) throw new Error("POI record counts differ");
const queries = ["千葉駅", "幕張メッセ", "ディズニー", "成田空港", "市役所", "らーめん", "ラーメン",
  "セブン", "ローソン", "ファミリーマート", "コンビニ", "病院", "公園", "郵便局", "駅",
  "千葉市中央区", "260-0026", "2600026", "千葉県", "jr千葉", "イオン", "ガスト",
  "スターバックス", "マクドナルド"];
let seed = 12345;
const random = n => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) % n;
for (let i = 0; i < randomSamples; i++) {
  const record = before[random(before.length)];
  if (record && typeof record.name === "string" && record.name.length) {
    const parts = Array.from(record.name);
    queries.push(parts.slice(0, 2 + random(Math.max(1, parts.length - 1))).join(""));
    queries.push(record.name);
  }
}
const combinedBefore = before.concat(addresses), combinedAfter = after.concat(addresses);
const ids = (rows, query, limit) => search(rows, query, limit).map(row => row.id).join(",");
let checked = 0;
for (const query of queries) for (const limit of [1, 12]) {
  const oldIds = ids(combinedBefore, query, limit);
  const newIds = ids(combinedAfter, query, limit);
  if (oldIds !== newIds) {
    console.error("FAIL: search results differ", { query, limit, before: oldIds, after: newIds });
    process.exit(1);
  }
  checked++;
}
console.log("PASS: " + checked + " search comparisons identical (" + queries.length +
  " queries x 2 limits, " + before.length + " POI + " + addresses.length + " addresses)");
