/* Experimental NAVICSR1 encoder/decoder. Not used by the production app. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.NaviCSRBinary = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const MAGIC = "NAVICSR1";
  const MAJOR = 1;
  const MINOR = 0;
  const HEADER_SIZE = 320;
  const DESCRIPTOR_OFFSET = 64;
  const DESCRIPTOR_SIZE = 16;
  const SECTION_COUNT = 14;
  const COORDINATE_SCALE = 10000000;
  const LENGTH_UNIT_MM = 1;
  const CHECKSUM_SHA256_IN_MANIFEST = 1;

  const SECTION_NAMES = [
    "longitudeE7",
    "latitudeE7",
    "nodeEdgeOffsets",
    "edgeTarget",
    "edgeLengthMm",
    "edgeSpeedKmh",
    "edgeFlags",
    "edgeWay",
    "restrictedNodeIds",
    "restrictionOffsets",
    "restrictionFromWay",
    "restrictionToWay",
    "restrictionKind",
    "restrictionUTurn"
  ];

  const HOST_LITTLE_ENDIAN =
    new Uint8Array(new Uint32Array([0x01020304]).buffer)[0] === 0x04;

  function align8(value) {
    return Math.ceil(value / 8) * 8;
  }

  function setUint64(view, offset, value) {
    if (!Number.isSafeInteger(value) || value < 0) {
      throw new RangeError("uint64 value is outside the safe integer range");
    }
    const low = value % 0x100000000;
    const high = Math.floor(value / 0x100000000);
    view.setUint32(offset, low, true);
    view.setUint32(offset + 4, high, true);
  }

  function getUint64(view, offset) {
    const low = view.getUint32(offset, true);
    const high = view.getUint32(offset + 4, true);
    const value = high * 0x100000000 + low;
    if (!Number.isSafeInteger(value)) throw new RangeError("uint64 file length is not exactly representable");
    return value;
  }

  function assertUint32(value, name) {
    if (!Number.isInteger(value) || value < 0 || value > 0xffffffff) {
      throw new RangeError(name + " must fit in uint32");
    }
  }

  function graphSections(graph) {
    if (!graph || !Number.isInteger(graph.nodeCount) || !Number.isInteger(graph.edgeCount)) {
      throw new TypeError("Invalid CSR graph object");
    }
    const n = graph.nodeCount;
    const e = graph.edgeCount;
    const restrictedNodes = graph.restrictionNodeIds?.length;
    const restrictions = graph.restrictionCount;

    if (!Number.isInteger(restrictedNodes) || !Number.isInteger(restrictions)) {
      throw new TypeError("CSR graph is missing sparse restriction indexes");
    }
    if (graph.lonE7.length !== n || graph.latE7.length !== n) throw new Error("Coordinate array length mismatch");
    if (graph.offsets.length !== n + 1) throw new Error("Node offset array length mismatch");
    const hasKmLengths = graph.edgeLengthKm && graph.edgeLengthKm.length === e;
    const hasMmLengths = graph.edgeLengthMm && graph.edgeLengthMm.length === e;
    if (graph.edgeTarget.length !== e || (!hasKmLengths && !hasMmLengths) ||
        graph.edgeSpeedKmh.length !== e || graph.edgeFlags.length !== e ||
        graph.edgeWay.length !== e) {
      throw new Error("Edge array length mismatch");
    }
    if (graph.restrictionOffsets.length !== restrictedNodes + 1 ||
        graph.restrictionFromWay.length !== restrictions ||
        graph.restrictionToWay.length !== restrictions ||
        graph.restrictionKind.length !== restrictions ||
        graph.restrictionUTurn.length !== restrictions) {
      throw new Error("Restriction array length mismatch");
    }

    let edgeLengthMm;
    if (hasMmLengths) {
      if (!(graph.edgeLengthMm instanceof Uint32Array)) {
        throw new TypeError("Binary-backed edgeLengthMm must be a Uint32Array");
      }
      edgeLengthMm = graph.edgeLengthMm;
      for (let i = 0; i < e; i++) {
        if (edgeLengthMm[i] === 0) throw new Error("Edge length cannot be zero at index " + i);
      }
    } else {
      edgeLengthMm = new Uint32Array(e);
      for (let i = 0; i < e; i++) {
        const mm = Math.round(Number(graph.edgeLengthKm[i]) * 1000000);
        if (!Number.isSafeInteger(mm) || mm <= 0 || mm > 0xffffffff) {
          throw new RangeError("Edge length cannot be encoded as uint32 millimetres at index " + i);
        }
        edgeLengthMm[i] = mm;
      }
    }

    const wayCount = graph.wayCount ?? graph.wayIds?.length;
    if (!Number.isInteger(wayCount) || wayCount < 1 || wayCount > 0xffffffff) {
      throw new Error("CSR graph has an invalid way ID dictionary count");
    }
    if (graph.offsets[0] !== 0 || graph.offsets[n] !== e) {
      throw new Error("CSR adjacency offsets have invalid endpoints");
    }
    for (let i = 0; i < n; i++) {
      if (graph.lonE7[i] < -1800000000 || graph.lonE7[i] > 1800000000 ||
          graph.latE7[i] < -900000000 || graph.latE7[i] > 900000000) {
        throw new Error("Node coordinate is outside the valid E7 range at index " + i);
      }
      if (graph.offsets[i] > graph.offsets[i+1] || graph.offsets[i+1] > e) {
        throw new Error("CSR adjacency offsets are invalid at node " + i);
      }
    }
    for (let i = 0; i < e; i++) {
      if (graph.edgeWay[i] >= wayCount) throw new Error("Edge way index is outside the way dictionary");
      if (graph.edgeTarget[i] >= n) throw new Error("Edge target is outside the node table");
      const speed = Number(graph.edgeSpeedKmh[i]);
      if (!Number.isFinite(speed) || speed <= 0) throw new Error("Edge speed is invalid at index " + i);
    }
    if (graph.restrictionOffsets[0] !== 0 ||
        graph.restrictionOffsets[restrictedNodes] !== restrictions) {
      throw new Error("Sparse restriction offsets have invalid endpoints");
    }
    if (restrictedNodes > restrictions) throw new Error("Restricted node count exceeds restriction row count");
    for (let i = 0; i < restrictedNodes; i++) {
      const via = graph.restrictionNodeIds[i];
      if (via >= n || (i > 0 && via <= graph.restrictionNodeIds[i-1])) {
        throw new Error("Restricted node IDs are invalid or not strictly increasing");
      }
      if (graph.restrictionOffsets[i] >= graph.restrictionOffsets[i+1] ||
          graph.restrictionOffsets[i+1] > restrictions) {
        throw new Error("Sparse restriction interval is empty or out of range");
      }
    }
    for (let i = 0; i < restrictions; i++) {
      if (graph.restrictionFromWay[i] >= wayCount || graph.restrictionToWay[i] >= wayCount) {
        throw new Error("Restriction way index is outside the way dictionary");
      }
      if (graph.restrictionKind[i] > 1 || graph.restrictionUTurn[i] > 1) {
        throw new Error("Restriction kind or U-turn flag is invalid");
      }
    }

    return {
      nodeCount: n,
      edgeCount: e,
      restrictedNodeCount: restrictedNodes,
      restrictionCount: restrictions,
      wayCount,
      sections: [
        graph.lonE7,
        graph.latE7,
        graph.offsets,
        graph.edgeTarget,
        edgeLengthMm,
        graph.edgeSpeedKmh,
        graph.edgeFlags,
        graph.edgeWay,
        graph.restrictionNodeIds,
        graph.restrictionOffsets,
        graph.restrictionFromWay,
        graph.restrictionToWay,
        graph.restrictionKind,
        graph.restrictionUTurn
      ]
    };
  }

  function copyTypedArrayLE(destination, byteOffset, array) {
    const bytes = new Uint8Array(array.buffer, array.byteOffset, array.byteLength);
    const width = array.BYTES_PER_ELEMENT;
    if (width === 1 || HOST_LITTLE_ENDIAN) {
      destination.set(bytes, byteOffset);
      return;
    }
    for (let i = 0; i < array.length; i++) {
      const sourceStart = i * width;
      const destinationStart = byteOffset + sourceStart;
      for (let b = 0; b < width; b++) {
        destination[destinationStart + b] = bytes[sourceStart + (width - b - 1)];
      }
    }
  }

  function encode(graph) {
    const layout = graphSections(graph);
    const counts = [
      layout.nodeCount, layout.edgeCount, layout.restrictedNodeCount,
      layout.restrictionCount, layout.wayCount
    ];
    for (let i = 0; i < counts.length; i++) assertUint32(counts[i], "header count " + i);

    const descriptors = [];
    let cursor = HEADER_SIZE;
    for (let i = 0; i < SECTION_COUNT; i++) {
      cursor = align8(cursor);
      const array = layout.sections[i];
      descriptors.push({ offset: cursor, byteLength: array.byteLength });
      cursor += array.byteLength;
    }
    const totalBytes = align8(cursor);
    if (!Number.isSafeInteger(totalBytes)) throw new RangeError("CSR binary is too large");

    const output = new Uint8Array(totalBytes);
    const view = new DataView(output.buffer);
    for (let i = 0; i < MAGIC.length; i++) output[i] = MAGIC.charCodeAt(i);

    view.setUint16(8, MAJOR, true);
    view.setUint16(10, MINOR, true);
    view.setUint32(12, HEADER_SIZE, true);
    view.setUint32(16, 0, true); // flags
    view.setUint32(20, layout.nodeCount, true);
    view.setUint32(24, layout.edgeCount, true);
    view.setUint32(28, layout.restrictedNodeCount, true);
    view.setUint32(32, layout.restrictionCount, true);
    view.setUint32(36, layout.wayCount, true);
    view.setUint32(40, 0, true); // road-name count (names live in a separate file)
    setUint64(view, 44, totalBytes);
    view.setUint32(52, COORDINATE_SCALE, true);
    view.setUint32(56, LENGTH_UNIT_MM, true);
    view.setUint32(60, CHECKSUM_SHA256_IN_MANIFEST, true);

    for (let i = 0; i < SECTION_COUNT; i++) {
      const descriptorAt = DESCRIPTOR_OFFSET + i * DESCRIPTOR_SIZE;
      setUint64(view, descriptorAt, descriptors[i].offset);
      setUint64(view, descriptorAt + 8, descriptors[i].byteLength);
      copyTypedArrayLE(output, descriptors[i].offset, layout.sections[i]);
    }

    return output;
  }

  function asBytes(input) {
    if (input instanceof Uint8Array) return input;
    if (input instanceof ArrayBuffer) return new Uint8Array(input);
    if (ArrayBuffer.isView(input)) {
      return new Uint8Array(input.buffer, input.byteOffset, input.byteLength);
    }
    throw new TypeError("Expected ArrayBuffer or Uint8Array");
  }

  function expectedSectionBytes(counts) {
    const n = counts.nodeCount, e = counts.edgeCount;
    const r = counts.restrictedNodeCount, t = counts.restrictionCount;
    return [
      n * 4, n * 4, (n + 1) * 4,
      e * 4, e * 4, e * 4, e * 2, e * 4,
      r * 4, (r + 1) * 4, t * 4, t * 4, t, t
    ];
  }

  function inspect(input) {
    const bytes = asBytes(input);
    if (bytes.byteLength < HEADER_SIZE) throw new Error("CSR binary is shorter than the fixed header");
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    for (let i = 0; i < MAGIC.length; i++) {
      if (view.getUint8(i) !== MAGIC.charCodeAt(i)) throw new Error("Invalid CSR magic");
    }
    const major = view.getUint16(8, true);
    const minor = view.getUint16(10, true);
    const headerSize = view.getUint32(12, true);
    if (major !== MAJOR) throw new Error("Unsupported CSR major version " + major);
    if (headerSize !== HEADER_SIZE) throw new Error("Unexpected CSR header size " + headerSize);
    const flags = view.getUint32(16, true);
    if (flags !== 0) throw new Error("Unsupported CSR header flags");

    const counts = {
      nodeCount: view.getUint32(20, true),
      edgeCount: view.getUint32(24, true),
      restrictedNodeCount: view.getUint32(28, true),
      restrictionCount: view.getUint32(32, true),
      wayCount: view.getUint32(36, true),
      roadNameCount: view.getUint32(40, true),
      totalBytes: getUint64(view, 44),
      coordinateScale: view.getUint32(52, true),
      lengthUnit: view.getUint32(56, true),
      checksumAlgorithm: view.getUint32(60, true)
    };
    if (counts.totalBytes !== bytes.byteLength) throw new Error("CSR file byte count does not match header");
    if (counts.coordinateScale !== COORDINATE_SCALE) throw new Error("Unsupported coordinate scale");
    if (counts.lengthUnit !== LENGTH_UNIT_MM) throw new Error("Unsupported edge length unit");
    if (counts.checksumAlgorithm !== CHECKSUM_SHA256_IN_MANIFEST) throw new Error("Unsupported checksum algorithm identifier");
    if (counts.restrictedNodeCount > counts.nodeCount) throw new Error("Restricted node count exceeds node count");
    if (counts.restrictionCount > 0 && counts.restrictedNodeCount === 0) throw new Error("Restriction rows exist without restricted nodes");
    if (counts.restrictedNodeCount > counts.restrictionCount) throw new Error("Restricted node count exceeds restriction row count");
    if (counts.nodeCount === 0 && counts.edgeCount !== 0) throw new Error("Edges exist without nodes");
    if (counts.wayCount === 0 && counts.edgeCount !== 0) throw new Error("Edges exist without a way dictionary");

    for (let i = 288; i < HEADER_SIZE; i++) {
      if (view.getUint8(i) !== 0) throw new Error("Reserved CSR header byte is non-zero");
    }

    const expectedBytes = expectedSectionBytes(counts);
    const descriptors = [];
    const intervals = [];
    for (let i = 0; i < SECTION_COUNT; i++) {
      const descriptorAt = DESCRIPTOR_OFFSET + i * DESCRIPTOR_SIZE;
      const offset = getUint64(view, descriptorAt);
      const byteLength = getUint64(view, descriptorAt + 8);
      if (byteLength !== expectedBytes[i]) {
        throw new Error("CSR section byte length mismatch for " + SECTION_NAMES[i]);
      }
      if (offset < HEADER_SIZE || offset % 8 !== 0) throw new Error("CSR section offset is invalid for " + SECTION_NAMES[i]);
      if (byteLength > counts.totalBytes || offset > counts.totalBytes - byteLength) {
        throw new Error("CSR section exceeds file length: " + SECTION_NAMES[i]);
      }
      descriptors.push({ name: SECTION_NAMES[i], offset, byteLength });
      intervals.push({ start: offset, end: offset + byteLength, name: SECTION_NAMES[i] });
    }

    intervals.sort((a,b)=>a.start-b.start);
    for (let i = 1; i < intervals.length; i++) {
      if (intervals[i].start < intervals[i-1].end) {
        throw new Error("CSR sections overlap: " + intervals[i-1].name + " and " + intervals[i].name);
      }
    }

    return {
      major, minor, headerSize, flags, counts, descriptors,
      bytes
    };
  }

  function readArray(view, descriptor, Type, getter, width) {
    if (descriptor.byteLength % width !== 0) {
      throw new Error("CSR section length is not a whole number of elements: " + descriptor.name);
    }
    const length = descriptor.byteLength / width;
    const absoluteOffset = view.bytes.byteOffset + descriptor.offset;
    // Real offline package reads use a full ArrayBuffer and 8-byte-aligned sections.
    // Reuse those bytes directly on little-endian devices instead of duplicating the arrays.
    if (HOST_LITTLE_ENDIAN && absoluteOffset % width === 0) {
      return new Type(view.bytes.buffer, absoluteOffset, length);
    }
    // Unaligned/subview inputs or big-endian hosts take the defensive copy path.
    const output = new Type(length);
    const dataView = new DataView(view.bytes.buffer, view.bytes.byteOffset, view.bytes.byteLength);
    for (let i = 0; i < length; i++) {
      output[i] = dataView[getter](descriptor.offset + i * width, true);
    }
    return output;
  }

  function decode(input) {
    const header = inspect(input);
    const view = header;
    const d = Object.create(null);
    for (const descriptor of view.descriptors) d[descriptor.name] = descriptor;

    const lonE7 = readArray(view, d.longitudeE7, Int32Array, "getInt32", 4);
    const latE7 = readArray(view, d.latitudeE7, Int32Array, "getInt32", 4);
    const offsets = readArray(view, d.nodeEdgeOffsets, Uint32Array, "getUint32", 4);
    const edgeTarget = readArray(view, d.edgeTarget, Uint32Array, "getUint32", 4);
    const edgeLengthMm = readArray(view, d.edgeLengthMm, Uint32Array, "getUint32", 4);
    const edgeSpeedKmh = readArray(view, d.edgeSpeedKmh, Float32Array, "getFloat32", 4);
    const edgeFlags = readArray(view, d.edgeFlags, Uint16Array, "getUint16", 2);
    const edgeWay = readArray(view, d.edgeWay, Uint32Array, "getUint32", 4);
    const restrictionNodeIds = readArray(view, d.restrictedNodeIds, Uint32Array, "getUint32", 4);
    const restrictionOffsets = readArray(view, d.restrictionOffsets, Uint32Array, "getUint32", 4);
    const restrictionFromWay = readArray(view, d.restrictionFromWay, Uint32Array, "getUint32", 4);
    const restrictionToWay = readArray(view, d.restrictionToWay, Uint32Array, "getUint32", 4);
    const restrictionKind = readArray(view, d.restrictionKind, Uint8Array, "getUint8", 1);
    const restrictionUTurn = readArray(view, d.restrictionUTurn, Uint8Array, "getUint8", 1);

    const { nodeCount, edgeCount, restrictedNodeCount, restrictionCount, wayCount } = header.counts;
    for (let i = 0; i < nodeCount; i++) {
      if (lonE7[i] < -1800000000 || lonE7[i] > 1800000000 ||
          latE7[i] < -900000000 || latE7[i] > 900000000) {
        throw new Error("Decoded node coordinate is outside valid E7 range");
      }
    }
    for (let i = 0; i < edgeCount; i++) {
      if (edgeTarget[i] >= nodeCount) throw new Error("Decoded edge target is outside node table");
      if (edgeWay[i] >= wayCount) throw new Error("Decoded edge way index is outside way table");
      if (!(edgeLengthMm[i] > 0)) throw new Error("Decoded edge length is zero");
      if (!Number.isFinite(edgeSpeedKmh[i]) || edgeSpeedKmh[i] <= 0) {
        throw new Error("Decoded edge speed is invalid");
      }
    }
    for (let i = 0; i < restrictedNodeCount; i++) {
      if (restrictionNodeIds[i] >= nodeCount ||
          (i > 0 && restrictionNodeIds[i] <= restrictionNodeIds[i-1])) {
        throw new Error("Restricted node IDs are invalid or not strictly increasing");
      }
      if (restrictionOffsets[i] >= restrictionOffsets[i+1] ||
          restrictionOffsets[i+1] > restrictionCount) {
        throw new Error("Sparse restriction interval is empty or out of range");
      }
    }
    for (let i = 0; i < restrictionCount; i++) {
      if (restrictionFromWay[i] >= wayCount || restrictionToWay[i] >= wayCount) {
        throw new Error("Restriction way index is outside way table");
      }
      if (restrictionKind[i] > 1 || restrictionUTurn[i] > 1) {
        throw new Error("Invalid restriction kind/flags");
      }
    }

    if (offsets[0] !== 0 || offsets[nodeCount] !== edgeCount) {
      throw new Error("CSR adjacency offsets have invalid endpoints");
    }
    for (let i = 1; i < offsets.length; i++) {
      if (offsets[i] < offsets[i-1] || offsets[i] > edgeCount) {
        throw new Error("CSR adjacency offsets are not monotonic");
      }
    }
    if (restrictionOffsets[0] !== 0 || restrictionOffsets[restrictedNodeCount] !== restrictionCount) {
      throw new Error("Sparse restriction offsets have invalid endpoints");
    }
    if (restrictedNodeCount > restrictionCount) {
      throw new Error("Restricted node count exceeds restriction row count");
    }

    const byteLength = [
      lonE7,latE7,offsets,edgeTarget,edgeLengthMm,edgeSpeedKmh,edgeFlags,edgeWay,
      restrictionNodeIds,restrictionOffsets,restrictionFromWay,restrictionToWay,
      restrictionKind,restrictionUTurn
    ].reduce((sum,array)=>sum+array.byteLength,0);
    return {
      lonE7,latE7,offsets,edgeTarget,edgeLengthMm,
      edgeSpeedKmh,edgeFlags,edgeWay,restrictionNodeIds,restrictionOffsets,
      restrictionFromWay,restrictionToWay,restrictionKind,restrictionUTurn,
      nodeCount,edgeCount,restrictionCount,wayCount,byteLength
    };
  }

  return {
    HEADER_SIZE,
    SECTION_COUNT,
    SECTION_NAMES,
    COORDINATE_SCALE,
    LENGTH_UNIT_MM,
    CHECKSUM_SHA256_IN_MANIFEST,
    encode,
    inspect,
    decode
  };
});
