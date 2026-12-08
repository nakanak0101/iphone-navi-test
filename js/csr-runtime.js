// NAVICSR1 runtime loader/router. Experimental and opt-in; the PWA JSON route remains the default.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.NaviCSRGraph = api;
    root.NaviCSRRuntime = api;
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const FLAG_TOLL = 1;
  const FLAG_BRIDGE = 2;
  const FLAG_TUNNEL = 4;

  function create(raw) {
    if (!raw || !raw.nodes || !Array.isArray(raw.edges)) {
      throw new TypeError("Invalid source graph");
    }
    const nodeIds = Object.keys(raw.nodes);
    if (!nodeIds.length) throw new Error("Graph has no nodes");

    const nodeIndex = new Map();
    for (let i = 0; i < nodeIds.length; i++) nodeIndex.set(nodeIds[i], i);

    const wayIds = [];
    const wayIndex = new Map();
    internWay("");
    function internWay(value) {
      const key = value == null ? "" : String(value);
      if (wayIndex.has(key)) return wayIndex.get(key);
      const id = wayIds.length;
      wayIds.push(key);
      wayIndex.set(key, id);
      return id;
    }

    const nodeCount = nodeIds.length;
    const edgeCount = raw.edges.length;
    const lonE7 = new Int32Array(nodeCount);
    const latE7 = new Int32Array(nodeCount);
    const offsets = new Uint32Array(nodeCount + 1);
    const edgeTarget = new Uint32Array(edgeCount);
    const edgeLengthKm = new Float32Array(edgeCount);
    const edgeSpeedKmh = new Float32Array(edgeCount);
    const edgeFlags = new Uint16Array(edgeCount);
    const edgeWay = new Uint32Array(edgeCount);
    const degrees = new Uint32Array(nodeCount);

    for (let i = 0; i < nodeCount; i++) {
      const point = raw.nodes[nodeIds[i]];
      const lon = Number(point?.lon), lat = Number(point?.lat);
      if (!Number.isFinite(lon) || !Number.isFinite(lat) ||
          Math.abs(lon) > 180 || Math.abs(lat) > 90) {
        throw new Error("Invalid coordinate for node " + nodeIds[i]);
      }
      lonE7[i] = Math.round(lon * 1e7);
      latE7[i] = Math.round(lat * 1e7);
    }

    for (const edge of raw.edges) {
      const from = nodeIndex.get(String(edge.from));
      const to = nodeIndex.get(String(edge.to));
      if (from === undefined || to === undefined) throw new Error("Edge endpoint missing");
      const km = Number(edge.km);
      if (!Number.isFinite(km) || km <= 0) throw new Error("Invalid edge length");
      degrees[from]++;
    }

    for (let i = 0; i < nodeCount; i++) offsets[i + 1] = offsets[i] + degrees[i];
    const cursor = offsets.slice(0, nodeCount);
    for (const edge of raw.edges) {
      const from = nodeIndex.get(String(edge.from));
      const to = nodeIndex.get(String(edge.to));
      const at = cursor[from]++;
      const km = Number(edge.km);
      const speed = Number(edge.speed);
      edgeTarget[at] = to;
      edgeLengthKm[at] = km;
      edgeSpeedKmh[at] = Number.isFinite(speed) && speed > 0 ? speed : 25;
      edgeWay[at] = internWay(edge.way_id);
      let flags = 0;
      if (edge.toll) flags |= FLAG_TOLL;
      if (edge.bridge && edge.bridge !== "no") flags |= FLAG_BRIDGE;
      if (edge.tunnel && edge.tunnel !== "no") flags |= FLAG_TUNNEL;
      edgeFlags[at] = flags;
    }

    const restrictionRows = [];
    for (const restriction of raw.turnRestrictions || []) {
      const via = nodeIndex.get(String(restriction.viaNode));
      if (via === undefined) continue;
      const fromWay = wayIndex.get(String(restriction.fromWay));
      const toWay = wayIndex.get(String(restriction.toWay));
      if (fromWay === undefined || toWay === undefined) continue;
      if (restriction.kind !== "no" && restriction.kind !== "only") continue;
      restrictionRows.push({
        via, fromWay, toWay, kind: restriction.kind === "only" ? 1 : 0,
        uTurn: /u_turn$/.test(String(restriction.restriction || ""))
      });
    }
    restrictionRows.sort((a, b) => a.via - b.via);
    const restrictedNodeIds = [];
    for (const row of restrictionRows) {
      if (restrictedNodeIds[restrictedNodeIds.length - 1] !== row.via) restrictedNodeIds.push(row.via);
    }
    const restrictionNodeIds = new Uint32Array(restrictedNodeIds);
    const restrictionOffsets = new Uint32Array(restrictedNodeIds.length + 1);
    let rowCursor = 0;
    for (let i = 0; i < restrictedNodeIds.length; i++) {
      restrictionOffsets[i] = rowCursor;
      while (rowCursor < restrictionRows.length && restrictionRows[rowCursor].via === restrictedNodeIds[i]) rowCursor++;
    }
    restrictionOffsets[restrictedNodeIds.length] = rowCursor;
    const restrictionCount = restrictionRows.length;
    const restrictionFromWay = new Uint32Array(restrictionCount);
    const restrictionToWay = new Uint32Array(restrictionCount);
    const restrictionKind = new Uint8Array(restrictionCount);
    const restrictionUTurn = new Uint8Array(restrictionCount);
    for (let i = 0; i < restrictionCount; i++) {
      const row = restrictionRows[i];
      restrictionFromWay[i] = row.fromWay;
      restrictionToWay[i] = row.toWay;
      restrictionKind[i] = row.kind;
      restrictionUTurn[i] = row.uTurn ? 1 : 0;
    }

    const graph = {
      nodeIds,
      nodeIndex,
      wayIds,
      lonE7,
      latE7,
      offsets,
      edgeTarget,
      edgeLengthKm,
      edgeSpeedKmh,
      edgeFlags,
      edgeWay,
      restrictionNodeIds,
      restrictionOffsets,
      restrictionFromWay,
      restrictionToWay,
      restrictionKind,
      restrictionUTurn,
      nodeCount,
      edgeCount,
      restrictionCount,
      region: raw.region || null
    };
    graph.byteLength = [
      lonE7, latE7, offsets, edgeTarget, edgeLengthKm, edgeSpeedKmh,
      edgeFlags, edgeWay, restrictionNodeIds, restrictionOffsets, restrictionFromWay,
      restrictionToWay, restrictionKind, restrictionUTurn
    ].reduce((sum, array) => sum + array.byteLength, 0);
    return graph;
  }

  function transitionAllowed(graph, viaNode, incomingWay, outgoingWay, outgoingTo, incomingFrom) {
    if (!incomingWay) return true;
    let lo = 0, hi = graph.restrictionNodeIds.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (graph.restrictionNodeIds[mid] < viaNode) lo = mid + 1;
      else hi = mid;
    }
    if (lo >= graph.restrictionNodeIds.length || graph.restrictionNodeIds[lo] !== viaNode) return true;
    let hasOnly = false, allowedOnly = true;
    for (let i = graph.restrictionOffsets[lo]; i < graph.restrictionOffsets[lo + 1]; i++) {
      if (graph.restrictionFromWay[i] !== incomingWay) continue;
      const toWay = graph.restrictionToWay[i];
      const sameWayUTurn = graph.restrictionUTurn[i] && incomingWay === toWay;
      const isUTurn = outgoingWay === toWay && outgoingTo === incomingFrom;
      if (graph.restrictionKind[i] === 0) {
        if (sameWayUTurn ? isUTurn : outgoingWay === toWay) return false;
      } else {
        hasOnly = true;
        // Every concurrently applicable only_* relation constrains the exit.
        // Their allowed-exit sets therefore combine by intersection, not union.
        allowedOnly = allowedOnly && (sameWayUTurn ? isUTurn : outgoingWay === toWay);
      }
    }
    return !hasOnly || allowedOnly;
  }

  class MinHeap {
    constructor() { this.values = []; }
    push(item) {
      const a = this.values;
      a.push(item);
      let i = a.length - 1;
      while (i > 0) {
        const p = (i - 1) >> 1;
        if (a[p].priority <= item.priority) break;
        a[i] = a[p];
        i = p;
      }
      a[i] = item;
    }
    pop() {
      const a = this.values;
      if (!a.length) return null;
      const top = a[0], last = a.pop();
      if (a.length) {
        let i = 0;
        while (true) {
          const left = i * 2 + 1, right = left + 1;
          if (left >= a.length) break;
          let child = left;
          if (right < a.length && a[right].priority < a[left].priority) child = right;
          if (a[child].priority >= last.priority) break;
          a[i] = a[child];
          i = child;
        }
        a[i] = last;
      }
      return top;
    }
    get size() { return this.values.length; }
  }

  function findPath(graph, startId, goalId, mode = "fastest", options = {}) {
    const start = graph.nodeIndex.get(String(startId));
    const goal = graph.nodeIndex.get(String(goalId));
    if (start === undefined || goal === undefined) return null;
    const keyOf = (node, way, from) => node + "|" + way + "|" + from;
    const open = new MinHeap();
    const g = new Map(), state = new Map(), came = new Map(), closed = new Set();
    const first = { node: start, incomingWay: 0, incomingFrom: -1 };
    const firstKey = keyOf(start, 0, -1);
    g.set(firstKey, 0);
    state.set(firstKey, first);
    open.push({ key: firstKey, priority: 0 });
    let visited = 0, goalKey = null;

    while (open.size) {
      const current = open.pop();
      if (closed.has(current.key)) continue;
      const currentState = state.get(current.key);
      const node = currentState.node;
      if (node === goal) { goalKey = current.key; break; }
      closed.add(current.key);
      visited++;

      for (let ei = graph.offsets[node]; ei < graph.offsets[node + 1]; ei++) {
        const flags = graph.edgeFlags[ei];
        if (options.avoidTolls && (flags & FLAG_TOLL)) continue;
        const to = graph.edgeTarget[ei], way = graph.edgeWay[ei];
        if (!transitionAllowed(graph, node, currentState.incomingWay, way, to, currentState.incomingFrom)) continue;
        const km = graph.edgeLengthKm[ei], speed = graph.edgeSpeedKmh[ei];
        const cost = mode === "shortest" ? km : km / Math.max(5, speed) * 60;
        const nextKey = keyOf(to, way, node);
        const candidate = g.get(current.key) + cost;
        if (candidate < (g.get(nextKey) ?? Infinity)) {
          state.set(nextKey, { node: to, incomingWay: way, incomingFrom: node });
          came.set(nextKey, { previous: current.key, edge: ei });
          g.set(nextKey, candidate);
          open.push({ key: nextKey, priority: candidate });
        }
      }
    }

    if (!goalKey) return null;
    const path = [goalId], edgePath = [];
    let key = goalKey;
    while (came.has(key)) {
      const step = came.get(key);
      edgePath.unshift(step.edge);
      const previous = state.get(step.previous);
      path.unshift(graph.nodeIds[previous.node]);
      key = step.previous;
    }
    const km = edgePath.reduce((sum, edge) => sum + graph.edgeLengthKm[edge], 0);
    const minutes = edgePath.reduce((sum, edge) =>
      sum + graph.edgeLengthKm[edge] / Math.max(5, graph.edgeSpeedKmh[edge]) * 60, 0);
    return { path, edgePath, km, minutes, cost: g.get(goalKey), visited };
  }

  function sourceNodeForEdge(graph, edgeIndex) {
    let lo = 0, hi = graph.nodeCount;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (graph.offsets[mid + 1] <= edgeIndex) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }

  class TypedMinHeap {
    constructor(initialCapacity = 1024) {
      this.states = new Uint32Array(initialCapacity);
      this.priorities = new Float64Array(initialCapacity);
      this.size = 0;
      this.lastPriority = Infinity;
    }
    grow() {
      const next = this.states.length * 2;
      const states = new Uint32Array(next);
      const priorities = new Float64Array(next);
      states.set(this.states);
      priorities.set(this.priorities);
      this.states = states;
      this.priorities = priorities;
    }
    push(state, priority) {
      if (this.size === this.states.length) this.grow();
      let i = this.size++;
      while (i > 0) {
        const parent = (i - 1) >> 1;
        if (this.priorities[parent] <= priority) break;
        this.states[i] = this.states[parent];
        this.priorities[i] = this.priorities[parent];
        i = parent;
      }
      this.states[i] = state;
      this.priorities[i] = priority;
    }
    pop() {
      if (!this.size) return -1;
      const rootState = this.states[0];
      this.lastPriority = this.priorities[0];
      const lastIndex = --this.size;
      const lastState = this.states[lastIndex];
      const lastPriority = this.priorities[lastIndex];
      if (lastIndex) {
        let i = 0;
        while (true) {
          const left = i * 2 + 1, right = left + 1;
          let child = i;
          if (left < lastIndex && this.priorities[left] < (child === i ? lastPriority : this.priorities[child])) child = left;
          if (right < lastIndex && this.priorities[right] < (child === i ? lastPriority : this.priorities[child])) child = right;
          if (child === i) break;
          this.states[i] = this.states[child];
          this.priorities[i] = this.priorities[child];
          i = child;
        }
        this.states[i] = lastState;
        this.priorities[i] = lastPriority;
      }
      return rootState;
    }
    get byteLength() {
      return this.states.byteLength + this.priorities.byteLength;
    }
  }

  function testHeapInvariant() {
    const h = new TypedMinHeap(2);
    const input = [
      [100, 9], [101, 4], [102, 7], [103, 1], [104, 3],
      [105, 2], [106, 8], [107, 5], [108, 6], [109, 0]
    ];
    for (const [state, priority] of input) h.push(state, priority);
    const actual = [];
    while (h.size) actual.push(h.pop());
    return actual;
  }

  function findPathTypedDijkstra(graph, startId, goalId, mode = "fastest", options = {}) {
    if (mode !== "fastest" && mode !== "shortest") throw new TypeError("mode must be fastest or shortest");
    const resolveNode = value => {
      if (graph.nodeIndex && typeof graph.nodeIndex.get === "function") {
        return graph.nodeIndex.get(String(value));
      }
      const dense = typeof value === "number" ? value : Number(value);
      return Number.isInteger(dense) && dense >= 0 && dense < graph.nodeCount ? dense : undefined;
    };
    const start = resolveNode(startId);
    const goal = resolveNode(goalId);
    if (start === undefined || goal === undefined) return null;

    const startState = graph.edgeCount;
    const stateCount = graph.edgeCount + 1;
    const requestedBudget = options.maxVisitedStates ?? stateCount;
    if (!Number.isSafeInteger(requestedBudget) || requestedBudget < 1) {
      throw new RangeError("maxVisitedStates must be a positive safe integer");
    }
    const maxVisitedStates = Math.min(requestedBudget, stateCount);
    const gScore = new Float64Array(stateCount);
    gScore.fill(Infinity);
    const parentState = new Int32Array(stateCount);
    parentState.fill(-1);
    const heap = new TypedMinHeap();
    // Zero heuristic: this is Dijkstra with compact edge-index states.
    gScore[startState] = 0;
    heap.push(startState, 0);
    let visited = 0, goalState = -1;

    while (heap.size) {
      const state = heap.pop();
      const node = state === startState ? start : graph.edgeTarget[state];
      const expectedPriority = gScore[state];
      // Ignore stale heap entries and accept an already-optimal goal before
      // enforcing the expansion budget. The budget counts expanded states,
      // not heap pops.
      if (heap.lastPriority > expectedPriority + 1e-8) continue;
      if (node === goal) {
        goalState = state;
        break;
      }
      if (visited >= maxVisitedStates) {
        return {
          path: null, edgePath: null, km: null, minutes: null, cost: null,
          visited, searchBudgetExceeded: true,
          searchWorkspaceBytes: gScore.byteLength + parentState.byteLength + heap.byteLength
        };
      }
      visited++;

      const incomingWay = state === startState ? 0 : graph.edgeWay[state];
      let incomingFrom = -1;
      if (state !== startState && incomingWay) {
        const restrictedIndex = findRestrictedNodeIndex(graph, node);
        if (restrictedIndex >= 0) {
          const begin = graph.restrictionOffsets[restrictedIndex];
          const end = graph.restrictionOffsets[restrictedIndex + 1];
          for (let ri = begin; ri < end; ri++) {
            if (graph.restrictionFromWay[ri] === incomingWay &&
                graph.restrictionToWay[ri] === incomingWay &&
                graph.restrictionUTurn[ri]) {
              incomingFrom = sourceNodeForEdge(graph, state);
              break;
            }
          }
        }
      }

      for (let ei = graph.offsets[node]; ei < graph.offsets[node + 1]; ei++) {
        if (options.avoidTolls && (graph.edgeFlags[ei] & FLAG_TOLL)) continue;
        const nextNode = graph.edgeTarget[ei];
        const nextWay = graph.edgeWay[ei];
        if (!transitionAllowed(graph, node, incomingWay, nextWay, nextNode, incomingFrom)) continue;
        const km = graph.edgeLengthKm[ei];
        const speed = graph.edgeSpeedKmh[ei];
        const edgeCost = mode === "shortest" ? km : km / Math.max(5, speed) * 60;
        const candidate = gScore[state] + edgeCost;
        if (candidate + 1e-10 < gScore[ei]) {
          gScore[ei] = candidate;
          parentState[ei] = state;
          heap.push(ei, candidate);
        }
      }
    }

    if (goalState < 0) return null;
    const edgePath = [];
    let state = goalState;
    while (state !== startState && state >= 0) {
      edgePath.push(state);
      state = parentState[state];
    }
    if (state !== startState) throw new Error("Typed-state Dijkstra parent chain is corrupt");
    edgePath.reverse();
    const path = [graph.nodeIds ? graph.nodeIds[start] : start];
    for (const edge of edgePath) {
      const targetNode = graph.edgeTarget[edge];
      path.push(graph.nodeIds ? graph.nodeIds[targetNode] : targetNode);
    }
    const km = edgePath.reduce((sum, edge) => sum + graph.edgeLengthKm[edge], 0);
    const minutes = edgePath.reduce((sum, edge) =>
      sum + graph.edgeLengthKm[edge] / Math.max(5, graph.edgeSpeedKmh[edge]) * 60, 0);
    return {
      path, edgePath, km, minutes,
      cost: gScore[goalState],
      visited,
      searchBudgetExceeded: false,
      searchWorkspaceBytes: gScore.byteLength + parentState.byteLength + heap.byteLength
    };
  }

  function denseDistanceKm(graph, from, to) {
    const p1 = (graph.latE7[from] / 1e7) * Math.PI / 180;
    const p2 = (graph.latE7[to] / 1e7) * Math.PI / 180;
    const dp = ((graph.latE7[to] - graph.latE7[from]) / 1e7) * Math.PI / 180;
    const dl = ((graph.lonE7[to] - graph.lonE7[from]) / 1e7) * Math.PI / 180;
    const x = Math.sin(dp / 2) ** 2 +
      Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
    return 2 * 6371.0088 * Math.asin(Math.sqrt(Math.max(0, Math.min(1, x))));
  }

  function getAdmissibleHeuristicBounds(graph) {
    if (graph.heuristicBounds instanceof Float64Array && graph.heuristicBounds.length === 2) {
      return graph.heuristicBounds;
    }
    if (graph._computedHeuristicBounds) return graph._computedHeuristicBounds;
    let minLengthRatio = Infinity, maxEffectiveSpeedKmh = 0;
    for (let from = 0; from < graph.nodeCount; from++) {
      for (let edge = graph.offsets[from]; edge < graph.offsets[from + 1]; edge++) {
        const to = graph.edgeTarget[edge];
        const geoKm = denseDistanceKm(graph, from, to);
        if (!(geoKm > 0)) continue;
        // These values are read back from the Float32 payload arrays, not from
        // the unquantized source JSON, so the bounds cover the actual costs.
        const lengthKm = graph.edgeLengthKm[edge];
        const speedKmh = graph.edgeSpeedKmh[edge];
        minLengthRatio = Math.min(minLengthRatio, lengthKm / geoKm);
        // Match the legacy router's Math.max(5, edge.speed) cost floor.
        maxEffectiveSpeedKmh = Math.max(
          maxEffectiveSpeedKmh, geoKm * Math.max(5, speedKmh) / lengthKm
        );
      }
    }
    if (!Number.isFinite(minLengthRatio)) minLengthRatio = 0;
    const bounds = new Float64Array([
      Math.max(0, minLengthRatio * (1 - 1e-6)),
      maxEffectiveSpeedKmh > 0 ? maxEffectiveSpeedKmh * (1 + 1e-6) : 0
    ]);
    graph._computedHeuristicBounds = bounds;
    return bounds;
  }

  function legacyJsonTransitionAllowed(graph, viaNode, incomingWay, outgoingWay, outgoingTo, incomingFrom) {
    if (!incomingWay) return true;
    const index = findRestrictedNodeIndex(graph, viaNode);
    if (index < 0) return true;
    const onlyRules = [];
    for (let row = graph.restrictionOffsets[index]; row < graph.restrictionOffsets[index + 1]; row++) {
      if (graph.restrictionFromWay[row] !== incomingWay) continue;
      const toWay = graph.restrictionToWay[row];
      const sameWayUTurn = !!graph.restrictionUTurn[row] && incomingWay === toWay;
      const isUTurn = outgoingWay === toWay && outgoingTo === incomingFrom;
      if (graph.restrictionKind[row] === 0) {
        if (sameWayUTurn ? isUTurn : outgoingWay === toWay) return false;
      } else {
        // Compatibility mode mirrors the existing V1.6.1 JSON router exactly:
        // simultaneous only_* targets use the legacy union/any-match behavior.
        onlyRules.push(sameWayUTurn ? isUTurn : outgoingWay === toWay);
      }
    }
    return onlyRules.length === 0 || onlyRules.some(Boolean);
  }

  function getSearchStateIndex(graph) {
    if (graph._searchStateIndex) return graph._searchStateIndex;
    const isRestricted = new Uint8Array(graph.nodeCount);
    for (const node of graph.restrictionNodeIds) isRestricted[node] = 1;

    const edgeToArrivalState = new Int32Array(graph.edgeCount);
    edgeToArrivalState.fill(-1);
    const arrivalRepresentatives = [];
    const arrivalStateByKey = new Map();
    for (let edge = 0; edge < graph.edgeCount; edge++) {
      const node = graph.edgeTarget[edge], incomingWay = graph.edgeWay[edge];
      if (!isRestricted[node] || !incomingWay) continue;
      const incomingFrom = sourceNodeForEdge(graph, edge);
      const key = node + ":" + incomingWay + ":" + incomingFrom;
      let state = arrivalStateByKey.get(key);
      if (state === undefined) {
        state = graph.nodeCount + arrivalRepresentatives.length;
        arrivalStateByKey.set(key, state);
        arrivalRepresentatives.push(edge);
      }
      edgeToArrivalState[edge] = state;
    }
    const arrivalEdges = new Uint32Array(arrivalRepresentatives);
    const stateCount = graph.nodeCount + arrivalEdges.length;
    if (!Number.isSafeInteger(stateCount) || stateCount < 1 || stateCount > 0x7fffffff) {
      throw new RangeError("CSR augmented state count exceeds supported typed-array limits");
    }
    const index = Object.freeze({ edgeToArrivalState, arrivalEdges, stateCount });
    // This is an immutable graph-derived index reused by every route query.
    graph._searchStateIndex = index;
    return index;
  }

  function findPathTypedAStar(graph, startId, goalId, mode = "fastest", options = {}) {
    if (mode !== "fastest" && mode !== "shortest") {
      throw new TypeError("mode must be fastest or shortest");
    }
    const resolveNode = value => {
      if (graph.nodeIndex && typeof graph.nodeIndex.get === "function") {
        return graph.nodeIndex.get(String(value));
      }
      const dense = typeof value === "number" ? value : Number(value);
      return Number.isInteger(dense) && dense >= 0 && dense < graph.nodeCount ? dense : undefined;
    };
    const start = resolveNode(startId), goal = resolveNode(goalId);
    if (start === undefined || goal === undefined) return null;

    // Unrestricted nodes have one state. Restricted-node arrival states are
    // keyed by (node,incomingWay,incomingFrom), and the graph-derived mapping
    // is constructed once and reused across route calculations.
    const searchIndex = getSearchStateIndex(graph);
    const { edgeToArrivalState, arrivalEdges, stateCount } = searchIndex;

    const requestedBudget = options.maxVisitedStates ?? stateCount;
    if (!Number.isSafeInteger(requestedBudget) || requestedBudget < 1) {
      throw new RangeError("maxVisitedStates must be a positive safe integer");
    }
    const maxVisitedStates = Math.min(requestedBudget, stateCount);
    const gScore = new Float64Array(stateCount);
    gScore.fill(Infinity);
    const parentState = new Int32Array(stateCount);
    const parentEdge = new Int32Array(stateCount);
    parentState.fill(-1);
    parentEdge.fill(-1);
    const closed = new Uint8Array(stateCount);
    const heap = new TypedMinHeap();
    const bounds = getAdmissibleHeuristicBounds(graph);

    const nodeOfState = state => state < graph.nodeCount
      ? state : graph.edgeTarget[arrivalEdges[state - graph.nodeCount]];
    const incomingEdgeOfState = state => state < graph.nodeCount
      ? -1 : arrivalEdges[state - graph.nodeCount];
    const heuristic = node => {
      const straightLineKm = denseDistanceKm(graph, node, goal);
      if (mode === "shortest") return straightLineKm * bounds[0];
      return bounds[1] > 0 ? straightLineKm / bounds[1] * 60 : 0;
    };

    const startState = start;
    gScore[startState] = 0;
    heap.push(startState, heuristic(start));
    let visited = 0, goalState = -1;

    while (heap.size) {
      const state = heap.pop();
      const node = nodeOfState(state);
      const expected = gScore[state] + heuristic(node);
      if (heap.lastPriority > expected + 1e-9) continue;
      if (closed[state]) continue;
      if (node === goal) {
        goalState = state;
        break;
      }
      if (visited >= maxVisitedStates) {
        return {
          path: null, edgePath: null, km: null, minutes: null, cost: null,
          visited, searchBudgetExceeded: true,
          stateCount, restrictedArrivalStateCount: arrivalEdges.length,
          searchWorkspaceBytes: gScore.byteLength + parentState.byteLength +
            parentEdge.byteLength + closed.byteLength + heap.byteLength,
          searchIndexBytes: edgeToArrivalState.byteLength + arrivalEdges.byteLength
        };
      }
      visited++;
      closed[state] = 1;

      const incomingEdge = incomingEdgeOfState(state);
      let incomingWay = 0, incomingFrom = -1;
      if (incomingEdge >= 0) {
        incomingWay = graph.edgeWay[incomingEdge];
        if (incomingWay) incomingFrom = sourceNodeForEdge(graph, incomingEdge);
      }

      for (let edge = graph.offsets[node]; edge < graph.offsets[node + 1]; edge++) {
        const flags = graph.edgeFlags[edge];
        if (options.avoidTolls && (flags & FLAG_TOLL)) continue;
        const to = graph.edgeTarget[edge], outgoingWay = graph.edgeWay[edge];
        if (!legacyJsonTransitionAllowed(
          graph, node, incomingWay, outgoingWay, to, incomingFrom
        )) continue;
        const augmentedState = edgeToArrivalState[edge];
        const nextState = augmentedState >= 0 ? augmentedState : to;
        const lengthKm = graph.edgeLengthKm[edge], speedKmh = graph.edgeSpeedKmh[edge];
        const edgeCost = mode === "shortest"
          ? lengthKm : lengthKm / Math.max(5, speedKmh) * 60;
        const candidate = gScore[state] + edgeCost;
        if (candidate + 1e-10 < gScore[nextState]) {
          gScore[nextState] = candidate;
          parentState[nextState] = state;
          parentEdge[nextState] = edge;
          closed[nextState] = 0;
          heap.push(nextState, candidate + heuristic(to));
        }
      }
    }

    if (goalState < 0) return null;
    const edgePath = [];
    let state = goalState;
    while (state !== startState) {
      const edge = parentEdge[state], previous = parentState[state];
      if (edge < 0 || previous < 0) throw new Error("Typed-state A* parent chain is corrupt");
      edgePath.push(edge);
      state = previous;
    }
    edgePath.reverse();
    const path = [graph.nodeIds ? graph.nodeIds[start] : start];
    let km = 0, minutes = 0;
    for (const edge of edgePath) {
      const to = graph.edgeTarget[edge];
      path.push(graph.nodeIds ? graph.nodeIds[to] : to);
      const edgeKm = graph.edgeLengthKm[edge], edgeSpeed = graph.edgeSpeedKmh[edge];
      km += edgeKm;
      minutes += edgeKm / Math.max(5, edgeSpeed) * 60;
    }
    return {
      path, edgePath, km, minutes, cost: gScore[goalState], visited,
      searchBudgetExceeded: false,
      stateCount, restrictedArrivalStateCount: arrivalEdges.length,
      heuristicBounds: Array.from(bounds),
      searchWorkspaceBytes: gScore.byteLength + parentState.byteLength +
        parentEdge.byteLength + closed.byteLength + heap.byteLength,
      searchIndexBytes: edgeToArrivalState.byteLength + arrivalEdges.byteLength
    };
  }

  function detectPayloadFormat(input) {
    let bytes;
    if (input instanceof ArrayBuffer) {
      bytes = new Uint8Array(input, 0, Math.min(input.byteLength, 8));
    } else if (ArrayBuffer.isView(input)) {
      bytes = new Uint8Array(input.buffer, input.byteOffset, Math.min(input.byteLength, 8));
    } else if (typeof input === "string") {
      const trimmed = input.trimStart();
      if (trimmed.startsWith("{") || trimmed.startsWith("[")) return "json";
      return "unknown";
    } else {
      return "unknown";
    }
    if (bytes.length >= 8 && String.fromCharCode(...bytes.subarray(0, 8)) === "NAVICSR1") {
      return "navicsr1";
    }
    if (bytes.length >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b) {
      return "gzip-json";
    }
    let index = 0;
    while (index < bytes.length && (bytes[index] === 0x20 || bytes[index] === 0x09 ||
      bytes[index] === 0x0a || bytes[index] === 0x0d)) index++;
    return bytes[index] === 0x7b || bytes[index] === 0x5b ? "json" : "unknown";
  }

  async function loadBlobPayload(blob) {
    if (!blob || typeof blob.slice !== "function" || typeof blob.arrayBuffer !== "function") {
      throw new TypeError("A Blob-like offline graph asset is required");
    }
    const header = new Uint8Array(await blob.slice(0, 8).arrayBuffer());
    const format = detectPayloadFormat(header);
    if (format === "navicsr1") {
      const graph = loadBinary(await blob.arrayBuffer());
      return { format, graph, schemaVersion: 3 };
    }
    let text;
    if (format === "gzip-json") {
      if (typeof DecompressionStream !== "function" || typeof Response !== "function") {
        throw new Error("Gzip JSON decompression is not supported in this runtime");
      }
      const stream = blob.stream().pipeThrough(new DecompressionStream("gzip"));
      text = await new Response(stream).text();
    } else if (format === "json") {
      text = await blob.text();
    } else {
      throw new Error("Unsupported offline graph payload magic");
    }
    const payload = JSON.parse(text);
    if (!payload || payload.schemaVersion !== 3 || !payload.nodes || !Array.isArray(payload.edges)) {
      throw new Error("Unsupported JSON routing schema; schemaVersion 3 is required");
    }
    return { format: format === "gzip-json" ? "json-v3-gzip" : "json-v3", payload, schemaVersion: 3 };
  }

  const BINARY_SECTION_SPECS_V1 = [
    ["lonE7", Int32Array, count => count.nodeCount],
    ["latE7", Int32Array, count => count.nodeCount],
    ["offsets", Uint32Array, count => count.nodeCount + 1],
    ["edgeTarget", Uint32Array, count => count.edgeCount],
    ["edgeLengthKm", Float32Array, count => count.edgeCount],
    ["edgeSpeedKmh", Float32Array, count => count.edgeCount],
    ["edgeFlags", Uint16Array, count => count.edgeCount],
    ["edgeWay", Uint32Array, count => count.edgeCount],
    ["restrictionNodeIds", Uint32Array, count => count.restrictedNodeCount],
    ["restrictionOffsets", Uint32Array, count => count.restrictedNodeCount + 1],
    ["restrictionFromWay", Uint32Array, count => count.restrictionCount],
    ["restrictionToWay", Uint32Array, count => count.restrictionCount],
    ["restrictionKind", Uint8Array, count => count.restrictionCount],
    ["restrictionUTurn", Uint8Array, count => count.restrictionCount]
  ];
  const BINARY_SECTION_SPECS_V11 = [
    ...BINARY_SECTION_SPECS_V1,
    ["wayOsmId", BigUint64Array, count => count.wayCount],
    ["wayNameStringIndex", Uint32Array, count => count.wayCount],
    ["wayHighwayStringIndex", Uint32Array, count => count.wayCount],
    ["wayBridgeStringIndex", Uint32Array, count => count.wayCount],
    ["wayTunnelStringIndex", Uint32Array, count => count.wayCount],
    ["wayLayer", Int16Array, count => count.wayCount],
    ["wayToll", Uint8Array, count => count.wayCount],
    ["wayOneway", Uint8Array, count => count.wayCount],
    ["stringTableOffsets", Uint32Array, (_count, bytes) => bytes / 4],
    ["stringTableUtf8", Uint8Array, (_count, bytes) => bytes],
    ["spatialCellX", Int32Array, (_count, bytes) => bytes / 4],
    ["spatialCellY", Int32Array, (_count, bytes) => bytes / 4],
    ["spatialCellOffsets", Uint32Array, (count, bytes) => bytes / 4],
    ["spatialEdgeIds", Uint32Array, (_count, bytes) => bytes / 4],
    ["heuristicBounds", Float64Array, (_count, bytes) => bytes / 8]
  ];

  function loadBinary(input) {
    if (!(input instanceof ArrayBuffer) && !ArrayBuffer.isView(input)) {
      throw new TypeError("CSR binary input must be an ArrayBuffer or typed-array view");
    }
    // Typed-array views may start at a non-zero offset in a larger backing
    // buffer. Align a copy of the *view bytes* rather than testing the backing
    // buffer offset (which may be non-zero even when the view's own data is
    // already safe to read through DataView).
    const sourceBytes = input instanceof ArrayBuffer
      ? new Uint8Array(input)
      : new Uint8Array(input.buffer, input.byteOffset, input.byteLength);
    // Response.arrayBuffer() is zero-offset and 8-byte aligned: keep it
    // zero-copy so typed-array views share the original binary allocation.
    // Only copy unusual unaligned subviews supplied by callers.
    const bytes = sourceBytes.byteOffset % 8 === 0 ? sourceBytes : Uint8Array.from(sourceBytes);
    if (bytes.byteLength < 296) throw new Error("CSR binary is shorter than the NAVICSR1 header");

    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const magic = String.fromCharCode(...bytes.subarray(0, 8));
    if (magic !== "NAVICSR1") throw new Error("Invalid CSR binary magic");
    const major = view.getUint16(8, true);
    const minor = view.getUint16(10, true);
    if (major !== 1 || (minor !== 0 && minor !== 1)) throw new Error("Unsupported CSR binary version " + major + "." + minor);
    const sectionSpecs = minor === 0 ? BINARY_SECTION_SPECS_V1 : BINARY_SECTION_SPECS_V11;

    const headerBytes = view.getUint32(12, true);
    const flags = view.getUint32(16, true);
    const counts = {
      nodeCount: view.getUint32(20, true),
      edgeCount: view.getUint32(24, true),
      restrictedNodeCount: view.getUint32(28, true),
      restrictionCount: view.getUint32(32, true),
      wayCount: view.getUint32(36, true),
      sectionCount: view.getUint32(40, true)
    };
    const totalBytes = Number(view.getBigUint64(44, true));
    const coordinateScale = view.getUint32(52, true);
    const lengthUnit = view.getUint32(56, true);
    const checksumAlgorithm = view.getUint32(60, true);
    const reserved = view.getUint32(64, true);
    const expectedHeaderMin = 68 + sectionSpecs.length * 16;

    if (counts.sectionCount !== sectionSpecs.length) throw new Error("Unexpected CSR section count");
    // Each minor version has one exact section descriptor layout; unknown
    // sections are never skipped or misinterpreted.
    const expectedHeaderBytes = (expectedHeaderMin + 7) & ~7;
    if (headerBytes !== expectedHeaderBytes || headerBytes % 8 !== 0 ||
        headerBytes > bytes.byteLength) {
      throw new Error("Invalid CSR header size");
    }
    if (flags !== 0 || reserved !== 0) throw new Error("Unknown CSR header flags or reserved bits");
    if (totalBytes !== bytes.byteLength) throw new Error("CSR declared file size does not match input size");
    if (counts.nodeCount > 0x7fffffff || counts.edgeCount > 0x7fffffff ||
        counts.restrictedNodeCount > counts.nodeCount || counts.restrictionCount > counts.edgeCount * 2 ||
        counts.wayCount < 1 || counts.restrictedNodeCount > counts.restrictionCount) {
      throw new Error("CSR header counts are inconsistent or exceed supported limits");
    }
    if (coordinateScale !== 10000000 || lengthUnit !== 1 || checksumAlgorithm !== 1) {
      throw new Error("Unsupported CSR coordinate, length or checksum encoding");
    }
    if (!counts.nodeCount || !counts.edgeCount || !counts.wayCount) {
      throw new Error("CSR graph counts must be nonzero");
    }

    const graph = {
      ...counts,
      majorVersion: major,
      minorVersion: minor,
      headerBytes,
      totalBytes,
      coordinateScale,
      lengthUnit,
      checksumAlgorithm,
      formatVersion: major + "." + minor
    };
    let previousEnd = headerBytes;
    let arrayBytes = 0;
    for (let i = 0; i < sectionSpecs.length; i++) {
      const descriptorOffset = 68 + i * 16;
      const sectionOffsetBig = view.getBigUint64(descriptorOffset, true);
      const sectionBytesBig = view.getBigUint64(descriptorOffset + 8, true);
      if (sectionOffsetBig > BigInt(Number.MAX_SAFE_INTEGER) ||
          sectionBytesBig > BigInt(Number.MAX_SAFE_INTEGER)) {
        throw new Error("CSR section exceeds JavaScript safe integer range");
      }
      const sectionOffset = Number(sectionOffsetBig);
      const sectionBytes = Number(sectionBytesBig);
      const [name, Constructor, countFor] = sectionSpecs[i];
      if (sectionBytes % Constructor.BYTES_PER_ELEMENT !== 0) {
        throw new Error("CSR section byte length is not aligned: " + name);
      }
      const elementCount = countFor(counts, sectionBytes);
      const expectedBytes = elementCount * Constructor.BYTES_PER_ELEMENT;
      if (sectionOffset % 8 !== 0 || sectionOffset < previousEnd ||
          sectionBytes !== expectedBytes || sectionOffset + sectionBytes > totalBytes) {
        throw new Error("Invalid CSR section bounds or byte length: " + name);
      }
      graph[name] = new Constructor(bytes.buffer, bytes.byteOffset + sectionOffset, elementCount);
      previousEnd = sectionOffset + sectionBytes;
      arrayBytes += sectionBytes;
    }
    // The last descriptor must account for the complete file; otherwise a
    // truncated or appended payload could pass the individual range checks.
    if (previousEnd !== totalBytes) throw new Error("CSR sections do not cover the declared file size");
    graph.byteLength = arrayBytes;
    validateBinaryGraph(graph);
    return graph;
  }

  function validateBinaryGraph(graph) {
    if (!graph || !graph.offsets || !graph.edgeTarget ||
        !graph.lonE7 || !graph.latE7 || !graph.edgeLengthKm || !graph.edgeSpeedKmh ||
        !graph.edgeFlags || !graph.edgeWay || !graph.restrictionNodeIds ||
        !graph.restrictionOffsets || !graph.restrictionFromWay || !graph.restrictionToWay ||
        !graph.restrictionKind || !graph.restrictionUTurn) {
      throw new TypeError("Invalid loaded CSR graph");
    }
    const typedChecks = [
      [graph.lonE7, Int32Array, graph.nodeCount],
      [graph.latE7, Int32Array, graph.nodeCount],
      [graph.offsets, Uint32Array, graph.nodeCount + 1],
      [graph.edgeTarget, Uint32Array, graph.edgeCount],
      [graph.edgeLengthKm, Float32Array, graph.edgeCount],
      [graph.edgeSpeedKmh, Float32Array, graph.edgeCount],
      [graph.edgeFlags, Uint16Array, graph.edgeCount],
      [graph.edgeWay, Uint32Array, graph.edgeCount],
      [graph.restrictionNodeIds, Uint32Array, graph.restrictedNodeCount],
      [graph.restrictionOffsets, Uint32Array, graph.restrictedNodeCount + 1],
      [graph.restrictionFromWay, Uint32Array, graph.restrictionCount],
      [graph.restrictionToWay, Uint32Array, graph.restrictionCount],
      [graph.restrictionKind, Uint8Array, graph.restrictionCount],
      [graph.restrictionUTurn, Uint8Array, graph.restrictionCount]
    ];
    if (graph.minorVersion >= 1) {
      const extendedChecks = [
        [graph.wayOsmId, BigUint64Array, graph.wayCount],
        [graph.wayNameStringIndex, Uint32Array, graph.wayCount],
        [graph.wayHighwayStringIndex, Uint32Array, graph.wayCount],
        [graph.wayBridgeStringIndex, Uint32Array, graph.wayCount],
        [graph.wayTunnelStringIndex, Uint32Array, graph.wayCount],
        [graph.wayLayer, Int16Array, graph.wayCount],
        [graph.wayToll, Uint8Array, graph.wayCount],
        [graph.wayOneway, Uint8Array, graph.wayCount],
        [graph.stringTableOffsets, Uint32Array, graph.stringTableOffsets?.length],
        [graph.stringTableUtf8, Uint8Array, graph.stringTableUtf8?.length],
        [graph.spatialCellX, Int32Array, graph.spatialCellX?.length],
        [graph.spatialCellY, Int32Array, graph.spatialCellY?.length],
        [graph.spatialCellOffsets, Uint32Array, graph.spatialCellX?.length + 1],
        [graph.spatialEdgeIds, Uint32Array, graph.spatialEdgeIds?.length],
        [graph.heuristicBounds, Float64Array, 2]
      ];
      for (const [array, Constructor, expectedLength] of extendedChecks) {
        if (!(array instanceof Constructor) || !Number.isInteger(expectedLength) || array.length !== expectedLength) {
          throw new Error("CSR extended array type or length mismatch");
        }
      }
      if (graph.wayOsmId[0] !== 0n || graph.stringTableOffsets[0] !== 0 ||
          graph.stringTableOffsets[graph.stringTableOffsets.length - 1] !== graph.stringTableUtf8.length) {
        throw new Error("CSR way or string table offsets have invalid endpoints");
      }
      for (let i = 1; i < graph.stringTableOffsets.length; i++) {
        if (graph.stringTableOffsets[i] < graph.stringTableOffsets[i - 1] ||
            graph.stringTableOffsets[i] > graph.stringTableUtf8.length) {
          throw new Error("CSR string table offsets are not monotonic");
        }
      }
      const stringCount = graph.stringTableOffsets.length - 1;
      for (let i = 0; i < graph.wayCount; i++) {
        if (i > 0 && graph.wayOsmId[i] === 0n) throw new Error("CSR way OSM ID is invalid");
        if (graph.wayNameStringIndex[i] >= stringCount ||
            graph.wayHighwayStringIndex[i] >= stringCount ||
            graph.wayBridgeStringIndex[i] >= stringCount ||
            graph.wayTunnelStringIndex[i] >= stringCount ||
            graph.wayToll[i] > 1 || graph.wayOneway[i] > 1) {
          throw new Error("CSR way metadata index or flag is invalid");
        }
      }
      if (graph.spatialCellOffsets[0] !== 0 ||
          graph.spatialCellOffsets[graph.spatialCellX.length] !== graph.spatialEdgeIds.length) {
        throw new Error("CSR spatial offsets have invalid endpoints");
      }
      for (let i = 1; i < graph.spatialCellOffsets.length; i++) {
        if (graph.spatialCellOffsets[i] < graph.spatialCellOffsets[i - 1] ||
            graph.spatialCellOffsets[i] > graph.spatialEdgeIds.length) {
          throw new Error("CSR spatial offsets are not monotonic");
        }
      }
      for (let i = 0; i < graph.spatialCellX.length; i++) {
        if (i && (graph.spatialCellX[i] < graph.spatialCellX[i - 1] ||
            (graph.spatialCellX[i] === graph.spatialCellX[i - 1] &&
             graph.spatialCellY[i] <= graph.spatialCellY[i - 1]))) {
          throw new Error("CSR spatial cells are not uniquely sorted");
        }
      }
      for (const edgeId of graph.spatialEdgeIds) {
        if (edgeId >= graph.edgeCount) throw new Error("CSR spatial edge index is outside edge range");
      }
      if (!Number.isFinite(graph.heuristicBounds[0]) || graph.heuristicBounds[0] < 0 ||
          !Number.isFinite(graph.heuristicBounds[1]) || graph.heuristicBounds[1] < 0) {
        throw new Error("CSR heuristic bounds are invalid");
      }
    }
    for (const [array, Constructor, expectedLength] of typedChecks) {
      if (!(array instanceof Constructor) || array.length !== expectedLength) {
        throw new Error("CSR array type or length mismatch");
      }
    }
    if (graph.offsets.length !== graph.nodeCount + 1 || graph.offsets[0] !== 0 ||
        graph.offsets[graph.nodeCount] !== graph.edgeCount) {
      throw new Error("CSR node edge offsets have invalid endpoints");
    }
    for (let i = 1; i < graph.offsets.length; i++) {
      if (graph.offsets[i] < graph.offsets[i - 1] ||
          graph.offsets[i] > graph.edgeCount) throw new Error("CSR node offsets are not monotonic or exceed edge count");
    }
    for (let i = 0; i < graph.nodeCount; i++) {
      if (Math.abs(graph.lonE7[i]) > 1800000000 || Math.abs(graph.latE7[i]) > 900000000) {
        throw new Error("CSR node coordinate is outside geographic range");
      }
    }
    for (let i = 0; i < graph.edgeCount; i++) {
      if (graph.edgeTarget[i] >= graph.nodeCount) throw new Error("CSR edge target is outside node range");
      if (!Number.isFinite(graph.edgeLengthKm[i]) || graph.edgeLengthKm[i] <= 0) {
        throw new Error("CSR edge length is not finite and positive");
      }
      if (!Number.isFinite(graph.edgeSpeedKmh[i]) || graph.edgeSpeedKmh[i] <= 0) {
        throw new Error("CSR edge speed is not finite and positive");
      }
      if (graph.edgeWay[i] >= graph.wayCount) throw new Error("CSR edge way index is outside way range");
    }
    if (graph.restrictionOffsets.length !== graph.restrictedNodeCount + 1 ||
        graph.restrictionOffsets[0] !== 0 ||
        graph.restrictionOffsets[graph.restrictedNodeCount] !== graph.restrictionCount) {
      throw new Error("CSR restriction offsets have invalid endpoints");
    }
    for (let i = 1; i < graph.restrictionOffsets.length; i++) {
      if (graph.restrictionOffsets[i] < graph.restrictionOffsets[i - 1] ||
          graph.restrictionOffsets[i] > graph.restrictionCount) {
        throw new Error("CSR restriction offsets are not monotonic or exceed restriction count");
      }
    }
    for (let i = 0; i < graph.restrictedNodeCount; i++) {
      if (graph.restrictionNodeIds[i] >= graph.nodeCount ||
          (i && graph.restrictionNodeIds[i] <= graph.restrictionNodeIds[i - 1])) {
        throw new Error("CSR restricted node IDs are invalid or unsorted");
      }
    }
    for (let i = 0; i < graph.restrictionCount; i++) {
      if (graph.restrictionFromWay[i] === 0 ||
          graph.restrictionToWay[i] === 0 ||
          graph.restrictionFromWay[i] >= graph.wayCount ||
          graph.restrictionToWay[i] >= graph.wayCount ||
          graph.restrictionKind[i] > 1 || graph.restrictionUTurn[i] > 1) {
        throw new Error("CSR turn restriction row is invalid");
      }
    }
    return {
      nodeCount: graph.nodeCount,
      edgeCount: graph.edgeCount,
      restrictedNodeCount: graph.restrictedNodeCount,
      restrictionCount: graph.restrictionCount,
      wayCount: graph.wayCount,
      uniqueStringCount: graph.minorVersion >= 1 ? graph.stringTableOffsets.length - 1 : 0,
      spatialCellCount: graph.minorVersion >= 1 ? graph.spatialCellX.length : 0,
      spatialEdgeReferenceCount: graph.minorVersion >= 1 ? graph.spatialEdgeIds.length : 0,
      heuristicBounds: graph.minorVersion >= 1 ? Array.from(graph.heuristicBounds) : null,
      formatVersion: graph.formatVersion || "1.0",
      byteLength: graph.byteLength
    };
  }

  function findRestrictedNodeIndex(graph, node) {
    let lo = 0, hi = graph.restrictionNodeIds.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (graph.restrictionNodeIds[mid] < node) lo = mid + 1;
      else hi = mid;
    }
    return lo < graph.restrictionNodeIds.length && graph.restrictionNodeIds[lo] === node ? lo : -1;
  }

  function getString(graph, index) {
    if (!graph?.stringTableOffsets || !graph?.stringTableUtf8 ||
        !Number.isInteger(index) || index < 0 || index >= graph.stringTableOffsets.length - 1) return "";
    const start = graph.stringTableOffsets[index], end = graph.stringTableOffsets[index + 1];
    return new TextDecoder("utf-8", { fatal: true }).decode(graph.stringTableUtf8.subarray(start, end));
  }

  function getWayMetadata(graph, wayIndex) {
    if (!Number.isInteger(wayIndex) || wayIndex < 0 || wayIndex >= graph.wayCount ||
        graph.minorVersion < 1) return null;
    return {
      osmWayId: graph.wayOsmId[wayIndex].toString(),
      name: getString(graph, graph.wayNameStringIndex[wayIndex]),
      highway: getString(graph, graph.wayHighwayStringIndex[wayIndex]),
      bridge: getString(graph, graph.wayBridgeStringIndex[wayIndex]),
      tunnel: getString(graph, graph.wayTunnelStringIndex[wayIndex]),
      layer: graph.wayLayer[wayIndex],
      toll: !!graph.wayToll[wayIndex],
      oneway: !!graph.wayOneway[wayIndex]
    };
  }

  function findSpatialCell(graph, x, y) {
    let lo = 0, hi = graph.spatialCellX.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      const cx = graph.spatialCellX[mid], cy = graph.spatialCellY[mid];
      if (cx < x || (cx === x && cy < y)) lo = mid + 1;
      else hi = mid;
    }
    return lo < graph.spatialCellX.length &&
      graph.spatialCellX[lo] === x && graph.spatialCellY[lo] === y ? lo : -1;
  }

  function getSpatialEdges(graph, x, y) {
    const cell = findSpatialCell(graph, x, y);
    if (cell < 0) return graph.spatialEdgeIds.subarray(0, 0);
    return graph.spatialEdgeIds.subarray(graph.spatialCellOffsets[cell], graph.spatialCellOffsets[cell + 1]);
  }

  return {
    create, findPath, findPathTypedDijkstra, findPathTypedAStar, loadBinary, validateBinaryGraph,
    detectPayloadFormat, loadBlobPayload,
    getString, getWayMetadata, findSpatialCell, getSpatialEdges,
    testHeapInvariant, FLAG_TOLL, FLAG_BRIDGE, FLAG_TUNNEL
  };
});
