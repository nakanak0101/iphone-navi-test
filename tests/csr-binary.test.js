const assert = require("node:assert/strict");
const CSR = require("../experiments/csr-graph.js");
const Binary = require("../experiments/csr-binary.js");

function throws(fn, pattern, message) {
  assert.throws(fn, pattern, message);
}

const raw = {
  region: "binary-roundtrip",
  nodes: {
    A:{lon:139.00000004,lat:35.00000004},
    B:{lon:139.00100004,lat:35.00000004},
    C:{lon:139.00200004,lat:35.00000004},
    D:{lon:139.00100004,lat:35.00100004},
    E:{lon:139.00300004,lat:35.00100004}
  },
  edges: [
    {from:"A",to:"B",km:0.1001234,speed:48.2802,way_id:"ab"},
    {from:"B",to:"C",km:0.1002345,speed:50.125,way_id:"bc",toll:true},
    {from:"A",to:"D",km:0.2003456,speed:40.5,way_id:"ad"},
    {from:"D",to:"C",km:0.2004567,speed:42.75,way_id:"dc"},
    {from:"C",to:"E",km:0.1005678,speed:35.25,way_id:"ce"}
  ],
  turnRestrictions: [
    {viaNode:"B",fromWay:"ab",toWay:"bc",kind:"no",restriction:"no_straight_on"},
    {viaNode:"C",fromWay:"bc",toWay:"ce",kind:"no",restriction:"no_straight_on"}
  ]
};

const original = CSR.create(raw);
const encoded = Binary.encode(original);
const inspected = Binary.inspect(encoded);
assert.equal(Binary.HEADER_SIZE,320);
assert.equal(Binary.SECTION_COUNT,14);
assert.equal(inspected.major,1);
assert.equal(inspected.minor,0);
assert.equal(inspected.headerSize,320);
assert.equal(inspected.counts.nodeCount,5);
assert.equal(inspected.counts.edgeCount,5);
assert.equal(inspected.counts.restrictedNodeCount,2);
assert.equal(inspected.counts.restrictionCount,2);
assert.equal(inspected.counts.wayCount,6); // empty way sentinel + five named ways
assert.equal(inspected.counts.roadNameCount,0);
assert.equal(inspected.counts.totalBytes,encoded.byteLength);
assert.deepEqual(inspected.descriptors.map(x=>x.name),Binary.SECTION_NAMES);
for(const section of inspected.descriptors) {
  assert.equal(section.offset%8,0,"all section starts are 8-byte aligned");
  assert(section.offset>=Binary.HEADER_SIZE);
  assert(section.offset+section.byteLength<=encoded.byteLength);
}

const decoded=Binary.decode(encoded);
assert.equal(decoded.lonE7.buffer,encoded.buffer,
  "aligned little-endian sections should be zero-copy views over the original binary buffer");
assert.equal(decoded.latE7.buffer,encoded.buffer);
assert.equal(decoded.edgeTarget.buffer,encoded.buffer);
assert.equal(decoded.edgeLengthMm.buffer,encoded.buffer);
assert.equal(decoded.edgeSpeedKmh.buffer,encoded.buffer);
assert.equal(decoded.edgeLengthKm,undefined,
  "binary-backed graph should not allocate a duplicate Float32 edge-length array");
assert.equal(decoded.lonE7.byteOffset,inspected.descriptors.find(x=>x.name==="longitudeE7").offset);
assert.equal(decoded.nodeCount,original.nodeCount);
assert.equal(decoded.nodeIds,undefined,
  "binary graph must not allocate a JS array of node ID strings");
assert.equal(decoded.nodeIndex,undefined,
  "binary graph must not allocate a JS node ID Map");
assert.equal(decoded.wayIds,undefined,
  "binary graph must not allocate a JS array of way ID strings");
assert.equal(decoded.wayCount,original.wayCount);
assert.equal(decoded.edgeCount,original.edgeCount);
assert.equal(decoded.restrictionCount,original.restrictionCount);
assert.equal(decoded.restrictionNodeIds.length,2);
assert.equal(decoded.edgeSpeedKmh[0],original.edgeSpeedKmh[0]);
assert.equal(decoded.edgeWay[0],original.edgeWay[0]);
assert.equal(decoded.restrictionKind[0],original.restrictionKind[0]);
assert.equal(decoded.restrictionToWay[0],original.restrictionToWay[0]);

// The millimetre edge-length field is intentionally quantized to 1 mm.
// Route costs must remain within a bounded error after the binary round trip.
const toDenseId = originalId => original.nodeIndex.get(String(originalId));
const restoreOriginalPath = densePath => densePath.map(id=>original.nodeIds[Number(id)]);
for(const [start,goal] of [["A","E"],["A","C"],["D","E"]]) {
  for(const mode of ["fastest","shortest"]) {
    const before=CSR.findPathTypedDijkstra(original,start,goal,mode);
    const beforeReference=CSR.findPath(original,start,goal,mode);
    const denseStart=toDenseId(start),denseGoal=toDenseId(goal);
    const after=CSR.findPathTypedDijkstra(decoded,denseStart,denseGoal,mode);
    const afterReference=CSR.findPath(decoded,denseStart,denseGoal,mode);
    assert.equal(after===null,before===null,"binary round trip must preserve route reachability");
    assert.equal(afterReference===null,beforeReference===null,
      "Map/Set reference router must also accept dense numeric IDs without a lookup Map");
    if(before) {
      assert.deepEqual(restoreOriginalPath(after.path),before.path,
        "binary dense-ID path must map back to the same original route");
      assert.deepEqual(restoreOriginalPath(afterReference.path),beforeReference.path,
        "reference route path must also survive binary dense-ID round trip");
      assert(Math.abs(afterReference.cost-beforeReference.cost)<2e-5);
      assert(Math.abs(after.cost-before.cost)<2e-5,
        "millimetre quantization must keep route cost close to the reference");
    }
  }
}
const avoidBefore=CSR.findPathTypedDijkstra(original,"A","E","fastest",{avoidTolls:true});
const avoidAfter=CSR.findPathTypedDijkstra(decoded,toDenseId("A"),toDenseId("E"),"fastest",{avoidTolls:true});
assert(avoidBefore && avoidAfter);
assert.deepEqual(restoreOriginalPath(avoidAfter.path),avoidBefore.path);

