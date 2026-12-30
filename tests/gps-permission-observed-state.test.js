"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const app=fs.readFileSync(process.argv[2],"utf8");

function extract(start,end){
  const a=app.indexOf(start),b=app.indexOf(end,a+start.length);
  assert.ok(a>=0&&b>a,"source block missing: "+start);
  return app.slice(a,b);
}

let now=200000;
class FakeDate extends Date {
  constructor(...args){super(...(args.length?args:[now]));}
  static now(){return now;}
}
const diagnostics=new Map(), statuses=[];
let stops=0, starts=0;
const context={
  Date:FakeDate,Number,Math,Object,Array,String,Promise,Error,JSON,Set,Map,
  stageDiagnostics:{setProbe(group,key,value){diagnostics.set(group+"."+key,value);}},
  NaviDiagnostics:{measure(_s,fn){return fn();},measureAsync(_s,fn){return fn();},setProbe(group,key,value){diagnostics.set(group+"."+key,value);}},
  graph:{region:null},
  NaviMapLibre:{isReady(){return false;},setGpsFollowEnabled(){},resetUserInteraction(){},centerOnGps(){return false;}},
  NaviGPS:{start(){starts++;return true;},stop(){stops++;}},
  handleGpsPosition(){},handleGpsWatchError(){},
  NaviNavigation:{createProgressMonitor(){return {};},makeFilter(){return {reset(){},push(){return {accepted:true};}};}},
  gpsFilter:{reset(){}},
  progressMonitor:{},
  gpsPermissionDenied:false,
  gpsPermissionApiState:"unknown",
  watching:false,userWantsGps:false,gpsState:"idle",
  safeModeGpsFollowEnabled:false,
  gpsLastActivityAt:0,gpsWatchStartedAt:0,gpsLastWatchdogRestartAt:0,gpsWatchdogTimer:null,
  GPS_WATCHDOG_INTERVAL_MS:5000,GPS_WATCHDOG_STALE_MS:20000,GPS_WATCHDOG_RESTART_LIMIT_MS:30000,
  GPS_PERMISSION_GUIDANCE:"位置情報が許可されていません",
  startGpsWatchdog(){},stopGpsWatchdog(){},
  refreshGpsPermissionDiagnostic(){return Promise.resolve();},
  updateGpsControls(){},setGpsState(value){context.gpsState=value;},
  status(value){statuses.push(value);},
  document:{visibilityState:"visible"},
  $(){return {disabled:false};},
  navigator:{userAgent:"Mozilla/5.0 (iPhone; CPU iPhone OS 27_2_1 like Mac OS X)"},
};
context.window=context;
vm.createContext(context);

const top=extract("  const gpsDiagnosticState = {","  async function refreshGpsPermissionDiagnostic()");
const watchError=extract("  function handleGpsWatchError(error) {","  function startGpsWatch(options = {}) {");
const start=extract("  function startGpsWatch(options = {}) {","  function stopGpsWatch(announce = true) {");
const locate=extract("  function locateCurrentPosition() {","  function recordGpsWatchSignal(filtered) {");
vm.runInContext(top+"\n"+watchError+"\n"+start+"\n"+locate,context);

const diagnostic=()=>vm.runInContext("gpsDiagnosticState",context);

// API denied must not stop an already active watch or claim actual denial.
context.watching=true;
context.userWantsGps=true;
vm.runInContext('applyGpsPermissionState("denied")',context);
assert.equal(context.watching,true);
assert.equal(stops,0);
assert.equal(diagnostic().permission,"prompt");
assert.equal(diagnostic().permissionApi,"denied");

// A real accepted Geolocation fix overrides the stale API hint and records mismatch.
vm.runInContext('recordGpsDiagnostic({timestamp:Date.now(),accuracy:6},{accepted:true})',context);
assert.equal(diagnostic().permission,"granted");
assert.equal(diagnostic().permissionMismatch,true);
assert.equal(diagnostic().accepted,1);

// Only a real Geolocation code 1 marks observed permission denied and stops the watch.
vm.runInContext('handleGpsWatchError({code:1})',context);
assert.equal(context.watching,false);
assert.equal(diagnostic().permission,"denied");
assert.equal(diagnostic().lastErrorCode,1);
assert.equal(stops,1);

// API=denied still allows one real request, then rate-limits a second request for 10 seconds.
context.gpsLastPermissionAttemptAt=0;
context.watching=false;
context.userWantsGps=true;
assert.equal(vm.runInContext('startGpsWatch({userInitiated:true})',context),true);
assert.equal(starts,1);
vm.runInContext('handleGpsWatchError({code:1})',context);
now+=5000;
assert.equal(vm.runInContext('startGpsWatch({userInitiated:true})',context),false);
assert.equal(starts,1);
now+=5000;
assert.equal(vm.runInContext('startGpsWatch({userInitiated:true})',context),true);
assert.equal(starts,2);

// A granted Permissions API change still resumes a watch when the user wants GPS.
context.watching=false;
context.userWantsGps=true;
vm.runInContext('applyGpsPermissionState("granted")',context);
assert.equal(context.watching,true);
assert.equal(starts,3);

// Event history is limited to ten fixed-schema, location-free records.
for(let i=0;i<12;i++)vm.runInContext('recordGpsEvent("filtered")',context);
const events=diagnostic().recentEvents;
assert.equal(events.length,10);
for(const event of events){
  assert.deepEqual(Object.keys(event).sort(),["ageSec","code","kind"]);
  assert.ok(["request","fix","filtered","error","permission","stop","watchdog"].includes(event.kind));
  assert.ok(Number.isSafeInteger(event.ageSec));
  assert.ok(event.code===null||[1,2,3].includes(event.code));
}
assert.equal(JSON.stringify(events).includes("140.1"),false);
console.log("PASS: Permissions API denied is advisory; accepted GPS is authoritative; code 1 alone denies; ◎ retry throttles; granted resumes; 10-event privacy-safe ring buffer");
