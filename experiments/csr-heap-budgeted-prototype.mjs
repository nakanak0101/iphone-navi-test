export class HeapBudgetError extends Error {
  constructor(reason, details = {}) {
    super("CSR heap budget refused allocation: " + reason);
    this.name = "HeapBudgetError";
    this.code = "CSR_HEAP_BUDGET_EXCEEDED";
    this.reason = reason;
    this.details = details;
  }
}

export class HeapAllocationError extends Error {
  constructor(cause, details = {}) {
    super("CSR heap typed-array allocation failed");
    this.name = "HeapAllocationError";
    this.code = "CSR_HEAP_ALLOCATION_FAILED";
    this.cause = cause;
    this.details = details;
  }
}

const ENTRY_BYTES = Uint32Array.BYTES_PER_ELEMENT + Float64Array.BYTES_PER_ELEMENT;

function requireSafeInteger(name, value, minimum) {
  if (!Number.isSafeInteger(value) || value < minimum) {
    throw new RangeError(name + " must be a safe integer >= " + minimum);
  }
}

/**
 * Isolated prototype copied from the current CSR TypedMinHeap behavior.
 * It is not imported by experiments/csr-graph.js or the PWA runtime.
 *
 * maxHeapBytes includes the temporary old+new typed-array overlap at growth.
 * maxHeapEntries caps allocated capacity, not current queue size.
 */
export class BudgetedTypedMinHeap {
  constructor({
    initialCapacity = 1024,
    maxHeapBytes = Number.MAX_SAFE_INTEGER,
    maxHeapEntries = Number.MAX_SAFE_INTEGER,
    allocate = (Type, length) => new Type(length)
  } = {}) {
    requireSafeInteger("initialCapacity", initialCapacity, 1);
    requireSafeInteger("maxHeapBytes", maxHeapBytes, 0);
    requireSafeInteger("maxHeapEntries", maxHeapEntries, 1);
    if (typeof allocate !== "function") throw new TypeError("allocate must be a function");
    if (initialCapacity > maxHeapEntries) {
      throw new HeapBudgetError("initial_capacity_exceeds_entry_limit", {
        initialCapacity, maxHeapEntries
      });
    }

    const initialBytes = initialCapacity * ENTRY_BYTES;
    if (!Number.isSafeInteger(initialBytes) || initialBytes > maxHeapBytes) {
      throw new HeapBudgetError("initial_capacity_exceeds_heap_budget", {
        initialCapacity, initialBytes, maxHeapBytes
      });
    }

    let states;
    let priorities;
    try {
      states = allocate(Uint32Array, initialCapacity);
      priorities = allocate(Float64Array, initialCapacity);
      if (!(states instanceof Uint32Array) || states.length !== initialCapacity ||
          !(priorities instanceof Float64Array) || priorities.length !== initialCapacity) {
        throw new TypeError("allocator returned an invalid typed array");
      }
    } catch (cause) {
      throw new HeapAllocationError(cause, { initialCapacity, initialBytes });
    }

    this.states = states;
    this.priorities = priorities;
    this.size = 0;
    this.lastPriority = Infinity;
    this.maxHeapBytes = maxHeapBytes;
    this.maxHeapEntries = maxHeapEntries;
    this.allocate = allocate;
    this.peakBytes = initialBytes;
    this.resizeEvents = 0;
    this.capacityHighWater = initialCapacity;
    this.resizeOverlapBytesHighWater = 0;
  }

  grow() {
    const currentCapacity = this.states.length;
    const nextCapacity = currentCapacity * 2;
    if (!Number.isSafeInteger(nextCapacity)) {
      throw new HeapBudgetError("capacity_overflow", { currentCapacity });
    }
    if (nextCapacity > this.maxHeapEntries) {
      throw new HeapBudgetError("max_heap_entries_exceeded", {
        currentCapacity, nextCapacity, maxHeapEntries: this.maxHeapEntries
      });
    }

    const oldBytes = currentCapacity * ENTRY_BYTES;
    const newBytes = nextCapacity * ENTRY_BYTES;
    const transientBytes = oldBytes + newBytes;
    if (!Number.isSafeInteger(transientBytes) || transientBytes > this.maxHeapBytes) {
      throw new HeapBudgetError("resize_peak_exceeds_heap_budget", {
        currentCapacity, nextCapacity, transientBytes, maxHeapBytes: this.maxHeapBytes
      });
    }

    // Allocate and copy into locals. Keep the current heap untouched until
    // both new arrays are allocated and populated successfully.
    let states;
    let priorities;
    try {
      states = this.allocate(Uint32Array, nextCapacity);
      priorities = this.allocate(Float64Array, nextCapacity);
      if (!(states instanceof Uint32Array) || states.length !== nextCapacity ||
          !(priorities instanceof Float64Array) || priorities.length !== nextCapacity) {
        throw new TypeError("allocator returned an invalid typed array");
      }
      states.set(this.states);
      priorities.set(this.priorities);
    } catch (cause) {
      throw new HeapAllocationError(cause, {
        currentCapacity, nextCapacity, transientBytes
      });
    }

    this.states = states;
    this.priorities = priorities;
    this.peakBytes = Math.max(this.peakBytes, transientBytes);
    this.resizeOverlapBytesHighWater = Math.max(
      this.resizeOverlapBytesHighWater, transientBytes
    );
    this.capacityHighWater = Math.max(this.capacityHighWater, nextCapacity);
    this.resizeEvents++;
  }

  push(state, priority) {
    if (!Number.isSafeInteger(state) || state < 0 || state > 0xffffffff) {
      throw new RangeError("state must be a Uint32-compatible safe integer");
    }
    if (!Number.isFinite(priority)) throw new RangeError("priority must be finite");
    if (this.size === this.states.length) this.grow();

    let index = this.size++;
    while (index > 0) {
      const parent = (index - 1) >> 1;
      if (this.priorities[parent] <= priority) break;
      this.states[index] = this.states[parent];
      this.priorities[index] = this.priorities[parent];
      index = parent;
    }
    this.states[index] = state;
    this.priorities[index] = priority;
  }

  pop() {
    if (!this.size) return -1;
    const rootState = this.states[0];
    this.lastPriority = this.priorities[0];
    const lastIndex = --this.size;
    const lastState = this.states[lastIndex];
    const lastPriority = this.priorities[lastIndex];
    if (lastIndex) {
      let index = 0;
      while (true) {
        const left = index * 2 + 1;
        const right = left + 1;
        if (left >= lastIndex) break;
        let child = left;
        if (right < lastIndex && this.priorities[right] < this.priorities[left]) {
          child = right;
        }
        if (this.priorities[child] >= lastPriority) break;
        this.states[index] = this.states[child];
        this.priorities[index] = this.priorities[child];
        index = child;
      }
      this.states[index] = lastState;
      this.priorities[index] = lastPriority;
    }
    return rootState;
  }

  get byteLength() {
    return this.states.byteLength + this.priorities.byteLength;
  }
}

/**
 * Contract adapter for a future search caller. Budget/allocation failures
 * never expose a candidate or partial route. Other programming errors escape.
 */
export function runFailClosedRouteSearch(search) {
  try {
    return search();
  } catch (error) {
    if (!(error instanceof HeapBudgetError) && !(error instanceof HeapAllocationError)) {
      throw error;
    }
    return {
      path: null,
      edgePath: null,
      km: null,
      minutes: null,
      cost: null,
      searchBudgetExceeded: error instanceof HeapBudgetError,
      searchAllocationFailed: error instanceof HeapAllocationError,
      searchFailureCode: error.code,
      searchFailureReason: error.reason || error.message
    };
  }
}
