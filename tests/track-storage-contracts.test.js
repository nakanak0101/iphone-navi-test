import assert from "node:assert/strict";

const makeMemoryDb = () => {
  const records = new Map();
  let sequence = 0;
  let failNext = false;
  const appendBatch = async (trackId, points) => {
    if (!Array.isArray(points) || points.length === 0) throw new Error("empty batch");
    const current = records.get(trackId) || { points: [], pointCount: 0, lastSequence: -1, state: "recording" };
    const staged = points.map((p, i) => {
      if (!Number.isFinite(p.timestampMs) || !Number.isFinite(p.lat) || !Number.isFinite(p.lon) ||
          p.lat < -90 || p.lat > 90 || p.lon < -180 || p.lon > 180) throw new Error("invalid point");
      return { ...p, sequence: current.lastSequence + i + 1 };
    });
    const next = { ...current, points: current.points.concat(staged),
      pointCount: current.pointCount + staged.length, lastSequence: current.lastSequence + staged.length };
    if (failNext) { failNext = false; throw new Error("transaction aborted"); }
    records.set(trackId, next);
    return { pointCount: next.pointCount, lastSequence: next.lastSequence };
  };
  const read = id => records.get(id) ? structuredClone(records.get(id)) : null;
  const remove = id => records.delete(id);
  return { appendBatch, read, remove, fail: () => { failNext = true; }, ids: () => [...records.keys()] };
};

// This deterministic in-memory model tests repository-level invariants only.
// Real IndexedDB transaction semantics, quota and Safari durability require device/browser tests.
const db = makeMemoryDb();
assert.deepEqual(await db.appendBatch("t1", [
  { timestampMs: 100, lat: 35, lon: 140 },
  { timestampMs: 200, lat: 35.0001, lon: 140 }
]), { pointCount: 2, lastSequence: 1 });
assert.deepEqual(await db.appendBatch("t1", [{ timestampMs: 300, lat: 35.0002, lon: 140 }]),
  { pointCount: 3, lastSequence: 2 });
assert.equal(db.read("t1").points.length, 3);
assert.deepEqual(db.read("t1").points.map(p => p.sequence), [0, 1, 2]);

db.fail();
await assert.rejects(db.appendBatch("t1", [{ timestampMs: 400, lat: 35, lon: 140 }]), /aborted/);
assert.equal(db.read("t1").pointCount, 3, "aborted batch must not update metadata");
assert.equal(db.read("t1").points.length, 3, "aborted batch must not persist partial points");

await assert.rejects(db.appendBatch("t1", [{ timestampMs: 500, lat: 95, lon: 140 }]), /invalid point/);
assert.equal(db.read("t1").pointCount, 3);
await db.appendBatch("t2", [{ timestampMs: 100, lat: 0, lon: 0 }]);

assert.deepEqual(db.ids().sort(), ["t1", "t2"]);
assert.equal(db.remove("t1"), true);
assert.equal(db.read("t1"), null);
assert.equal(db.read("t2").pointCount, 1);
assert.equal(db.remove("missing"), false);


const nextSeq = db.read("t1").lastSequence + 1;
assert.equal(nextSeq, 3, "failed transaction must not consume sequence numbers");
await db.appendBatch("t1", [
  { timestampMs: 500, lat: 35.0003, lon: 140 },
  { timestampMs: 600, lat: 35.0004, lon: 140 }
]);
assert.deepEqual(db.read("t1").points.map(p => p.sequence), [0, 1, 2, 3, 4],
  "sequence numbers remain contiguous after rollback");
assert.equal(db.read("t1").pointCount, 5);
await assert.rejects(db.appendBatch("t1", [
  { timestampMs: 700, lat: 35, lon: 140 },
  { timestampMs: 800, lat: 95, lon: 140 }
]), /invalid point/);
assert.equal(db.read("t1").pointCount, 5,
  "a partially invalid batch must not commit its valid prefix");
assert.equal(db.read("t1").points.length, 5);

console.log("track-storage-contracts: PASS");
