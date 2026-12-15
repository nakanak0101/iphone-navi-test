'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function parseAppDir(argv) {
  const index = argv.indexOf('--app-dir');
  if (index < 0 || !argv[index + 1]) {
    throw new Error('Usage: node test_pmtiles_local_source.js --app-dir <offline-app-directory>');
  }
  return path.resolve(argv[index + 1]);
}

function loadPmtiles(vendorPath) {
  const source = fs.readFileSync(vendorPath, 'utf8');
  const sandbox = {
    console,
    Blob,
    File,
    Response,
    Headers,
    Request,
    AbortController,
    TextDecoder,
    DecompressionStream,
    Uint8Array,
    ArrayBuffer,
    DataView,
    Map,
    Set,
    Promise,
    Error,
    Math,
    Number,
    String,
    JSON,
    RegExp,
    Date,
  };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(source, sandbox, { filename: vendorPath, timeout: 15000 });
  assert.ok(sandbox.pmtiles && sandbox.pmtiles.PMTiles, 'PMTiles UMD bundle did not expose PMTiles');
  assert.ok(sandbox.pmtiles.Protocol, 'PMTiles UMD bundle did not expose Protocol');
  assert.ok(sandbox.pmtiles.FileSource, 'PMTiles UMD bundle did not expose FileSource');
  return sandbox.pmtiles;
}

async function main() {
  const appDir = parseAppDir(process.argv.slice(2));
  const archivePath = path.join(appDir, 'data/regions/chiba/chiba.pmtiles');
  const vendorPath = path.join(appDir, 'vendor/pmtiles.js');
  assert.ok(fs.statSync(archivePath).isFile(), 'Missing local Chiba PMTiles: ' + archivePath);
  assert.ok(fs.statSync(vendorPath).isFile(), 'Missing PMTiles runtime: ' + vendorPath);

  const pmtiles = loadPmtiles(vendorPath);
  const fileBytes = fs.readFileSync(archivePath);
  const file = new File([fileBytes], 'chiba.pmtiles', { type: 'application/vnd.pmtiles' });
  const archive = new pmtiles.PMTiles(new pmtiles.FileSource(file));
  const header = await archive.getHeader();
  const metadata = await archive.getMetadata();

  assert.equal(header.tileType, 1, 'Chiba archive must contain vector/MVT tiles');
  assert.ok(header.minZoom <= header.maxZoom, 'Invalid PMTiles zoom range');
  assert.ok(Array.isArray(metadata.vector_layers) && metadata.vector_layers.length > 0,
    'PMTiles vector layer metadata is missing');

  // Match the initial MapLibre zoom policy, clamped to the archive range.
  const z = Math.max(header.minZoom, Math.min(12, header.maxZoom - 1));
  const n = 2 ** z;
  const lon = Math.max(-180, Math.min(180 - Number.EPSILON, header.centerLon));
  const lat = Math.max(-85.05112878, Math.min(85.05112878, header.centerLat));
  const x = Math.floor(((lon + 180) / 360) * n);
  const latRad = lat * Math.PI / 180;
  const y = Math.floor(((1 - Math.asinh(Math.tan(latRad)) / Math.PI) / 2) * n);

  // Exercise a 3x3 neighborhood around the Chiba archive center. This catches
  // broken directory/range lookups beyond a single happy-path tile.
  const protocol = new pmtiles.Protocol();
  protocol.add(archive);
  const testedTiles = [];
  for (let dy = -1; dy <= 1; dy += 1) {
    for (let dx = -1; dx <= 1; dx += 1) {
      const tileX = x + dx;
      const tileY = y + dy;
      const directTile = await archive.getZxy(z, tileX, tileY);
      assert.ok(directTile && directTile.data && directTile.data.byteLength > 0,
        'No Chiba vector tile found at z=' + z + ', x=' + tileX + ', y=' + tileY);

      // Exercise the same registered protocol callback used by MapLibre, backed only by FileSource.
      const protocolTile = await new Promise((resolve, reject) => {
        protocol.tile({ url: 'pmtiles://chiba.pmtiles/' + z + '/' + tileX + '/' + tileY }, (error, data) => {
          if (error) return reject(error);
          resolve(data);
        });
      });
      assert.ok(protocolTile && protocolTile.byteLength > 0,
        'PMTiles protocol returned an empty local tile at x=' + tileX + ', y=' + tileY);
      assert.deepEqual(Buffer.from(protocolTile), Buffer.from(directTile.data),
        'PMTiles protocol bytes differ from FileSource bytes at x=' + tileX + ', y=' + tileY);
      testedTiles.push({ z, x: tileX, y: tileY, bytes: protocolTile.byteLength });
    }
  }

  process.stdout.write(JSON.stringify({
    result: 'PASS',
    source: 'Indexed package file via PMTiles FileSource; no network fetch used',
    archiveBytes: fileBytes.byteLength,
    tileType: header.tileType,
    zoom: { min: header.minZoom, tested: z, max: header.maxZoom },
    vectorLayers: metadata.vector_layers.length,
    testedTileCount: testedTiles.length,
    testedTiles,
  }, null, 2) + '\n');
}

main().catch(error => {
  process.stderr.write(String(error && error.stack || error) + '\n');
  process.exitCode = 1;
});
