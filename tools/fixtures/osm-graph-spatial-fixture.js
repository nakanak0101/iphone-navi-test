window.NaviOSMGraph = (() => {
  function cellKey(lon, lat, size) { return Math.floor(lon / size) + ":" + Math.floor(lat / size); }
  function toGraph(raw, options = {}) {
    if (!raw || raw.schemaVersion < 2 || !raw.nodes || !Array.isArray(raw.edges)) throw new Error("道路データ形式が不正です");
    const consumeGraphInput = options?.consume === true;
    const sourceTurnRestrictions = raw.turnRestrictions;
    const metadata = raw.metadata || {};
    const region = raw.region;
    const sourceEdgeCount = raw.edges.length;
    const nodes = Object.create(null), adjacency = Object.create(null), spatial = Object.create(null), segments = Object.create(null), segmentSize = 0.005;
    if (Array.isArray(raw.nodes) || typeof raw.nodes !== "object") throw new Error("道路ノード形式が不正です");
    for (const id in raw.nodes) {
      if (!Object.prototype.hasOwnProperty.call(raw.nodes, id)) continue;
      const p = raw.nodes[id];
      const lon = Number(p?.lon), lat = Number(p?.lat);
      if (!Number.isFinite(lon) || !Number.isFinite(lat)) throw new Error("座標不正");
      nodes[id] = { id, lon, lat, x: lon, y: lat };
      adjacency[id] = [];
      const key = cellKey(lon, lat, segmentSize);
      (spatial[key] || (spatial[key] = [])).push(id);
    }
    if (consumeGraphInput) raw.nodes = null;
    let edgeIndex = 0;
    for (let sourceIndex = 0; sourceIndex < raw.edges.length; sourceIndex++) {
      const source = raw.edges[sourceIndex];
      if (!source || !nodes[String(source.from)] || !nodes[String(source.to)]) throw new Error("edge missing");
      const edgeKm = Number(source.km), rawSpeed = Number(source.speed);
      if (!Number.isFinite(edgeKm) || edgeKm <= 0) throw new Error("km invalid");
      const edge = { ...source, from: String(source.from), to: String(source.to), km: edgeKm,
        speed: Number.isFinite(rawSpeed) && rawSpeed > 0 ? rawSpeed : 25, edgeIndex: edgeIndex++ };
      adjacency[edge.from].push(edge);
      const a = nodes[source.from], b = nodes[source.to];
      const minLon = Math.min(a.lon, b.lon), maxLon = Math.max(a.lon, b.lon);
      const minLat = Math.min(a.lat, b.lat), maxLat = Math.max(a.lat, b.lat);
      const segment = { from: source.from, to: source.to, edge, minLon, maxLon, minLat, maxLat };
      const x0 = Math.floor(minLon / segmentSize), x1 = Math.floor(maxLon / segmentSize);
      const y0 = Math.floor(minLat / segmentSize), y1 = Math.floor(maxLat / segmentSize);
      const area = (x1 - x0 + 1) * (y1 - y0 + 1);
      if (area <= 64) {
        for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
          const key = x + ":" + y; (segments[key] || (segments[key] = [])).push(segment);
        }
      } else {
        const seenCells = new Set();
        const addCell = (x, y) => { const key = x + ":" + y; if (seenCells.has(key)) return; seenCells.add(key); (segments[key] || (segments[key] = [])).push(segment); };
        const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (segmentSize * 0.5)));
        for (let i = 0; i <= steps; i++) { const t = i / steps, lon = a.lon + (b.lon - a.lon) * t, lat = a.lat + (b.lat - a.lat) * t; const x = Math.floor(lon / segmentSize), y = Math.floor(lat / segmentSize); for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) addCell(x + dx, y + dy); }
      }
      if (consumeGraphInput) raw.edges[sourceIndex] = null;
    }
    if (consumeGraphInput) raw.edges = null;
    return { nodes, adjacency, spatial, spatialCellSize: segmentSize, segments, segmentCellSize: segmentSize,
      turnRestrictions: [], metadata, region };
  }
  function nearest(graph, lon, lat, maxKm = 3) {
    if (!graph?.nodes || !Number.isFinite(lon) || !Number.isFinite(lat)) return null;
    let best = null, d = maxKm;
    const size = graph.spatialCellSize || 0.005, spatial = graph.spatial;
    if (spatial) {
      const latCells = Math.ceil(maxKm / (111.32 * size)) + 1;
      const cos = Math.max(0.1, Math.cos(lat * Math.PI / 180));
      const lonCells = Math.ceil(maxKm / (111.32 * cos * size)) + 1;
      const cx = Math.floor(lon / size), cy = Math.floor(lat / size);
      for (let dx = -lonCells; dx <= lonCells; dx++) for (let dy = -latCells; dy <= latCells; dy++)
        for (const id of spatial[(cx + dx) + ":" + (cy + dy)] || []) { const n=graph.nodes[id]; const dist=Math.hypot(n.lon-lon,n.lat-lat); if(dist<d){d=dist;best=id;} }
    } else {
      for (const n of Object.values(graph.nodes)) { const dist=Math.hypot(n.lon-lon,n.lat-lat); if(dist<d){d=dist;best=n.id;} }
    }
    return best ? { id: best, distanceKm: d } : null;
  }
  function nearestSegments(graph, lon, lat, maxMeters=80, heading=null, limit=8) {
    if (!graph?.segments || !Number.isFinite(lon) || !Number.isFinite(lat) || Math.abs(lon) > 180 || Math.abs(lat) > 90 ||
        !Number.isFinite(maxMeters) || maxMeters < 0 || maxMeters > 10000 || !Number.isFinite(limit) || limit <= 0) return [];
    limit = Math.min(100, Math.floor(limit));
    const size=graph.segmentCellSize||0.005,cx=Math.floor(lon/size),cy=Math.floor(lat/size),candidates=new Set();
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      for (const s of graph.segments[(cx + dx) + ":" + (cy + dy)] || []) candidates.add(s);
    }
    const found=[];
    for(const s of candidates){const a=graph.nodes[s.from],b=graph.nodes[s.to];if(!a||!b)continue;const distanceM=Math.hypot((a.lon-lon)*100000,(a.lat-lat)*100000);if(distanceM<=maxMeters)found.push({edge:s.edge,distanceM});}
    found.sort((a, b) => a.score - b.score);
    return found.slice(0,limit);
  }
  return { toGraph, nearest, nearestSegments };
})();
