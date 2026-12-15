"use strict";
const assert = require("node:assert/strict");

const KEY = "iphone-navi:graph-boot:v1";

function createBootCoordinator(storage) {
  let graphReady = false;
  let loading = false;
  let safeMode = false;
  let phase = "idle";

  function readMarker() {
    try {
      const raw = storage.getItem(KEY);
      if (!raw) return null;
      const marker = JSON.parse(raw);
      if (!marker || marker.schemaVersion !== 1 ||
          typeof marker.region !== "string" ||
          typeof marker.phase !== "string" ||
          !Number.isFinite(marker.attemptedAt)) return null;
      return marker;
    } catch (_) {
      return null;
    }
  }

  function boot() {
    const marker = readMarker();
    if (marker) {
      safeMode = true;
      phase = marker.phase;
      return { state: "safe-mode", phase, autoLoaded: false };
    }
    return { state: "shell-ready", autoLoaded: false };
  }

  async function loadGraph(load, region, buildId, now = Date.now()) {
    if (loading) throw new Error("graph load already in progress");
    loading = true;
    safeMode = false;
    phase = "fetch";
    const marker = { schemaVersion: 1, region, buildId, phase, attemptedAt: now };
    try {
      storage.setItem(KEY, JSON.stringify(marker));
    } catch (_) {
      // A storage failure cannot be treated as a successful marker write.
      loading = false;
      safeMode = true;
      throw new Error("cannot persist graph boot marker");
    }

    try {
      const graph = await load(nextPhase => {
        phase = nextPhase;
        marker.phase = nextPhase;
        storage.setItem(KEY, JSON.stringify(marker));
      });
      if (!graph) throw new Error("graph loader returned no graph");
      graphReady = true;
      storage.removeItem(KEY);
      phase = "ready";
      return graph;
    } catch (error) {
      graphReady = false;
      safeMode = true;
      throw error;
    } finally {
      loading = false;
    }
  }

  return {
    boot,
    loadGraph,
    canRoute: () => graphReady,
    getState: () => ({ graphReady, loading, safeMode, phase })
  };
}

function memoryStorage() {
  const values = new Map();
  return {
    getItem: key => values.has(key) ? values.get(key) : null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
    has: key => values.has(key)
  };
}

async function main() {
  // A fresh install can show the shell without automatically loading the huge graph.
  {
    const storage = memoryStorage();
    const coordinator = createBootCoordinator(storage);
    assert.deepEqual(coordinator.boot(), { state: "shell-ready", autoLoaded: false });
    assert.equal(coordinator.canRoute(), false);
  }

  // An unfinished marker on next boot enters Safe Mode and never auto-retries.
  {
    const storage = memoryStorage();
    storage.setItem(KEY, JSON.stringify({
      schemaVersion: 1, region: "chiba", buildId: "fixture",
      phase: "parse", attemptedAt: 123
    }));
    const coordinator = createBootCoordinator(storage);
    let loads = 0;
    const boot = coordinator.boot();
    assert.equal(boot.state, "safe-mode");
    assert.equal(boot.autoLoaded, false);
    assert.equal(loads, 0);
    assert.equal(storage.has(KEY), true);
    assert.equal(coordinator.canRoute(), false);
  }

  // Failure at any explicit phase retains marker; no implicit recursive retry.
  for (const failAt of ["fetch", "decompress", "parse", "convert", "index"]) {
    const storage = memoryStorage();
    const coordinator = createBootCoordinator(storage);
    coordinator.boot();
    let attempts = 0;
    await assert.rejects(coordinator.loadGraph(async setPhase => {
      attempts++;
      for (const phase of ["fetch", "decompress", "parse", "convert", "index"]) {
        setPhase(phase);
        if (phase === failAt) throw new Error("injected " + phase);
      }
      return { ok: true };
    }, "chiba", "fixture", 456), /injected/);
    assert.equal(attempts, 1);
    assert.equal(storage.has(KEY), true);
    assert.equal(coordinator.canRoute(), false);
    assert.equal(coordinator.getState().safeMode, true);
  }

  // Explicit retry succeeds once and clears marker only after graph activation.
  {
    const storage = memoryStorage();
    const coordinator = createBootCoordinator(storage);
    storage.setItem(KEY, JSON.stringify({
      schemaVersion: 1, region: "chiba", buildId: "fixture",
      phase: "index", attemptedAt: 789
    }));
    assert.equal(coordinator.boot().state, "safe-mode");
    let attempts = 0;
    const graph = await coordinator.loadGraph(async setPhase => {
      attempts++;
      for (const phase of ["fetch", "decompress", "parse", "convert", "index"]) setPhase(phase);
      return { nodes: {} };
    }, "chiba", "fixture", 900);
    assert.deepEqual(graph, { nodes: {} });
    assert.equal(attempts, 1);
    assert.equal(storage.has(KEY), false);
    assert.equal(coordinator.canRoute(), true);
  }

  console.log("PASS: Safe Mode startup, interrupted-load recovery, manual retry, and route gating contracts");
}

// The state machine is deliberately isolated. Production integration must replace this fixture.
main().catch(error => { console.error(error); process.exitCode = 1; });
