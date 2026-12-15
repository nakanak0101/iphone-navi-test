"use strict";
// Test-only helper documenting and enforcing the current PMTiles Blob verification
// boundary. This does not replace the runtime downloader or claim network streaming.
function inspectPMTilesTransferBoundary(dataManagerSource) {
  if (typeof dataManagerSource !== "string" || !dataManagerSource.length) {
    throw new TypeError("data-manager source must be non-empty text");
  }

  const hasChunkVerifier = /async function verifyPMTilesChunks\(blob, file, signal/.test(dataManagerSource);
  const readsBlobSlices = /blob\.slice\(start, end\)\.arrayBuffer\(\)/.test(dataManagerSource);
  const stillBuffersFetchResponse = /await response\.blob\(\)/.test(dataManagerSource);
  const hasDirectStreamToIndexedDB = /response\.body\.getReader\([\s\S]{0,2000}objectStore\([^)]*\)\.put/.test(dataManagerSource);
  const returnsWholeBlobFromReader = /async function readWithProgress[\s\S]{0,2500}return new Blob\(chunks/.test(dataManagerSource);

  return Object.freeze({
    hasChunkVerifier,
    readsBlobSlices,
    stillBuffersFetchResponse,
    hasDirectStreamToIndexedDB,
    returnsWholeBlobFromReader,
    wholeResponseBlobRetained: stillBuffersFetchResponse || returnsWholeBlobFromReader,
    streamingToIndexedDBProven: hasDirectStreamToIndexedDB
  });
}

if (typeof module !== "undefined") {
  module.exports = { inspectPMTilesTransferBoundary };
}
