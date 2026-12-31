// Correctness test for prototypes/v3-stream-converter.js. Run: node tests/v3-stream-converter.test.js [path/to/v3-stream-converter.js]
// The converter must work in a browser: it is executed here in a vm context WITHOUT Buffer/require.
const fs = require("fs"), vm = require("vm"), path = require("path");
const file = process.argv[2] || path.join(__dirname, "..", "prototypes", "v3-stream-converter.js");
const ctx = { TextDecoder, Uint8Array, Float64Array, Int32Array, Uint32Array, Float32Array, Int8Array, Uint16Array, Map, Math, Number, JSON, Error, String, Array, Object, parseInt };
ctx.globalThis = ctx; vm.createContext(ctx); vm.runInContext(fs.readFileSync(file, "utf8"), ctx);
const { createV3StreamConverter } = ctx.NaviV3Stream;
const enc = new TextEncoder(); let failures = 0; const check = (ok, msg) => { if (!ok) failures++; console.log((ok ? "PASS " : "FAIL ") + msg); };
const NAMES = ["", "平和通り", 'Main "Street"', "back\\slash", "comma,road", "brace}road{", "bracket]road[", "大通り\u00e9", "名前,with}tricky]chars"];
function makeData(nodeN, edgeN, seed = 7) {
  let x = seed; const rnd = n => (x = (x * 1103515245 + 12345) & 0x7fffffff) % n;
  const nodes = []; const used = new Set();
  while (nodes.length < nodeN) { const id = 1000000000 + rnd(900000000) * 7 + nodes.length * 13; if (used.has(id)) continue; used.add(id); nodes.push({ id, lon: 139 + rnd(1000000) / 1e6, lat: 35 + rnd(1000000) / 1e6 }); }
  nodes.sort(() => rnd(3) - 1);                                  // deliberately not ascending
  const edges = [];
  for (let i = 0; i < edgeN; i++) edges.push({ from: String(nodes[rnd(nodeN)].id), to: String(nodes[rnd(nodeN)].id), km: rnd(100000) / 1000 + 0.001, speed: [20, 30, 40.0, 60, 80][rnd(5)],
    highway: ["residential", "primary", "motorway", "service"][rnd(4)], name: NAMES[rnd(NAMES.length)], way_id: String(100 + rnd(30)), oneway: rnd(2) === 0, bridge: ["no", "yes", "viaduct"][rnd(3)],
    tunnel: ["no", "yes"][rnd(2)], layer: String(rnd(3)), toll: rnd(5) === 0 });
  return { nodes, edges };
}
function serialize({ nodes, edges }, asciiEscape) {
  const n = nodes.map(o => \`"\${o.id}":{"lon":\${o.lon},"lat":\${o.lat}}\`).join(",");
  const e = edges.map(o => JSON.stringify(o)).join(",");
  let t = \`{"schemaVersion":3,"region":"t","nodes":{\${n}},"edges":[\${e}],"turnRestrictions":[{"viaNode":"\${nodes[0].id}","restriction":"no_left_turn"}],"metadata":{"nodes":\${nodes.length},"note":"} ] tricky"}}\`;
  if (asciiEscape) t = t.replace(/[\\u0080-\\uffff]/g, c => "\\\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  return enc.encode(t);
}
function expected(d) {
  const idx = new Map(d.nodes.map((o, i) => [String(o.id), i])), N = d.nodes.length, start = new Uint32Array(N + 1);
  for (const e of d.edges) start[idx.get(e.from) + 1]++; for (let i = 0; i < N; i++) start[i + 1] += start[i];
  const pos = start.slice(0, N), to = new Uint32Array(d.edges.length), km = new Float32Array(d.edges.length), flags = new Uint8Array(d.edges.length);
  for (const e of d.edges) { const j = pos[idx.get(e.from)]++; to[j] = idx.get(e.to); km[j] = e.km; flags[j] = (e.toll ? 1 : 0) | (e.bridge !== "no" ? 2 : 0) | (e.tunnel !== "no" ? 4 : 0); }
  return { start, to, km, flags };
}
function run(bytes, chunkSize, batch) {
  const c = createV3StreamConverter({ nodeBatch: batch, edgeBatch: batch });
  for (let i = 0; i < bytes.length; i += chunkSize) c.push(bytes.subarray(i, Math.min(bytes.length, i + chunkSize)));
  return c.finish();
}
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const data = makeData(300, 1500), exp = expected(data);
for (const ascii of [false, true]) for (const [chunk, batch] of [[1 << 20, 50000], [1, 1], [3, 2], [17, 5], [1000, 7], [4096, 97]]) {
  const bytes = serialize(data, ascii), r = run(bytes, chunk, batch);
  const lonOk = data.nodes.every((o, i) => Math.abs(r.lon[i] - Math.round(o.lon * 1e7)) <= 1) && data.nodes.every((o, i) => r.nodeIds[i] === o.id);
  const ok = r.nodeCount === 300 && r.edgeCount === 1500 && lonOk && same(r.edgeStart, exp.start) && same(r.edgeTo, exp.to) && same(r.km, exp.km) && same(r.flags, exp.flags)
    && r.turnRestrictions.length === 1 && r.metadata.nodes === 300 && r.metadata.note === "} ] tricky";
  check(ok, \`chunk=\${chunk} batch=\${batch} \${ascii ? "\\\\uXXXX-escaped" : "raw UTF-8"}: nodes, CSR, km, flags, metadata identical\`);
}
{ const bytes = serialize(data, false), r = run(bytes, 5000, 50), names = new Set(r.names);
  check(NAMES.filter(Boolean).every(n => names.has(n)), "names with quotes, backslashes, commas and brackets survive the batch cuts");
  const byName = r.name.every((ni, j) => ni >= 0 && ni < r.names.length); check(byName, "every edge name index is valid"); }
{ const bytes = serialize(data, false); let threw = false; try { run(bytes.subarray(0, bytes.length - 40), 4096, 50); } catch (e) { threw = /truncated/.test(e.message); } check(threw, "truncated stream is rejected"); }
{ const bytes = serialize(data, false); const t = new TextDecoder().decode(bytes).replace('"nodes":{"', '"nodes":{ "'); let threw = false; try { run(enc.encode(t), 4096, 50); } catch (e) { threw = /unsupported nodes layout/.test(e.message); } check(threw, "unexpected nodes layout (extra whitespace) fails closed"); }
{ const t = new TextDecoder().decode(serialize(data, false)); const e0 = t.indexOf('"edges"'), n0 = t.indexOf('"nodes"'), tail = t.indexOf(',"turnRestrictions"');
  const swapped = '{"schemaVersion":3,' + t.slice(e0, tail) + "," + t.slice(n0, e0 - 1) + t.slice(tail); let threw = false; try { run(enc.encode(swapped), 4096, 50); } catch (e) { threw = /unknown node/.test(e.message); } check(threw, "edges before nodes fails closed"); }
{ const progress = []; const c = createV3StreamConverter({ progressBytes: 2000, onProgress: p => progress.push(p.expandedBytes) }); const bytes = serialize(data, false);
  for (let i = 0; i < bytes.length; i += 500) c.push(bytes.subarray(i, i + 500)); c.finish(); check(progress.length >= 3 && progress.every((v, i) => i === 0 || v > progress[i - 1]), "progress callback fires with increasing byte counts"); }
console.log(failures ? "\nFAILED: " + failures : "\nALL PASS"); process.exit(failures ? 1 : 0);