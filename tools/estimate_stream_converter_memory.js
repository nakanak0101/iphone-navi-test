#!/usr/bin/env node
"use strict";
// Allocation model for the experimental 1-pass and proposed 2-pass converters.
// Reports typed-array reservation estimates only; it is NOT a process RAM/RSS estimate.
const fs=require("node:fs");
const manifestPath=process.argv[2];
if(!manifestPath)throw new Error("Usage: node tools/estimate_stream_converter_memory.js <csr-manifest.json>");
const m=JSON.parse(fs.readFileSync(manifestPath,"utf8"));
for(const k of ["nodes","directedEdges","ways","turnRowsCompiled","restrictedViaNodes"]) {
  if(!Number.isSafeInteger(m[k])||m[k]<0)throw new Error("Invalid manifest count: "+k);
}
const N=m.nodes,E=m.directedEdges,T=m.turnRowsCompiled,R=m.restrictedViaNodes;
const BLOCK=262144, BLOCK_BYTES_PER_EDGE=27, FINAL_EDGE_BYTES_PER_EDGE=23;
function nextPow2(n){let p=1;while(p<n)p*=2;return p;}
const nodeCapacity=nextPow2(Math.max(N,1<<21));
const hashCapacity=nextPow2(Math.max(2,2*N));
const nodeArrays=nodeCapacity*16;
const nodeHash=hashCapacity*4;
const edgeBlocks=Math.ceil(E/BLOCK)*BLOCK*BLOCK_BYTES_PER_EDGE;
const edgeFinal=E*FINAL_EDGE_BYTES_PER_EDGE;
const offsets=(N+1)*4;
const cursor=N*4;
const degree=N*4;
const restrictions=R*4+(R+1)*4+T*(4+4+1+1);
const onePassUpper=nodeArrays+nodeHash+edgeBlocks+edgeFinal+offsets+cursor+restrictions;
const pass1ArrayWorkspace=nodeArrays+nodeHash+degree;
const twoPassFloor=nodeArrays+nodeHash+offsets+cursor+edgeFinal+restrictions;
const mib=n=>+(n/1048576).toFixed(2);
console.log("ALLOCATION MODEL (MiB; not measured RAM/RSS)");
console.log(JSON.stringify({
 nodes:N, directedEdges:E, ways:m.ways,
 nodeArrays:mib(nodeArrays), nodeHash:mib(nodeHash),
 onePassEdgeBlocksReserved:mib(edgeBlocks), finalEdgeArrays:mib(edgeFinal),
 csrOffsets:mib(offsets), fillCursor:mib(cursor), firstPassDegreeArray:mib(degree),
 restrictionArrays:mib(restrictions),
 onePassTrackedTypedArrayReservation:mib(onePassUpper),
 twoPassTrackedTypedArrayReservation:mib(twoPassFloor),
 expectedBlockCount:Math.ceil(E/BLOCK),
 assumptions:{
  nodeCapacity,hashCapacity,blockEdges:BLOCK,
  blockBytesPerEdge:BLOCK_BYTES_PER_EDGE,finalBytesPerEdge:FINAL_EDGE_BYTES_PER_EDGE,
  excludes:"JS Map/string dictionary overhead, parse batches, gzip buffers, allocator fragmentation, Safari/WebKit/GPU and route-search workspace"
 }
},null,2));
