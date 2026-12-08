const assert = require("node:assert/strict");
const { gzipSync } = require("node:zlib");
const CSR = require("../js/csr-runtime.js");

const sections = [
  new Int32Array([1390000000, 1390010000, 1390020000]),
  new Int32Array([350000000, 350000000, 350000000]),
  new Uint32Array([0, 1, 4, 4]),
  new Uint32Array([1, 0, 2, 2]),
  new Float32Array([1, 1, 1, 2]),
  new Float32Array([40, 40, 30, 48.2802]),
  new Uint16Array([0, 2, 1, 4]),
  new Uint32Array([1, 1, 2, 3]),
  new Uint32Array([1]),
  new Uint32Array([0, 1]),
  new Uint32Array([1]),
  new Uint32Array([2]),
  new Uint8Array([0]),
  new Uint8Array([0])
];

function makeBinary() {
  const headerBytes = 296;
  const descriptors = [];
  let offset = headerBytes;
  for (const data of sections) {
    offset = (offset + 7) & ~7;
    descriptors.push({ offset, byteLength: data.byteLength });
    offset += data.byteLength;
  }
  const out = Buffer.alloc(offset);
  out.write("NAVICSR1", 0, "ascii");
  out.writeUInt16LE(1, 8);
  out.writeUInt16LE(0, 10);
  out.writeUInt32LE(headerBytes, 12);
  out.writeUInt32LE(0, 16);
  out.writeUInt32LE(3, 20);
  out.writeUInt32LE(4, 24);
  out.writeUInt32LE(1, 28);
  out.writeUInt32LE(1, 32);
  out.writeUInt32LE(4, 36);
  out.writeUInt32LE(14, 40);
  out.writeBigUInt64LE(BigInt(out.byteLength), 44);
  out.writeUInt32LE(10000000, 52);
  out.writeUInt32LE(1, 56);
  out.writeUInt32LE(1, 60);
  out.writeUInt32LE(0, 64);
  for (let i = 0; i < descriptors.length; i++) {
    out.writeBigUInt64LE(BigInt(descriptors[i].offset), 68 + i * 16);
    out.writeBigUInt64LE(BigInt(descriptors[i].byteLength), 76 + i * 16);
    Buffer.from(new Uint8Array(sections[i].buffer, sections[i].byteOffset, sections[i].byteLength))
      .copy(out, descriptors[i].offset);
  }
  return { buffer: out, descriptors };
}

function makeExtendedBinary() {
  const names = Buffer.from("fixture roadresidentialyesno", "utf8");
  const extendedSections = [
    ...sections,
    new BigUint64Array([0n, 10n, 20n, 30n]),
    new Uint32Array([0, 1, 1, 1]),
    new Uint32Array([0, 2, 2, 2]),
    new Uint32Array([0, 3, 4, 4]),
    new Uint32Array([0, 4, 4, 3]),
    new Int16Array([0, 0, 0, 0]),
    new Uint8Array([0, 0, 1, 0]),
    new Uint8Array([0, 0, 0, 0]),
    new Uint32Array([0, 0, 12, 23, 26, 28]),
    new Uint8Array(names),
    new Int32Array([27800]),
    new Int32Array([7000]),
    new Uint32Array([0, 4]),
    new Uint32Array([0, 1, 2, 3]),
    new Float64Array([0.9, 120])
  ];
  const headerBytes = 536;
  const descriptors = [];
  let offset = headerBytes;
  for (const data of extendedSections) {
    offset = (offset + 7) & ~7;
    descriptors.push({ offset, byteLength: data.byteLength });
    offset += data.byteLength;
  }
  const out = Buffer.alloc(offset);
  out.write("NAVICSR1", 0, "ascii");
  out.writeUInt16LE(1, 8);
  out.writeUInt16LE(1, 10);
  out.writeUInt32LE(headerBytes, 12);
  out.writeUInt32LE(0, 16);
  out.writeUInt32LE(3, 20);
  out.writeUInt32LE(4, 24);
  out.writeUInt32LE(1, 28);
  out.writeUInt32LE(1, 32);
  out.writeUInt32LE(4, 36);
  out.writeUInt32LE(29, 40);
  out.writeBigUInt64LE(BigInt(out.byteLength), 44);
  out.writeUInt32LE(10000000, 52);
  out.writeUInt32LE(1, 56);
  out.writeUInt32LE(1, 60);
  out.writeUInt32LE(0, 64);
  for (let i = 0; i < descriptors.length; i++) {
    out.writeBigUInt64LE(BigInt(descriptors[i].offset), 68 + i * 16);
    out.writeBigUInt64LE(BigInt(descriptors[i].byteLength), 76 + i * 16);
    Buffer.from(new Uint8Array(
      extendedSections[i].buffer,
      extendedSections[i].byteOffset,
      extendedSections[i].byteLength
    )).copy(out, descriptors[i].offset);
  }
  return { buffer: out, descriptors };
}

