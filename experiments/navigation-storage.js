// Experimental IndexedDB repository for local GPS tracks.
// Not imported by the production PWA until iPhone Safari acceptance gates pass.
const DB_NAME = "iphone-navi-tracks", DB_VERSION = 1;
const TRACKS = "tracks", POINTS = "trackPoints", SETTINGS = "settings";
const requestPromise = (request) => new Promise((resolve, reject) => {
  request.onsuccess = () => resolve(request.result);
  request.onerror = () => reject(request.error || new Error("IndexedDB request failed"));
});
const transactionPromise = (tx) => new Promise((resolve, reject) => {
  tx.oncomplete = () => resolve();
  tx.onabort = () => reject(tx.error || new Error("IndexedDB transaction aborted"));
  tx.onerror = () => reject(tx.error || new Error("IndexedDB transaction failed"));
});
function validatePoint(point) {
  if (!point || !Number.isFinite(point.timestampMs) ||
      !Number.isFinite(point.latitude) || point.latitude < -90 || point.latitude > 90 ||
      !Number.isFinite(point.longitude) || point.longitude < -180 || point.longitude > 180 ||
      !Number.isFinite(point.accuracyM) || point.accuracyM < 0) throw new TypeError("Invalid GPS point");
  return {
    timestampMs: point.timestampMs, latitude: point.latitude, longitude: point.longitude, accuracyM: point.accuracyM,
    ...(Number.isFinite(point.altitudeM) ? { altitudeM: point.altitudeM } : {}),
    ...(Number.isFinite(point.speedMps) ? { speedMps: point.speedMps } : {}),
    ...(Number.isFinite(point.courseDeg) ? { courseDeg: ((point.courseDeg % 360) + 360) % 360 } : {})
  };
}
export function openTrackDatabase(indexedDBImpl = globalThis.indexedDB) {
  if (!indexedDBImpl || typeof indexedDBImpl.open !== "function") return Promise.reject(new Error("IndexedDB is unavailable"));
  return new Promise((resolve, reject) => {
    const request = indexedDBImpl.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(TRACKS)) db.createObjectStore(TRACKS, { keyPath: "trackId" });
      if (!db.objectStoreNames.contains(POINTS)) {
        const points = db.createObjectStore(POINTS, { keyPath: ["trackId", "segmentId", "sequence"] });
        points.createIndex("byTrack", "trackId", { unique: false });
        points.createIndex("byTrackTime", ["trackId", "timestampMs"], { unique: false });
      }
      if (!db.objectStoreNames.contains(SETTINGS)) db.createObjectStore(SETTINGS, { keyPath: "key" });
    };
    request.onsuccess = () => { request.result.onversionchange = () => request.result.close(); resolve(request.result); };
    request.onerror = () => reject(request.error || new Error("Could not open track database"));
    request.onblocked = () => reject(new Error("Track database upgrade is blocked by another open tab"));
  });
}
export function createTrackRepository(db) {
  if (!db || typeof db.transaction !== "function") throw new TypeError("An open IndexedDB database is required");
  async function createTrack({ trackId, name = "GPS track", createdAtMs = Date.now() }) {
    if (typeof trackId !== "string" || !trackId.trim()) throw new TypeError("trackId is required");
    const tx = db.transaction([TRACKS], "readwrite");
    tx.objectStore(TRACKS).add({ trackId, name: String(name), schemaVersion: DB_VERSION, createdAtMs,
      startedAtMs: null, endedAtMs: null, state: "ready", pointCount: 0, distanceM: 0, lastSegmentId: 0, lastSequence: -1 });
    await transactionPromise(tx);
    return getTrack(trackId);
  }
  async function getTrack(trackId) {
    const tx = db.transaction([TRACKS], "readonly");
    const done = transactionPromise(tx);
    const req = tx.objectStore(TRACKS).get(trackId);
    const value = await requestPromise(req);
    await done;
    return value || null;
  }
  async function appendBatch(trackId, inputPoints, { segmentId = 0, distanceDeltaM = 0 } = {}) {
    if (!Array.isArray(inputPoints) || !inputPoints.length) throw new TypeError("A non-empty point batch is required");
    if (!Number.isInteger(segmentId) || segmentId < 0) throw new TypeError("segmentId must be a non-negative integer");
    if (!Number.isFinite(distanceDeltaM) || distanceDeltaM < 0) throw new TypeError("distanceDeltaM must be finite and non-negative");
    const points = inputPoints.map(validatePoint);
    const tx = db.transaction([TRACKS, POINTS], "readwrite");
    const tracks = tx.objectStore(TRACKS), pointStore = tx.objectStore(POINTS);
    let outcome;
    const req = tracks.get(trackId);
    req.onerror = () => { try { tx.abort(); } catch {} };
    req.onsuccess = () => {
      const track = req.result;
      if (!track) { try { tx.abort(); } catch {} return; }
      const previousSeq = Number.isInteger(track.lastSequence) ? track.lastSequence : -1;
      const previousTime = track._lastTimestampMs ?? -Infinity;
      if (segmentId < track.lastSegmentId) { try { tx.abort(); } catch {} return; }
      let seq = previousSeq, lastTs = segmentId === track.lastSegmentId ? previousTime : -Infinity;
      try {
        for (const point of points) {
          if (point.timestampMs <= lastTs) throw new Error("Point timestamps must increase within a segment");
          lastTs = point.timestampMs;
          pointStore.add({ trackId, segmentId, sequence: ++seq, ...point });
        }
        const updated = { ...track,
          startedAtMs: track.startedAtMs ?? points[0].timestampMs,
          endedAtMs: lastTs, state: "recording", pointCount: track.pointCount + points.length,
          distanceM: track.distanceM + distanceDeltaM, lastSegmentId: segmentId,
          lastSequence: seq, _lastTimestampMs: lastTs };
        tracks.put(updated);
        outcome = { pointCount: updated.pointCount, lastSequence: seq, distanceM: updated.distanceM };
      } catch (error) { try { tx.abort(); } catch {} }
    };
    try { await transactionPromise(tx); } catch (error) {
      if (!outcome) {
        // Recover the validation reason where possible after the transaction is safely aborted.
        const existing = await getTrack(trackId);
        if (!existing) throw new Error("Track not found", { cause: error });
        const lastTime = existing._lastTimestampMs ?? -Infinity;
        if (segmentId < existing.lastSegmentId) throw new Error("segmentId cannot move backwards", { cause: error });
        if (segmentId === existing.lastSegmentId && points.some(p => p.timestampMs <= lastTime))
          throw new Error("Point timestamps must increase within a segment", { cause: error });
      }
      const failure = new Error(
        "Track batch transaction aborted; committed data is unchanged",
        { cause: error }
      );
      if (typeof error?.name === "string" && error.name) failure.name = error.name;
      throw failure;
    }
    if (!outcome) throw new Error("Track batch transaction aborted; committed data is unchanged");
    return outcome;
  }
  async function listTracks() {
    const tx = db.transaction([TRACKS], "readonly");
    const done = transactionPromise(tx);
    const req = tx.objectStore(TRACKS).getAll();
    const value = await requestPromise(req); await done; return value;
  }
  async function readPoints(trackId) {
    const tx = db.transaction([POINTS], "readonly");
    const done = transactionPromise(tx);
    const req = tx.objectStore(POINTS).index("byTrack").getAll(trackId);
    const value = await requestPromise(req); await done; return value;
  }
  async function finishTrack(trackId, state = "stopped") {
    if (!["stopped", "interrupted", "paused"].includes(state)) throw new TypeError("Invalid final track state");
    const tx = db.transaction([TRACKS], "readwrite"), store = tx.objectStore(TRACKS);
    const req = store.get(trackId);
    req.onsuccess = () => { if (req.result) store.put({ ...req.result, state }); else { try { tx.abort(); } catch {} } };
    await transactionPromise(tx);
    return getTrack(trackId);
  }
  async function deleteTrack(trackId) {
    const tx = db.transaction([TRACKS, POINTS], "readwrite");
    tx.objectStore(TRACKS).delete(trackId);
    const points = tx.objectStore(POINTS), index = points.index("byTrack");
    const req = index.getAllKeys(trackId);
    req.onsuccess = () => { for (const key of req.result) points.delete(key); };
    await transactionPromise(tx);
  }
  return { createTrack, getTrack, appendBatch, listTracks, readPoints, finishTrack, deleteTrack };
}
export const trackDatabaseConstants = Object.freeze({ DB_NAME, DB_VERSION });
