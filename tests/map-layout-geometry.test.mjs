import assert from "node:assert/strict";

const DESIGN = Object.freeze({
  mapFirst: { header: 54, mapMinShare: 0.58, bottomCollapsed: 72 },
  navigationCompact: { header: 54, maneuver: 76, metrics: 64, controls: 58 },
  fullControls: { header: 64, mapMinShare: 0.42, compactControlReduction: 0.18 }
});

function availableMapHeight(viewportHeight, topInset, bottomInset, header, bottomPanel) {
  for (const [name, value] of Object.entries({viewportHeight, topInset, bottomInset, header, bottomPanel})) {
    assert(Number.isFinite(value) && value >= 0, name + " must be a finite non-negative number");
  }
  return Math.max(0, viewportHeight - topInset - bottomInset - header - bottomPanel);
}

for (const height of [667, 744, 844, 874, 932]) {
  const h = availableMapHeight(height, 0, 0, DESIGN.mapFirst.header, DESIGN.mapFirst.bottomCollapsed);
  assert(h > 0 && h < height, "map-first geometry must leave both map and controls visible");
  assert(h / height >= 0.65, "map-first should reserve at least 65% of viewport in this abstract layout");
}
for (const height of [667, 844, 932]) {
  const h = availableMapHeight(height, 0, 0, DESIGN.navigationCompact.header,
    DESIGN.navigationCompact.maneuver + DESIGN.navigationCompact.metrics + DESIGN.navigationCompact.controls);
  assert(h > 0, "navigation compact must retain a visible map");
}
assert.equal(availableMapHeight(844, 47, 34, 54, 72), 637,
  "safe-area insets must be included in the available-map calculation");
assert.throws(() => availableMapHeight(NaN, 0, 0, 54, 72));
assert.throws(() => availableMapHeight(844, -1, 0, 54, 72));

console.log("PASS: map-first, navigation-compact and safe-area geometry contracts");
