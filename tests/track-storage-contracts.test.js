import assert from "node:assert/strict";

const makeMemoryDb = () => {
  const records = new Map();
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
  const read = id => records.has(id) ? structuredClone(records.get(id)) : null;
  const remove = id => records.delete(id);
  return { appendBatch, read, remove, fail: () => { failNext = true; }, ids: () => [...records.keys()] };
};

// Deterministic repository model only; real IndexedDB and Safari durability require browser/device tests.
const db = makeMemoryDb();
const p = (timestampMs, lat=35, lon=140) => ({ timestampMs, lat, lon });

assert.deepEqual(await db.appendBatch("t1", [p(100), p(200,35.0001)]),
  { pointCount: 2, lastSequence: 1 });
assert.deepEqual(await db.appendBatch("t1", [p(300,35.0002)]),
  { pointCount: 3, lastSequence: 2 });
assert.deepEqual(db.read("t1").points.map(x=>x.sequence), [0,1,2]);

db.fail();
await assert.rejects(db.appendBatch("t1", [p(400)]), /aborted/);
assert.equal(db.read("t1").pointCount, 3, "aborted transaction leaves metadata unchanged");
assert.deepEqual(db.read("t1").points.map(x=>x.sequence), [0,1,2],
  "aborted transaction leaves point rows unchanged");

await assert.rejects(db.appendBatch("t1", [p(500,95,140)]), /invalid point/);
assert.equal(db.read("t1").pointCount, 3, "invalid batch must not commit any prefix");
assert.deepEqual(db.read("t1").points.map(x=>x.sequence), [0,1,2]);

// A later successful append reuses the next sequence number after both failed batches.
assert.deepEqual(await db.appendBatch("t1", [p(600,35.0003), p(700,35.0004)]),
  { pointCount: 5, lastSequence: 4 });
assert.deepEqual(db.read("t1").points.map(x=>x.sequence), [0,1,2,3,4],
  "sequence numbers remain contiguous after rollbacks");

await db.appendBatch("t2", [p(100,0,0)]);
assert.deepEqual(db.ids().sort(), ["t1","t2"]);
assert.equal(db.remove("t1"), true);
assert.equal(db.read("t1"), null);
assert.equal(db.read("t2").pointCount, 1);
assert.equal(db.remove("missing"), false);

const emptyDb = makeMemoryDb();
emptyDb.fail();
await assert.rejects(emptyDb.appendBatch("new-track", [p(100)]), /aborted/);
assert.equal(emptyDb.read("new-track"), null,
  "aborted first batch must not create an empty track record");

console.log("track-storage-contracts: PASS");
