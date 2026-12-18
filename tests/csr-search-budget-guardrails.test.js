const assert = require("node:assert/strict");
const CSR = require("../experiments/csr-graph.js");

function makeGraph() {
  const nodes = Object.create(null);
  for (let i = 0; i < 8; i++) {
    nodes["n" + i] = { lon: 139 + i * 0.001, lat: 35 };
  }
  const edges = [
    {from:"n0",to:"n1",km:1,speed:40,way_id:"w01"},
    {from:"n1",to:"n2",km:1,speed:40,way_id:"w12"},
    {from:"n2",to:"n3",km:1,speed:40,way_id:"w23"},
    {from:"n0",to:"n4",km:1,speed:40,way_id:"w04"},
    {from:"n4",to:"n5",km:1,speed:40,way_id:"w45"},
    {from:"n5",to:"n3",km:1,speed:40,way_id:"w53"},
    {from:"n6",to:"n7",km:1,speed:40,way_id:"w67"}
  ];
  return CSR.create({region:"budget-guardrails",nodes,edges,turnRestrictions:[]});
}
const graph=makeGraph();

// The budget counts expanded states, not heap pops. With zero budget, the
// search must return a distinct budget-exceeded result, not "unreachable".
assert.throws(
  () => CSR.findPathTypedDijkstra(graph,"n0","n3","shortest",{maxVisitedStates:0}),
  /maxVisitedStates/
);
const limited=CSR.findPathTypedDijkstra(graph,"n0","n3","shortest",{maxVisitedStates:1});
assert(limited);
assert.equal(limited.path,null);
assert.equal(limited.searchBudgetExceeded,true);
assert.equal(limited.visited,1);
assert(Number.isSafeInteger(limited.searchWorkspaceBytes));
assert(limited.searchWorkspaceBytes>0);

// The same query must recover when the caller increases its budget; there is
// no sticky global abort state from the earlier capped attempt.
const recovered=CSR.findPathTypedDijkstra(graph,"n0","n3","shortest",{maxVisitedStates:16});
assert(recovered);
assert.equal(recovered.searchBudgetExceeded,false);
assert.deepEqual(recovered.path,["n0","n1","n2","n3"]);
assert.equal(recovered.km,3);

// A destination already at the start is resolved without consuming the
// expansion budget, even when the budget is exactly one.
const sameNode=CSR.findPathTypedDijkstra(graph,"n0","n0","shortest",{maxVisitedStates:1});
assert(sameNode);
assert.deepEqual(sameNode.path,["n0"]);
assert.equal(sameNode.visited,0);
assert.equal(sameNode.searchBudgetExceeded,false);

// A genuinely disconnected target is unreachable, not a budget failure,
// provided the search is given enough room to exhaust its reachable component.
const unreachable=CSR.findPathTypedDijkstra(graph,"n0","n7","shortest",{maxVisitedStates:16});
assert.equal(unreachable,null);

// Budget validation is strict; fractional, negative, unsafe and non-finite
// values cannot silently become a truncated or unbounded search.
for(const invalid of [-1,0.5,NaN,Infinity,Number.MAX_SAFE_INTEGER+1]) {
  assert.throws(
    () => CSR.findPathTypedDijkstra(graph,"n0","n3","shortest",{maxVisitedStates:invalid}),
    /maxVisitedStates/
  );
}

// Invalid node IDs are a normal no-path result and do not enter the search.
assert.equal(CSR.findPathTypedDijkstra(graph,"missing","n3","shortest"),null);

console.log("PASS: search budget is distinct from no-path, bounded queries recover, immediate goal is free, and invalid budgets fail closed");
