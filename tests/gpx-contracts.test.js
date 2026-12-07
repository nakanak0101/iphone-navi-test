import assert from "node:assert/strict";
const ns = "http://www.topografix.com/GPX/1/1";
const esc = s => String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/\x27/g,"&apos;");
const unesc = s => s.replace(/&amp;/g,"&").replace(/&lt;/g,"<").replace(/&gt;/g,">").replace(/&quot;/g,'"').replace(/&apos;/g,"\x27");
const coord = (a,b) => Number.isFinite(a) && a>=-90 && a<=90 && Number.isFinite(b) && b>=-180 && b<=180;
const exportTrack = t => {
 if (!Array.isArray(t?.segments) || !t.segments.some(s=>s.length)) throw Error("empty track");
 const name = t.name == null ? "" : "<name>"+esc(t.name)+"</name>";
 const segs = t.segments.filter(s=>s.length).map(s=>"<trkseg>"+s.map(p=>{
  if (!coord(p.lat,p.lon)) throw Error("coordinate");
  if (!Number.isFinite(p.time)) throw Error("timestamp");
  const ele=Number.isFinite(p.ele)?"<ele>"+p.ele+"</ele>":"";
  return '<trkpt lat="'+p.lat+'" lon="'+p.lon+'">'+ele+"<time>"+new Date(p.time).toISOString()+"</time></trkpt>";
 }).join("")+"</trkseg>").join("");
 return '<?xml version="1.0" encoding="UTF-8"?>'+"<gpx version=\"1.1\" creator=\"iPhone NAVI\" xmlns=\""+ns+"\"><trk>"+name+segs+"</trk></gpx>";
};
// Restricted fixture reader for documents emitted by exportTrack; not the production XML parser.
const importTrack = (x,limit=1e6,max=100000) => {
 if (typeof x!=="string" || x.length>limit) throw Error("size");
 if (/<!DOCTYPE|<!ENTITY/i.test(x)) throw Error("DTD");
 if (!x.includes(ns) || !/<gpx[^>]*version="1\.1"/.test(x)) throw Error("version");
 const n=x.match(/<name>(.*?)<\/name>/); const name=n?unesc(n[1]):"";
 let count=0; const segments=[];
 for (const s of x.matchAll(/<trkseg>(.*?)<\/trkseg>/g)) {
  const points=[];
  for (const m of s[1].matchAll(/<trkpt lat="([^"]+)" lon="([^"]+)">([\s\S]*?)<\/trkpt>/g)) {
   if (++count>max) throw Error("point limit");
   const lat=Number(m[1]),lon=Number(m[2]); if (!coord(lat,lon)) throw Error("coordinate");
   const tm=m[3].match(/<time>(.*?)<\/time>/); if (!tm || !/(Z|[+-]\d\d:\d\d)$/.test(tm[1]) || !Number.isFinite(Date.parse(tm[1]))) throw Error("time");
   const p={lat,lon,time:Date.parse(tm[1])}; const e=m[3].match(/<ele>(.*?)<\/ele>/);
   if (e) {p.ele=Number(e[1]); if(!Number.isFinite(p.ele)) throw Error("elevation");}
   if(points.length && p.time<=points[points.length-1].time) throw Error("order");
   points.push(p);
  }
  if(points.length) segments.push(points);
 }
 if(!segments.length) throw Error("empty"); return {name,segments};
};
const src={name:'Family & <Drive> "A"',segments:[[
 {lat:35.681236,lon:139.767125,time:1760000000123,ele:12.5},
 {lat:35.6813,lon:139.7672,time:1760000001123}],
 [{lat:35.7,lon:139.8,time:1760000100123,ele:-2}]]};
const xml=exportTrack(src);
assert.match(xml,/version="1\.1"/); assert.match(xml,/Family &amp; &lt;Drive&gt; &quot;A&quot;/);
assert.equal((xml.match(/<trkseg>/g)||[]).length,2);
const got=importTrack(xml); assert.equal(got.name,src.name); assert.deepEqual(got.segments.map(s=>s.length),[2,1]);
for(let s=0;s<src.segments.length;s++) for(let i=0;i<src.segments[s].length;i++) assert.deepEqual(got.segments[s][i],src.segments[s][i]);
assert.throws(()=>importTrack(xml.replace('lat="35.681236"','lat="95"')),/coordinate/);
assert.throws(()=>importTrack(xml.replace("<?xml",'<!DOCTYPE gpx [<!ENTITY x SYSTEM "file:///etc/passwd">]><?xml')),/DTD/);
assert.throws(()=>importTrack(xml,12),/size/);
assert.throws(()=>importTrack(exportTrack({segments:[[{lat:0,lon:0,time:2},{lat:0,lon:0,time:1}]]})),/order/);
assert.throws(()=>exportTrack({segments:[[{lat:NaN,lon:0,time:0}]]}),/coordinate/);
console.log("gpx-contracts: PASS");