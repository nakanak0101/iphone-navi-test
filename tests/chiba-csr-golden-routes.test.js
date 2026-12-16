'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const CSR = require('../experiments/csr-graph.js');
const binaryPath = process.argv[2];
const fixturePath = process.argv[3];
if (!binaryPath || !fixturePath) {
  throw new Error('usage: node tests/chiba-csr-golden-routes.test.js <csr-binary> <fixture-json>');
}
const fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
const binary = fs.readFileSync(binaryPath);
const graph = CSR.loadBinary(binary.buffer.slice(binary.byteOffset, binary.byteOffset + binary.byteLength));
const summary = CSR.validateBinaryGraph(graph);
assert.equal(summary.nodeCount, fixture.source.nodeCount);
assert.equal(summary.edgeCount, fixture.source.edgeCount);
assert.equal(graph.minorVersion, 0, 'Run #138 baseline is NAVICSR1 v1.0');
const anchors = new Map(fixture.anchors.map(anchor => [anchor.id, anchor]));
const results = [];
for (const pair of fixture.candidatePairs) {
  const from = anchors.get(pair.from);
  const to = anchors.get(pair.to);
  assert(from && to, 'OD anchor must exist');
  assert(from.nodeIndex >= 0 && from.nodeIndex < graph.nodeCount);
  assert(to.nodeIndex >= 0 && to.nodeIndex < graph.nodeCount);
  const started = process.hrtime.bigint();
  const route = CSR.findPathTypedDijkstra(
    graph, from.nodeIndex, to.nodeIndex, 'fastest', {maxVisitedStates: 8000000}
  );
  const elapsedMs = Number(process.hrtime.bigint() - started) / 1e6;
  if (route?.searchBudgetExceeded) throw new Error('Search budget exceeded: ' + pair.from + ' -> ' + pair.to);
  if (route) {
    assert(route.path && route.path.length >= 1);
    assert.equal(route.path[0], from.nodeIndex);
    assert.equal(route.path.at(-1), to.nodeIndex);
    assert(Number.isFinite(route.km) && route.km >= 0);
    assert(Number.isFinite(route.minutes) && route.minutes >= 0);
    assert(route.edgePath.every(edge => edge >= 0 && edge < graph.edgeCount));
  }
  results.push({
    from: pair.from, to: pair.to, class: pair.class,
    status: route ? 'route' : 'no_route',
    km: route?.km ?? null,
    minutes: route?.minutes ?? null,
    edges: route?.edgePath?.length ?? null,
    visited: route?.visited ?? null,
    workspaceBytes: route?.searchWorkspaceBytes ?? null,
    elapsedMs: Number(elapsedMs.toFixed(2)),
    fromSnapM: from.snapDistanceM,
    toSnapM: to.snapDistanceM
  });
}
console.log(JSON.stringify({
  schemaVersion: 1,
  source: fixture.source,
  graph: {nodeCount: summary.nodeCount, edgeCount: summary.edgeCount, wayCount: summary.wayCount, bytes: summary.byteLength},
  results
}, null, 2));
