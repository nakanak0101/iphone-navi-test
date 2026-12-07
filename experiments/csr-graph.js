(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.NaviCSRGraph = api;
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
      wayCount: wayIds.length,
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
    let hasOnly = false, allowedOnly = false;
    for (let i = graph.restrictionOffsets[lo]; i < graph.restrictionOffsets[lo + 1]; i++) {
      if (graph.restrictionFromWay[i] !== incomingWay) continue;
      const toWay = graph.restrictionToWay[i];
      const sameWayUTurn = graph.restrictionUTurn[i] && incomingWay === toWay;
      const isUTurn = outgoingWay === toWay && outgoingTo === incomingFrom;
      if (graph.restrictionKind[i] === 0) {
        if (sameWayUTurn ? isUTurn : outgoingWay === toWay) return false;
      } else {
        hasOnly = true;
        if (sameWayUTurn ? isUTurn : outgoingWay === toWay) allowedOnly = true;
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

  function resolveNodeIndex(graph, id) {
    if (graph.nodeIndex && typeof graph.nodeIndex.get === "function") {
      return graph.nodeIndex.get(String(id));
    }
    if (Number.isInteger(id) && id >= 0 && id < graph.nodeCount) return id;
    return undefined;
  }

  function nodeIdForOutput(graph, nodeIndex) {
    return Array.isArray(graph.nodeIds) ? graph.nodeIds[nodeIndex] : nodeIndex;
  }

  function edgeLengthKmAt(graph, edgeIndex) {
    if (graph.edgeLengthKm) return graph.edgeLengthKm[edgeIndex];
    if (graph.edgeLengthMm) return graph.edgeLengthMm[edgeIndex] / 1000000;
    throw new Error("CSR graph has no edge length array");
  }

  function findPath(graph, startId, goalId, mode = "fastest", options = {}) {
    const start = resolveNodeIndex(graph,startId);
    const goal = resolveNodeIndex(graph,goalId);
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
        const km = edgeLengthKmAt(graph,ei), speed = graph.edgeSpeedKmh[ei];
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
    const path = [nodeIdForOutput(graph,goal)], edgePath = [];
    let key = goalKey;
    while (came.has(key)) {
      const step = came.get(key);
      edgePath.unshift(step.edge);
      const previous = state.get(step.previous);
      path.unshift(nodeIdForOutput(graph,previous.node));
      key = step.previous;
    }
    const km = edgePath.reduce((sum, edge) => sum + edgeLengthKmAt(graph,edge), 0);
    const minutes = edgePath.reduce((sum, edge) =>
      sum + edgeLengthKmAt(graph,edge) / Math.max(5, graph.edgeSpeedKmh[edge]) * 60, 0);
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
    const start = graph.nodeIndex.get(String(startId));
    const goal = graph.nodeIndex.get(String(goalId));
    if (start === undefined || goal === undefined) return null;

    const startState = graph.edgeCount;
    const stateCount = graph.edgeCount + 1;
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
      if (heap.lastPriority > expectedPriority + 1e-8) continue;
      if (node === goal) {
        goalState = state;
        break;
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
        const km = edgeLengthKmAt(graph,ei);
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
    const path = [nodeIdForOutput(graph,start)];
    for (const edge of edgePath) path.push(nodeIdForOutput(graph,graph.edgeTarget[edge]));
    const km = edgePath.reduce((sum, edge) => sum + edgeLengthKmAt(graph,edge), 0);
    const minutes = edgePath.reduce((sum, edge) =>
      sum + edgeLengthKmAt(graph,edge) / Math.max(5, graph.edgeSpeedKmh[edge]) * 60, 0);
    return {
      path, edgePath, km, minutes,
      cost: gScore[goalState],
      visited,
      searchWorkspaceBytes: gScore.byteLength + parentState.byteLength + heap.byteLength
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

  return { create, findPath, findPathTypedDijkstra, testHeapInvariant, FLAG_TOLL, FLAG_BRIDGE, FLAG_TUNNEL };
});
