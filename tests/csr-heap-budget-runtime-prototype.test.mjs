import assert from "node:assert/strict";
import {
  BudgetedTypedMinHeap,
  HeapAllocationError,
  HeapBudgetError,
  runFailClosedRouteSearch
} from "../experiments/csr-heap-budgeted-prototype.mjs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const CSR = require("../experiments/csr-graph.js");
const ENTRY_BYTES = 12;

function drain(heap) {
  const values = [];
  while (heap.size) values.push(heap.pop());
  return values;
}

// The experimental heap preserves the current CSR heap's min-priority ordering.
const input = [
  [100, 9], [101, 4], [102, 7], [103, 1], [104, 3],
  [105, 2], [106, 8], [107, 5], [108, 6], [109, 0]
];
const referenceOrder = CSR.testHeapInvariant();
const prototype = new BudgetedTypedMinHeap({ initialCapacity: 2, maxHeapBytes: 4096 });
for (const [state, priority] of input) prototype.push(state, priority);
assert.deepEqual(drain(prototype), referenceOrder,
  "budgeted prototype must preserve the existing TypedMinHeap ordering");

// 1. No-growth boundary.
const stable = new BudgetedTypedMinHeap({
  initialCapacity: 1024,
  maxHeapBytes: 1024 * ENTRY_BYTES
});
for (let i = 0; i < 1024; i++) stable.push(i, i);
assert.equal(stable.states.length, 1024);
assert.equal(stable.peakBytes, 12_288);
assert.equal(stable.resizeEvents, 0);

// 2. One doubling must include simultaneous old+new buffers in the peak.
const exactGrowth = new BudgetedTypedMinHeap({
  initialCapacity: 1024,
  maxHeapBytes: 36_864,
  maxHeapEntries: 2048
});
for (let i = 0; i < 1025; i++) exactGrowth.push(i, i);
assert.equal(exactGrowth.states.length, 2048);
assert.equal(exactGrowth.byteLength, 24_576);
assert.equal(exactGrowth.resizeOverlapBytesHighWater, 36_864);
assert.equal(exactGrowth.peakBytes, 36_864);
assert.equal(exactGrowth.resizeEvents, 1);

// 3. A one-byte-short cap refuses before allocating the replacement arrays.
let allocations = 0;
const refused = new BudgetedTypedMinHeap({
  initialCapacity: 2,
  maxHeapBytes: 71,
  allocate(Type, length) { allocations++; return new Type(length); }
});
refused.push(1, 1);
refused.push(2, 2);
const oldStates = refused.states;
const oldPriorities = refused.priorities;
const allocationsBeforeRefusal = allocations;
assert.throws(() => refused.push(3, 3),
  error => error instanceof HeapBudgetError &&
    error.reason === "resize_peak_exceeds_heap_budget");
assert.equal(allocations, allocationsBeforeRefusal,
  "replacement buffers must not be allocated when transient peak exceeds cap");
assert.strictEqual(refused.states, oldStates);
assert.strictEqual(refused.priorities, oldPriorities);
assert.equal(refused.size, 2);
assert.deepEqual(drain(refused), [1, 2],
  "heap remains usable after refusing an over-budget growth");

// 4. Capacity-entry guard is independent from the byte budget.
const entryLimited = new BudgetedTypedMinHeap({
  initialCapacity: 2,
  maxHeapBytes: 1000,
  maxHeapEntries: 2
});
entryLimited.push(1, 1);
entryLimited.push(2, 2);
assert.throws(() => entryLimited.push(3, 3),
  error => error instanceof HeapBudgetError &&
    error.reason === "max_heap_entries_exceeded");
assert.equal(entryLimited.states.length, 2);
assert.deepEqual(drain(entryLimited), [1, 2]);

// 5. The initial allocation is also guarded before allocator invocation.
let initialAllocationCalls = 0;
assert.throws(() => new BudgetedTypedMinHeap({
  initialCapacity: 1024,
  maxHeapBytes: 12_287,
  allocate(Type, length) { initialAllocationCalls++; return new Type(length); }
}), error => error instanceof HeapBudgetError &&
  error.reason === "initial_capacity_exceeds_heap_budget");
assert.equal(initialAllocationCalls, 0);

// 6. A real allocation error during growth leaves old arrays and queue intact.
const failingAllocator = (Type, length) => {
  if (Type === Float64Array && length === 4) {
    throw new RangeError("Injected typed-array allocation failure");
  }
  return new Type(length);
};
const allocationFailure = new BudgetedTypedMinHeap({
  initialCapacity: 2,
  maxHeapBytes: 72,
  maxHeapEntries: 4,
  allocate: failingAllocator
});
allocationFailure.push(10, 10);
allocationFailure.push(20, 20);
const allocationOldStates = allocationFailure.states;
const allocationOldPriorities = allocationFailure.priorities;
assert.throws(() => allocationFailure.push(30, 30),
  error => error instanceof HeapAllocationError &&
    error.code === "CSR_HEAP_ALLOCATION_FAILED");
assert.strictEqual(allocationFailure.states, allocationOldStates);
assert.strictEqual(allocationFailure.priorities, allocationOldPriorities);
assert.equal(allocationFailure.size, 2);
assert.deepEqual(drain(allocationFailure), [10, 20]);

// 7. Search adapter never exposes a partially built candidate route.
const budgetResult = runFailClosedRouteSearch(() => {
  const heap = new BudgetedTypedMinHeap({
    initialCapacity: 1,
    maxHeapBytes: 12,
    maxHeapEntries: 1
  });
  heap.push(0, 0);
  heap.push(1, 1);
  return { path: [0, 1], edgePath: [0], km: 1, minutes: 2, cost: 2 };
});
assert.equal(budgetResult.path, null);
assert.equal(budgetResult.edgePath, null);
assert.equal(budgetResult.km, null);
assert.equal(budgetResult.minutes, null);
assert.equal(budgetResult.cost, null);
assert.equal(budgetResult.searchBudgetExceeded, true);
assert.equal(budgetResult.searchAllocationFailed, false);

const allocationResult = runFailClosedRouteSearch(() => {
  throw new HeapAllocationError(new RangeError("simulated OOM"));
});
assert.equal(allocationResult.path, null);
assert.equal(allocationResult.searchAllocationFailed, true);
assert.equal(allocationResult.searchBudgetExceeded, false);

// Unrelated implementation errors must not be hidden as resource failures.
assert.throws(() => runFailClosedRouteSearch(() => {
  throw new TypeError("programming error");
}), /programming error/);

console.log(JSON.stringify({
  result: "PASS",
  cases: [
    "min-heap ordering matches current CSR TypedMinHeap",
    "no-growth capacity boundary",
    "doubling transient overlap included in high-water",
    "pre-allocation refusal leaves old heap intact",
    "entry-cap refusal leaves old heap intact",
    "initial capacity checked before allocation",
    "typed-array allocation failure leaves old heap usable",
    "budget/allocation failures return no partial route",
    "unrelated programming errors remain visible"
  ],
  peakExamples: {
    initial1024Bytes: 1024 * ENTRY_BYTES,
    resize1024To2048TransientBytes: 36_864,
    newLiveBytesAfterResize: 2048 * ENTRY_BYTES
  },
  isolatedPrototypeOnly: true
}, null, 2));
