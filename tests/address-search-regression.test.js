const fs = require("fs");
const vm = require("vm");
const context = { window: {}, Math, Number, Object, Array, String, Set };
vm.createContext(context);
vm.runInContext(fs.readFileSync("js/osm-graph.js", "utf8"), context, { filename: "js/osm-graph.js" });
const search = context.window.NaviOSMGraph.searchName;
function assert(value, message) { if (!value) throw new Error("FAIL: " + message); }
const records = [
  { id: "partial", name: "千葉中央公園", category: "park" },
  { id: "address", name: "", province: "千葉県", city: "千葉市", district: "中央区", street: "千葉港", house_number: "1-1", postcode: "260-0026" },
  { id: "station", name: "千葉駅", category: "station" },
  { id: "brand", name: "別名施設", alt_name: "そごう千葉", brand: "SOGO" }
];
assert(search(records, "千葉駅", 1)[0]?.id === "station", "exact place name outranks substring matches");
assert(search(records, "千葉市中央区千葉港1丁目1番地", 1)[0]?.id === "address", "combined Japanese address is searchable");
assert(search(records, "千葉市 中央区 千葉港 １－１", 1)[0]?.id === "address", "full-width digits, dashes and spaces normalize");
assert(search(records, "そごう千葉", 1)[0]?.id === "brand", "alternate names are searchable");
assert(search(records, "   ", 12).length === 0, "empty query returns no results");
assert(search([null, {}, { name: 123 }, { name: "千葉駅" }], "千葉駅", 12).length === 1, "malformed rows are ignored");
assert(search(records, "千葉", 500).length <= 100, "result count is bounded");
console.log("PASS: ranked Japanese address and POI search");