// A decoded graph can be re-encoded directly from the same mm array without creating km copies.
const reencoded=Binary.encode(decoded);
const redecode=Binary.decode(reencoded);
assert.deepEqual(redecode.edgeLengthMm,decoded.edgeLengthMm);
assert.equal(redecode.edgeLengthMm.buffer,reencoded.buffer);

// A Uint8Array view with a non-zero byteOffset is valid input.
const prefixed=new Uint8Array(encoded.byteLength+13);
prefixed.set(encoded,13);
const subview=prefixed.subarray(13);
const copiedSubview=Binary.decode(subview);
assert.deepEqual(copiedSubview.edgeTarget,decoded.edgeTarget);
assert.notEqual(copiedSubview.lonE7.buffer,prefixed.buffer,
  "unaligned subview must use the defensive copy path");

// Corrupt magic/version/total size/section range/section size/overlap/reserved bytes.
const badMagic=encoded.slice();
badMagic[0]^=0xff;
throws(()=>Binary.inspect(badMagic),/magic/i,"invalid magic must be rejected");

const badVersion=encoded.slice();
new DataView(badVersion.buffer).setUint16(8,2,true);
throws(()=>Binary.inspect(badVersion),/major version/i,"unknown major version must be rejected");

const badTotal=encoded.slice();
new DataView(badTotal.buffer).setUint32(44,encoded.byteLength-1,true);
throws(()=>Binary.inspect(badTotal),/byte count/i,"wrong total size must be rejected");

const badRange=encoded.slice();
new DataView(badRange.buffer).setUint32(64,0xfffffff8,true);
throws(()=>Binary.inspect(badRange),/exceeds file length|section offset/i,"out-of-file section must be rejected");

const badLength=encoded.slice();
new DataView(badLength.buffer).setUint32(72,new DataView(badLength.buffer).getUint32(72,true)+4,true);
throws(()=>Binary.inspect(badLength),/byte length mismatch/i,"wrong section size must be rejected");

const overlapping=encoded.slice();
const overlappingView=new DataView(overlapping.buffer);
const firstOffset=overlappingView.getUint32(64,true);
overlappingView.setUint32(80,firstOffset,true);
overlappingView.setUint32(84,0,true);
throws(()=>Binary.inspect(overlapping),/overlap/i,"overlapping sections must be rejected");

const reserved=encoded.slice();
reserved[319]=1;
throws(()=>Binary.inspect(reserved),/reserved/i,"non-zero reserved header byte must be rejected");

// The header can be valid while section content is corrupt; decode validates indices.
const badTarget=encoded.slice();
const targetDescriptor=inspected.descriptors.find(x=>x.name==="edgeTarget");
new DataView(badTarget.buffer).setUint32(targetDescriptor.offset,0xffffffff,true);
throws(()=>Binary.decode(badTarget),/edge target/i,"out-of-range decoded node index must be rejected");



// Reject invalid edge speeds and out-of-range geographic coordinates.
const badSpeed=encoded.slice();
const speedDescriptor=inspected.descriptors.find(x=>x.name==="edgeSpeedKmh");
new DataView(badSpeed.buffer).setFloat32(speedDescriptor.offset,NaN,true);
throws(()=>Binary.decode(badSpeed),/speed is invalid/i,"NaN edge speed must be rejected");

const badCoordinate=encoded.slice();
const latitudeDescriptor=inspected.descriptors.find(x=>x.name==="latitudeE7");
new DataView(badCoordinate.buffer).setInt32(latitudeDescriptor.offset,1000000000,true);
throws(()=>Binary.decode(badCoordinate),/coordinate is outside valid E7 range/i,
  "latitude outside +/-90 degrees must be rejected");

// Reject broken adjacency and empty sparse restriction groups.
const badOffsets=encoded.slice();
const offsetsDescriptor=inspected.descriptors.find(x=>x.name==="nodeEdgeOffsets");
new DataView(badOffsets.buffer).setUint32(offsetsDescriptor.offset+4,encoded.byteLength,true);
throws(()=>Binary.decode(badOffsets),/adjacency offsets are not monotonic|CSR section/i,
  "out-of-range adjacency offsets must be rejected");

const emptyRestrictionGroup=encoded.slice();
const restrictionOffsetDescriptor=inspected.descriptors.find(x=>x.name==="restrictionOffsets");
new DataView(emptyRestrictionGroup.buffer).setUint32(restrictionOffsetDescriptor.offset+4,0,true);
throws(()=>Binary.decode(emptyRestrictionGroup),/restriction interval is empty/i,
  "restricted via node with zero rows must be rejected");

// Encoder must not serialize invalid source graph speeds or coordinates.
const invalidSource=CSR.create(raw);
invalidSource.edgeSpeedKmh[0]=0;
throws(()=>Binary.encode(invalidSource),/edge speed is invalid/i,
  "encoder must reject invalid edge speed");

console.log("PASS: NAVICSR1 header/section alignment/length checks, endian-safe decode path, route round-trip and corruption rejection");