const { buffer, descriptors } = makeBinary();
const graph = CSR.loadBinary(buffer);
const summary = CSR.validateBinaryGraph(graph);
assert.equal(summary.nodeCount, 3);
assert.equal(summary.edgeCount, 4);
assert.equal(summary.wayCount, 4);
assert.equal(graph.edgeSpeedKmh.constructor, Float32Array);
assert(Math.abs(graph.edgeSpeedKmh[3] - 48.2802) < 1e-5);
assert.deepEqual(Array.from(graph.offsets), [0, 1, 4, 4]);
assert.deepEqual(Array.from(graph.edgeFlags), [0, 2, 1, 4]);

// The forbidden way-1 -> way-2 turn is avoided via parallel way-3.
const route = CSR.findPathTypedDijkstra(graph, 0, 2, "shortest");
assert(route);
assert.deepEqual(route.path, [0, 1, 2]);
assert.deepEqual(route.edgePath, [0, 3]);
assert.equal(route.km, 3);
assert.equal(CSR.findPathTypedDijkstra(graph, 2, 0, "shortest"), null);

const badMagic = Buffer.from(buffer);
badMagic[0] = 0;
assert.throws(() => CSR.loadBinary(badMagic), /magic/i);
const badBounds = Buffer.from(buffer);
badBounds.writeBigUInt64LE(0n, 68 + 3 * 16);
assert.throws(() => CSR.loadBinary(badBounds), /section/i);
const badTarget = Buffer.from(buffer);
badTarget.writeUInt32LE(99, descriptors[3].offset);
assert.throws(() => CSR.validateBinaryGraph(CSR.loadBinary(badTarget)), /target/i);

// Header and descriptor hardening: reject unknown header extensions, unclaimed
// trailing bytes, wrong array values and corrupt restriction ranges.
const extendedHeader = Buffer.from(buffer);
extendedHeader.writeUInt32LE(304, 12);
assert.throws(() => CSR.loadBinary(extendedHeader), /header size/i);

const unpaddedHeader = Buffer.from(buffer);
unpaddedHeader.writeUInt32LE(292, 12);
assert.throws(() => CSR.loadBinary(unpaddedHeader), /header size/i);

const trailingBytes = Buffer.concat([Buffer.from(buffer), Buffer.from([0])]);
trailingBytes.writeBigUInt64LE(BigInt(trailingBytes.byteLength), 44);
assert.throws(() => CSR.loadBinary(trailingBytes), /sections do not cover/i);

const badCoordinate = Buffer.from(buffer);
badCoordinate.writeInt32LE(2000000000, descriptors[0].offset);
assert.throws(() => CSR.loadBinary(badCoordinate), /coordinate/i);

const badRestrictionOffset = Buffer.from(buffer);
badRestrictionOffset.writeUInt32LE(99, descriptors[9].offset + 4);
assert.throws(() => CSR.loadBinary(badRestrictionOffset), /restriction offsets/i);

const missingWayReference = Buffer.from(buffer);
missingWayReference.writeUInt32LE(0, descriptors[10].offset);
assert.throws(() => CSR.loadBinary(missingWayReference), /restriction row/i);

// The loader must honor a view's byteOffset and byteLength, not the backing
// ArrayBuffer's larger extent.
const padded = Buffer.concat([Buffer.from([9, 8, 7, 6]), Buffer.from(buffer), Buffer.from([5, 4])]);
const view = new Uint8Array(padded.buffer, padded.byteOffset + 4, buffer.byteLength);
const viewGraph = CSR.loadBinary(view);
assert.equal(CSR.validateBinaryGraph(viewGraph).nodeCount, 3);

