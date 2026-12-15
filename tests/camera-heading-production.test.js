'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const appDir = process.argv[2];
if (!appDir) {
  throw new Error('Usage: node camera-heading-production.test.js <app-dir>');
}

const context = { window: {}, Math, Number };
vm.createContext(context);
const sourcePath = path.join(path.resolve(appDir), 'js/camera.js');
vm.runInContext(fs.readFileSync(sourcePath, 'utf8'), context, {
  filename: sourcePath,
  timeout: 5000
});

const camera = context.window.NaviCamera;
assert.ok(camera, 'Production js/camera.js must expose NaviCamera');

const close = (actual, expected, label) => {
  assert.ok(Number.isFinite(actual) && Math.abs(actual - expected) < 1e-9,
    label + ': expected ' + expected + ', got ' + actual);
};

// Normalize bearings and choose the shortest angular direction across north.
close(camera.normalizeBearing(-1), 359, 'negative bearing normalization');
close(camera.normalizeBearing(360), 0, 'full-turn normalization');
close(camera.normalizeBearing(721), 1, 'multiple-turn normalization');
close(camera.shortestBearingDelta(350, 10), 20, 'north crossing clockwise');
close(camera.shortestBearingDelta(10, 350), -20, 'north crossing counter-clockwise');
close(camera.shortestBearingDelta(0, 180), -180, 'opposite direction tie-break');
close(camera.smoothBearing(359, 1, 0.5), 0, 'smoothed north crossing');
close(camera.smoothBearing(350, 10, 0.32), 356.4, 'production smoothing factor');
close(camera.smoothBearing(0, 90, 2), 90, 'smoothing clamps upper alpha');
close(camera.smoothBearing(0, 90, -1), 0, 'smoothing clamps lower alpha');

assert.equal(camera.isReliableHeading(0, 1.5), true,
  'zero-degree course at the exact speed threshold is valid');
assert.equal(camera.isReliableHeading(359.9, 1.5), true);
assert.equal(camera.isReliableHeading(90, 1.499), false,
  'course below the movement threshold must not rotate the map');
assert.equal(camera.isReliableHeading(null, 10), false);
assert.equal(camera.isReliableHeading(360, 10), false);
assert.equal(camera.isReliableHeading(-0.1, 10), false);
assert.equal(camera.isReliableHeading(90, -1), false);
assert.equal(camera.isReliableHeading(90, Infinity), false);
assert.equal(camera.pitchForMode('3d'), 56);
assert.equal(camera.pitchForMode('2d'), 0);

console.log('PASS: production camera.js heading normalization, wrap smoothing, 1.5m/s reliability threshold and 2D/3D pitch');
