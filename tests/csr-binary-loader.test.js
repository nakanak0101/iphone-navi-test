const assert = require("node:assert/strict");
const CSR = require("../experiments/csr-graph.js");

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

console.log("PASS: NAVICSR1 header/section validation, dense-index routing, turn restrictions, Float32 speed and corruption checks");
