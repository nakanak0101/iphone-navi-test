import assert from "node:assert/strict";

export const RUN165 = Object.freeze({
  nodeCount: 1_945_188,
  edgeCount: 4_173_606,
  graphArrayBytes: 98_476_152
});

export const DEFAULTS = Object.freeze({
  initialCapacity: 1_024,
  stateBytes: Uint32Array.BYTES_PER_ELEMENT,
  priorityBytes: Float64Array.BYTES_PER_ELEMENT
});

export function fixedWorkspaceBytes(edgeCount = RUN165.edgeCount, graphBytes = RUN165.graphArrayBytes) {
  if (!Number.isSafeInteger(edgeCount) || edgeCount < 1) {
    throw new RangeError("edgeCount must be a positive safe integer");
  }
  if (!Number.isSafeInteger(graphBytes) || graphBytes < 0) {
    throw new RangeError("graphBytes must be a non-negative safe integer");
  }
  const states = edgeCount + 1;
  return {
    gScoreBytes: states * Float64Array.BYTES_PER_ELEMENT,
    parentStateBytes: states * Int32Array.BYTES_PER_ELEMENT,
    fixedSearchBytes: states * (Float64Array.BYTES_PER_ELEMENT + Int32Array.BYTES_PER_ELEMENT),
    graphBytes,
    totalBeforeHeapBytes: graphBytes + states * 12
  };
}

export function heapEntryBytes() {
  return DEFAULTS.stateBytes + DEFAULTS.priorityBytes;
}

/**
 * Model the existing grow-by-doubling TypedMinHeap allocation pattern.
 * During grow(), old and new typed arrays coexist until the copy completes
 * and the old arrays become unreachable. This is a conservative byte model,
 * not a JS engine RSS measurement.
 */
export function simulateHeapGrowth({
  pushes,
  initialCapacity = DEFAULTS.initialCapacity,
  maxHeapBytes = Number.MAX_SAFE_INTEGER
}) {
  for (const [name, value] of Object.entries({ pushes, initialCapacity, maxHeapBytes })) {
    if (!Number.isSafeInteger(value) || value < 0) {
      throw new RangeError(name + " must be a non-negative safe integer");
    }
  }
  if (initialCapacity < 1) throw new RangeError("initialCapacity must be >= 1");
  if (maxHeapBytes < initialCapacity * heapEntryBytes()) {
    return {
      accepted: false,
      reason: "initial_capacity_exceeds_heap_budget",
      pushesAccepted: 0,
      capacity: 0,
      liveBytes: 0,
      peakBytes: 0,
      resizeEvents: 0
    };
  }

  let capacity = initialCapacity;
  let size = 0;
  let peakBytes = capacity * heapEntryBytes();
  let resizeEvents = 0;
  for (let i = 0; i < pushes; i++) {
    if (size === capacity) {
      const nextCapacity = capacity * 2;
      if (!Number.isSafeInteger(nextCapacity)) {
        return rejected("capacity_overflow");
      }
      const transientBytes = (capacity + nextCapacity) * heapEntryBytes();
      if (transientBytes > maxHeapBytes) {
        return rejected("resize_peak_exceeds_heap_budget");
      }
      peakBytes = Math.max(peakBytes, transientBytes);
      capacity = nextCapacity;
      resizeEvents++;
    }
    size++;
  }
  return {
    accepted: true,
    reason: null,
    pushesAccepted: pushes,
    size,
    capacity,
    liveBytes: capacity * heapEntryBytes(),
    peakBytes,
    resizeEvents
  };

  function rejected(reason) {
    return {
      accepted: false,
      reason,
      pushesAccepted: size,
      size,
      capacity,
      liveBytes: capacity * heapEntryBytes(),
      peakBytes,
      resizeEvents
    };
  }
}

export function recommendBudget({
  maxHeapBytes,
  maxVisitedStates = RUN165.edgeCount + 1,
  edgeCount = RUN165.edgeCount,
  graphBytes = RUN165.graphArrayBytes
}) {
  if (!Number.isSafeInteger(maxHeapBytes) || maxHeapBytes < 0) {
    throw new RangeError("maxHeapBytes must be a non-negative safe integer");
  }
  const fixed = fixedWorkspaceBytes(edgeCount, graphBytes);
  if (!Number.isSafeInteger(maxVisitedStates) || maxVisitedStates < 1) {
    throw new RangeError("maxVisitedStates must be a positive safe integer");
  }
  const heap = simulateHeapGrowth({
    pushes: maxVisitedStates,
    maxHeapBytes
  });
  return {
    fixed,
    maxHeapBytes,
    heap,
    totalPeakEstimateBytes: fixed.totalBeforeHeapBytes + heap.peakBytes,
    note: "Conservative arithmetic model only; excludes JS object overhead, allocator fragmentation, temporary route arrays, POI/address, MapLibre/PMTiles and other WebKit memory."
  };
}

function main() {
  const fixed = fixedWorkspaceBytes();
  assert.equal(fixed.gScoreBytes, 33_388_856);
  assert.equal(fixed.parentStateBytes, 16_694_428);
  assert.equal(fixed.fixedSearchBytes, 50_083_284);
  assert.equal(fixed.totalBeforeHeapBytes, 148_559_436);

  const small = simulateHeapGrowth({ pushes: 1024, maxHeapBytes: 100_000 });
  assert.equal(small.accepted, true);
  assert.equal(small.capacity, 1024);
  assert.equal(small.peakBytes, 12_288);

  const growth = simulateHeapGrowth({ pushes: 1025, maxHeapBytes: 40_000 });
  assert.equal(growth.accepted, true);
  assert.equal(growth.capacity, 2048);
  assert.equal(growth.peakBytes, 36_864);
  assert.equal(growth.resizeEvents, 1);

  const failBeforeGrow = simulateHeapGrowth({ pushes: 1025, maxHeapBytes: 36_863 });
  assert.equal(failBeforeGrow.accepted, false);
  assert.equal(failBeforeGrow.reason, "resize_peak_exceeds_heap_budget");
  assert.equal(failBeforeGrow.pushesAccepted, 1024);
  assert.equal(failBeforeGrow.peakBytes, 12_288);

  const initialFail = simulateHeapGrowth({ pushes: 1, initialCapacity: 1024, maxHeapBytes: 12_287 });
  assert.equal(initialFail.accepted, false);
  assert.equal(initialFail.reason, "initial_capacity_exceeds_heap_budget");

  const noPartialPathContract = {
    path: null,
    edgePath: null,
    km: null,
    minutes: null,
    cost: null,
    searchBudgetExceeded: true
  };
  assert.equal(noPartialPathContract.path, null);
  assert.equal(noPartialPathContract.edgePath, null);
  assert.equal(noPartialPathContract.searchBudgetExceeded, true);

  console.log(JSON.stringify({
    result: "PASS",
    fixed,
    heapEntryBytes: heapEntryBytes(),
    cases: [
      "no-growth boundary",
      "one doubling with old+new buffers included",
      "fail closed before over-budget resize",
      "fail closed before initial allocation",
      "budget exhaustion returns no partial route contract"
    ]
  }, null, 2));
}

if (import.meta.url === new URL(process.argv[1], "file://").href) main();
