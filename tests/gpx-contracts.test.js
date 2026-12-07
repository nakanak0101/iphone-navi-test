import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { writeFileSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const ns = "http://www.topografix.com/GPX/1/1";
const esc = s => String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/\x27/g,"&apos;");
const unesc = s => s.replace(/&amp;/g,"&").replace(/&lt;/g,"<").replace(/&gt;/g,">").replace(/&quot;/g,'"').replace(/&apos;/g,"\x27");
const validCoord = (a,b) => Number.isFinite(a)&&a>=-90&&a<=90&&Number.isFinite(b)&&b>=-180&&b<=180;
const exportTrack = t => {
 if(!Array.isArray(t?.segments)||!t.segments.some(s=>s.length)) throw Error("empty track");
 const name=t.name==null?"":"<name>"+esc(t.name)+"</name>";
 const body=t.segments.filter(s=>s.length).map(s=>"<trkseg>"+s.map(p=>{
  if(!validCoord(p.lat,p.lon)) throw Error("coordinate");
  if(!Number.isFinite(p.time)) throw Error("timestamp");
  const ele=Number.isFinite(p.ele)?"<ele>"+p.ele+"</ele>":"";
  return '<trkpt lat="'+p.lat+'" lon="'+p.lon+'">'+ele+"<time>"+new Date(p.time).toISOString()+"</time></trkpt>";
 }).join("")+"</trkseg>").join("");
 return '<?xml version="1.0" encoding="UTF-8"?>'+"<gpx version=\"1.1\" creator=\"iPhone NAVI\" xmlns=\""+ns+"\"><trk>"+name+body+"</trk></gpx>";
};
// Use Python standard-library XML parser for fixture tests, rejecting DTD/entity declarations first.
const importTrack = (xml,{maxChars=1000000,maxPoints=100000}={}) => {
 if(typeof xml!=="string"||xml.length>maxChars) throw Error("size");
 if(/<!DOCTYPE|<!ENTITY/i.test(xml)) throw Error("DTD/entity");
 const dir=mkdtempSync(join(tmpdir(),"gpx-fixture-"));
 try {
  const input=join(dir,"input.gpx"); writeFileSync(input,xml,"utf8");
  const py = `import sys, json, xml.etree.ElementTree as ET\nfrom datetime import datetime\nns={"g":"http://www.topografix.com/GPX/1/1"}\nroot=ET.parse(sys.argv[1]).getroot()\nif root.tag!="{http://www.topografix.com/GPX/1/1}gpx" or root.attrib.get("version")!="1.1": raise ValueError("version")\ntrk=root.find("g:trk",ns)\nif trk is None: raise ValueError("track")\nname=trk.findtext("g:name",default="",namespaces=ns)\nsegments=[]; count=0\nfor seg in trk.findall("g:trkseg",ns):\n pts=[]\n for p in seg.findall("g:trkpt",ns):\n  count+=1\n  lat=float(p.attrib["lat"]); lon=float(p.attrib["lon"])\n  if not (-90<=lat<=90 and -180<=lon<=180): raise ValueError("coordinate")\n  ts=p.findtext("g:time",namespaces=ns)\n  if not ts: raise ValueError("time")\n  dt=datetime.fromisoformat(ts.replace("Z","+00:00"))\n  if dt.tzinfo is None: raise ValueError("timezone")\n  point={"lat":lat,"lon":lon,"time":int(dt.timestamp()*1000)}\n  el=p.findtext("g:ele",namespaces=ns)\n  if el is not None: point["ele"]=float(el)\n  if pts and point["time"]<=pts[-1]["time"]: raise ValueError("order")\n  pts.append(point)\n if pts: segments.append(pts)\nif count>int(sys.argv[2]): raise ValueError("point limit")\nif not segments: raise ValueError("empty")\nprint(json.dumps({"name":name,"segments":segments}))`;
  const script=join(dir,"parser.py"); writeFileSync(script,py,"utf8");
  const parsed=execFileSync("python3",[script,input,String(maxPoints)],{encoding:"utf8"});
  return JSON.parse(parsed);
 } finally { rmSync(dir,{recursive:true,force:true}); }
};

const src={name:'Family & <Drive> "A"',segments:[[
 {lat:35.681236,lon:139.767125,time:1760000000123,ele:12.5},
 {lat:35.6813,lon:139.7672,time:1760000001123}],
 [{lat:35.7,lon:139.8,time:1760000100123,ele:-2}]]};
const xml=exportTrack(src);
assert.match(xml,/version="1\.1"/);
assert.match(xml,/Family &amp; &lt;Drive&gt; &quot;A&quot;/);
assert.equal((xml.match(/<trkseg>/g)||[]).length,2);
const parsed=importTrack(xml);
assert.equal(parsed.name,src.name);
assert.deepEqual(parsed.segments.map(s=>s.length),[2,1]);
for(let s=0;s<src.segments.length;s++) for(let i=0;i<src.segments[s].length;i++) assert.deepEqual(parsed.segments[s][i],src.segments[s][i]);
assert.throws(()=>importTrack(xml.replace('lat="35.681236"','lat="95"')),/coordinate/);
assert.throws(()=>importTrack(xml.replace("<?xml",'<!DOCTYPE gpx [<!ENTITY x SYSTEM "file:///etc/passwd">]><?xml')),/DTD/);
assert.throws(()=>importTrack(xml,{maxChars:10}),/size/);
assert.throws(()=>importTrack(xml,{maxPoints:1}),/point limit/);
assert.throws(()=>exportTrack({segments:[[{lat:NaN,lon:0,time:0}]]}),/coordinate/);
const malformed=xml.replace("<time>","<time>not-a-time");
assert.throws(()=>importTrack(malformed),/time|Invalid isoformat/);
console.log("gpx-contracts: PASS");