// Use a separate buffer with a real one-byte prefix so the view's byteOffset
// is deliberately unaligned while its byteLength still covers exactly the CSR.
const misalignedBacking = Buffer.concat([Buffer.from([9]), Buffer.from(buffer), Buffer.from([5, 4])]);
const misalignedView = new Uint8Array(
  misalignedBacking.buffer,
  misalignedBacking.byteOffset + 1,
  buffer.byteLength
);
assert.equal(CSR.validateBinaryGraph(CSR.loadBinary(misalignedView)).edgeCount, 4);

// NAVICSR1 1.1: way metadata, shared UTF-8 strings, spatial cell CSR and
// precomputed admissible heuristic bounds are all validated without a full copy.
const extended = makeExtendedBinary();
const extendedGraph = CSR.loadBinary(extended.buffer);
const extendedSummary = CSR.validateBinaryGraph(extendedGraph);
assert.equal(extendedSummary.formatVersion, "1.1");
assert.equal(extendedSummary.uniqueStringCount, 5);
assert.equal(extendedSummary.spatialCellCount, 1);
assert.equal(extendedSummary.spatialEdgeReferenceCount, 4);
assert.deepEqual(CSR.getWayMetadata(extendedGraph, 1), {
  osmWayId: "10", name: "fixture road", highway: "residential",
  bridge: "yes", tunnel: "no", layer: 0, toll: false, oneway: false
});
assert.deepEqual(Array.from(CSR.getSpatialEdges(extendedGraph, 27800, 7000)), [0, 1, 2, 3]);
assert.equal(CSR.findSpatialCell(extendedGraph, 27800, 7000), 0);
assert.equal(CSR.getSpatialEdges(extendedGraph, 1, 1).length, 0);
assert.equal(extendedGraph.lonE7.buffer, extended.buffer.buffer,
  "aligned ArrayBuffer inputs must be loaded as views without a second full-size copy");

const badWayString = Buffer.from(extended.buffer);
const wayNameDescriptor = extended.descriptors[15];
badWayString.writeUInt32LE(999, wayNameDescriptor.offset + 4);
assert.throws(() => CSR.loadBinary(badWayString), /way metadata index/i);


const schema3 = {
  schemaVersion: 3, nodes: { n1: { lon: 139, lat: 35 } },
  edges: [], turnRestrictions: []
};
const jsonText = JSON.stringify(schema3);
assert.equal(CSR.detectPayloadFormat(Buffer.from(jsonText)), "json");
assert.equal(CSR.detectPayloadFormat(gzipSync(Buffer.from(jsonText))), "gzip-json");
assert.equal(CSR.detectPayloadFormat(Buffer.from("NAVICSR1")), "navicsr1");
assert.equal(CSR.detectPayloadFormat(Buffer.from("not-a-graph")), "unknown");
(async () => {
  const loadedJson = await CSR.loadBlobPayload(new Blob([jsonText], { type: "application/json" }));
  assert.equal(loadedJson.format, "json-v3");
  assert.equal(loadedJson.payload.schemaVersion, 3);
  const loadedGzipJson = await CSR.loadBlobPayload(new Blob([gzipSync(Buffer.from(jsonText))], {
    type: "application/gzip"
  }));
  assert.equal(loadedGzipJson.format, "json-v3-gzip");
  assert.equal(loadedGzipJson.payload.schemaVersion, 3);
  await assert.rejects(
    CSR.loadBlobPayload(new Blob(["{\"schemaVersion\":2,\"nodes\":{},\"edges\":[]}"])),
    /schemaVersion 3/
  );
  await assert.rejects(CSR.loadBlobPayload(new Blob(["not a graph"])), /magic/);
  console.log("PASS: NAVICSR1 v1.0/v1.1 and gzip/JSON payload discrimination");
})().catch(error => { console.error(error); process.exitCode = 1; });

console.log("PASS: NAVICSR1 1.0 backward compatibility and 1.1 way metadata, spatial index, heuristic bounds, zero-copy and corruption checks");
