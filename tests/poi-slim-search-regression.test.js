const assert = require("node:assert/strict");
const path = require("node:path");
const appDir = path.resolve(process.argv[2]);
global.window = global;
require(path.join(appDir, "js/osm-graph.js"));

const searchTagKeys = [
  "alt_name", "brand", "official_name", "short_name", "old_name",
  "name:ja", "name:ja-Hira", "name:ja_kana", "operator",
  "addr:province", "addr:state", "addr:city", "addr:suburb",
  "addr:quarter", "addr:district", "addr:place", "addr:street",
  "addr:housenumber", "postcode", "addr:postcode"
];

const legacy = [
  { id: "station-1", lon: 140.1, lat: 35.6, name: "千葉駅", category: "railway",
    tags: { name: "千葉駅", "name:ja-Hira": "ちばえき", brand: "JR", "addr:city": "千葉市", "addr:postcode": "260-0026", source: "survey" } },
  { id: "mall-1", lon: 140.0, lat: 35.6, name: "幕張メッセ", category: "tourism",
    tags: { name: "幕張メッセ", alt_name: "Makuhari Messe", operator: "運営", tourism: "attraction" } },
  { id: "ramen-1", lon: 140.0, lat: 35.5, name: "らーめん店", category: "amenity",
    tags: { name: "らーめん店", brand: "麺屋", amenity: "restaurant" } },
  { id: "postal-1", lon: 140.0, lat: 35.5, name: "住所", category: "place",
    tags: { name: "住所", "addr:postcode": "260-0026", "addr:city": "千葉市" } },
  ...searchTagKeys.map((key, index) => ({
    id: "field-" + index,
    lon: 140.0 + index / 10000,
    lat: 35.5,
    name: "fixture-" + index,
    category: "fixture",
    tags: { [key]: "検索語" + String(index).padStart(2, "0") }
  }))
];

const keep = new Set(searchTagKeys);
const slim = legacy.map(({ tags, ...record }) => ({
  ...record,
  ...Object.fromEntries(Object.entries(tags).filter(([key]) => keep.has(key)))
}));

const queries = [
  "千葉駅", "幕張メッセ", "らーめん", "260-0026",
  ...searchTagKeys.map((_, index) => "検索語" + String(index).padStart(2, "0"))
];
for (const query of queries) {
  const before = NaviOSMGraph.searchName(legacy, query, 12).map(x => x.id);
  const after = NaviOSMGraph.searchName(slim, query, 12).map(x => x.id);
  assert.deepEqual(after, before, query + " result mismatch");
}
assert.equal(slim.length, legacy.length);
assert.ok(slim.every(record => !Object.hasOwn(record, "tags")), "no slim POI should retain the full tags map");
console.log("PASS: search result IDs are identical for four Japanese baseline queries and all 20 promoted OSM search fields");
