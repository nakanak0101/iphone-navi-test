import assert from "node:assert/strict";
import { createTrackRepository, openTrackDatabase, trackDatabaseConstants } from "../experiments/navigation-storage.js";

class Request {
  constructor(run, onDone) {
    this.result = undefined;
    this.error = null;
    this.onsuccess = null;
    this.onerror = null;
    queueMicrotask(() => {
      try {
        this.result = run();
        this.onsuccess?.();
      } catch (error) {
        this.error = error;
        this.onerror?.();
      } finally {
        onDone?.();
      }
    });
  }
}

class Store {
  constructor(data, keyPath, indexes, request) {
    this.data = data;
    this.keyPath = keyPath;
    this.indexes = indexes;
    this.request = request;
  }
  key(value) {
    return Array.isArray(this.keyPath)
      ? this.keyPath.map(key => value[key]).join("|")
      : value[this.keyPath];
  }
  add(value) {
    return this.request(() => {
      const key = this.key(value);
      if (this.data.has(key)) throw new Error("ConstraintError");
      this.data.set(key, structuredClone(value));
      return key;
    });
  }
  put(value) {
    return this.request(() => {
      const key = this.key(value);
      this.data.set(key, structuredClone(value));
      return key;
    });
  }
  get(key) {
    return this.request(() => structuredClone(this.data.get(key)));
  }
  getAll() {
    return this.request(() => [...this.data.values()].map(value => structuredClone(value)));
  }
  delete(key) {
    return this.request(() => this.data.delete(Array.isArray(key) ? key.join("|") : key));
  }
  createIndex(name, keyPath) {
    this.indexes[name] = keyPath;
  }
  index(name) {
    const path = this.indexes[name];
    return {
      getAll: value => this.request(() => [...this.data.values()]
        .filter(item => item[path] === value).map(item => structuredClone(item))),
      getAllKeys: value => this.request(() => [...this.data.values()]
        .filter(item => item[path] === value).map(item => this.key(item)))
    };
  }
}

class FakeDb {
  constructor() {
    this.stores = new Map();
    this.objectStoreNames = { contains: name => this.stores.has(name) };
  }
  createObjectStore(name, options) {
    const store = new Store(new Map(), options.keyPath, {}, run => run());
    this.stores.set(name, store);
    return store;
  }
  transaction(names) {
    let pending = 0;
    let complete = false;
    let aborted = false;
    const snapshots = new Map();
    for (const name of names) {
      snapshots.set(name, new Map([...this.stores.get(name).data]
        .map(([key, value]) => [key, structuredClone(value)])));
    }
    const tx = {
      error: null,
      oncomplete: null,
      onabort: null,
      onerror: null,
      objectStore: name => {
        const original = this.stores.get(name);
        const snapshot = snapshots.get(name);
        const request = run => {
          if (aborted || complete) throw new Error("Transaction is no longer active");
          pending++;
          return new Request(run, () => {
            pending--;
            schedule();
          });
        };
        return new Store(snapshot, original.keyPath, { ...original.indexes }, request);
      },
      abort: () => {
        if (aborted || complete) return;
        aborted = true;
        queueMicrotask(() => tx.onabort?.());
      }
    };
    const schedule = () => queueMicrotask(() => {
      if (complete || aborted || pending !== 0) return;
      complete = true;
      for (const [name, snapshot] of snapshots) this.stores.get(name).data = snapshot;
      tx.oncomplete?.();
    });
    // Model request completion for reads and writes; commit only after every request.
    queueMicrotask(schedule);
    return tx;
  }
}

const fakeFactory = {
  open() {
    const request = {};
    queueMicrotask(() => {
      request.result = new FakeDb();
      request.onupgradeneeded?.();
      request.onsuccess?.();
    });
    return request;
  }
};

const db = await openTrackDatabase(fakeFactory);
const repo = createTrackRepository(db);
const track = await repo.createTrack({ trackId: "unit-track", name: "Test" });
assert.equal(track.pointCount, 0);
const point = (timestampMs, longitude = 140) => ({
  timestampMs, latitude: 35, longitude, accuracyM: 4
});
assert.deepEqual(
  await repo.appendBatch("unit-track", [point(100), point(200, 140.0001)], {
    segmentId: 0, distanceDeltaM: 12
  }),
  { pointCount: 2, lastSequence: 1, distanceM: 12 }
);
await assert.rejects(
  repo.appendBatch("unit-track", [point(300), { ...point(400), latitude: 95 }], { segmentId: 0 }),
  /Invalid GPS point/
);
assert.equal((await repo.getTrack("unit-track")).pointCount, 2);
assert.equal((await repo.readPoints("unit-track")).length, 2);
await assert.rejects(repo.appendBatch("unit-track", [point(200)], { segmentId: 0 }), /timestamps/);
assert.deepEqual(
  await repo.appendBatch("unit-track", [point(300)], { segmentId: 1, distanceDeltaM: 5 }),
  { pointCount: 3, lastSequence: 2, distanceM: 17 }
);
assert.equal((await repo.readPoints("unit-track")).map(item => item.segmentId).join(","), "0,0,1");
await repo.finishTrack("unit-track", "interrupted");
assert.equal((await repo.getTrack("unit-track")).state, "interrupted");
await repo.createTrack({ trackId: "other" });
await repo.deleteTrack("unit-track");
assert.equal(await repo.getTrack("unit-track"), null);
assert.equal((await repo.readPoints("unit-track")).length, 0);
assert.equal((await repo.getTrack("other")).trackId, "other");
db.close?.();
console.log("navigation-storage: PASS", trackDatabaseConstants);
