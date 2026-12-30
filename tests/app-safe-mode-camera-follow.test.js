"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const source=fs.readFileSync(process.argv[2],"utf8");
function extract(a,b){
  const start=source.indexOf(a),end=source.indexOf(b,start+a.length);
  assert.ok(start>=0&&end>start,"source boundary missing: "+a);
  return source.slice(start,end);
}
const helpers=extract("  function setGpsState(nextState)","  function handleGpsPosition(raw){");
const handler=extract("  function handleGpsPosition(raw){","  function startDemo(){");
function harness(graphRegion=null){
  const calls=[],statuses=[],centers=[],followChanges=[];
  const elements={speed:{textContent:""},stopGpsBtn:{disabled:false},
    gpsWatchStatus:{textContent:""},locateBtn:{setAttribute(name,value){this[name]=value;}}};
  const h={interacted:false,followEnabled:false};
  const context={
    watching:false,safeModeGpsFollowEnabled:graphRegion===null,gpsPermissionDenied:false,
    gpsState:"active",userWantsGps:true,gpsPermissionApiState:"granted",
    gpsPermissionObject:null,gpsPermissionChangeHandler:null,
    gpsLastActivityAt:0,gpsWatchStartedAt:0,gpsLastWatchdogRestartAt:0,gpsWatchdogTimer:null,
    GPS_WATCHDOG_INTERVAL_MS:5000,GPS_WATCHDOG_STALE_MS:20000,
    GPS_WATCHDOG_RESTART_LIMIT_MS:30000,
    GPS_PERMISSION_GUIDANCE:"位置情報が許可されていません",
    gpsDiagnosticState:{state:"active",callbacks:0,accepted:0,rejected:0},
    document:{visibilityState:"visible",addEventListener(){}},
    setInterval(){return 1;},clearInterval(){},
    gpsFilter:{reset(){},push(raw){return {accepted:true,position:{...raw}};}},
    graph:{region:graphRegion},activeRoute:null,activeRouteGraph:null,progressMonitor:{},
    stageDiagnostics:{measure(_name,fn){return fn();},refreshGpsDiagnostics(){}},
    NaviOSMGraph:{nearestSegments(){return [];}},
    NaviMapLibre:{
      isReady(){return true;},
      hasUserInteractedWithMap(){return h.interacted;},
      setGps(...args){calls.push(args);},
      setGpsFollowEnabled(value){h.followEnabled=!!value;followChanges.push(!!value);},
      resetUserInteraction(){h.interacted=false;},
      centerOnGps(options){centers.push(options);return true;}
    },
    NaviMap:{setPosition(){}},
    NaviNavigation:{createProgressMonitor(){return {};}},
    NaviGPS:{start(){return true;},stop(){}},
    recordGpsEvent(){},recordGpsDiagnostic(){},recordGpsDiagnosticError(){},refreshGpsPermissionDiagnostic(){},
    publishGpsProbeState(){},updateGpsControls(){},
    $:id=>elements[id]||(elements[id]={textContent:"",disabled:false}),
    status(message){statuses.push(message);},
    Date,Math,Number,String,Object,Array,JSON,Promise,Error
  };
  vm.createContext(context);
  vm.runInContext(helpers+"\n"+handler,context);
  return {context,h,calls,statuses,centers,followChanges,elements};
}
const sample={lon:140.1,lat:35.6,accuracy:6,speed:8,heading:90,timestamp:Date.now()};

// Safe Mode follows every accepted fix until a user-originated map gesture.
{
  const x=harness();
  assert.equal(x.context.startGpsWatch(), true);
  assert.equal(x.h.followEnabled, true);
  x.context.handleGpsPosition(sample);
  x.context.handleGpsPosition({...sample,timestamp:sample.timestamp+1000});
  assert.equal(x.calls.length,2);
  assert.equal(x.calls[0][4].center,true);
  assert.equal(x.calls[1][4].center,true,"second and later GPS fixes must keep the map centered");

  x.h.interacted=true;
  x.context.handleGpsPosition({...sample,timestamp:sample.timestamp+2000});
  assert.equal(x.calls[2][4].center,false,"manual pan/zoom pauses camera follow");
  assert.equal(x.h.followEnabled,true,"follow capability remains enabled while paused by gesture");

  // ◎ resets the interaction latch, recenters and resumes future automatic following.
  x.context.locateCurrentPosition();
  assert.equal(x.h.interacted,false);
  assert.equal(x.centers.length,1);
  assert.equal(x.h.followEnabled,true);
  x.context.handleGpsPosition({...sample,timestamp:sample.timestamp+3000});
  assert.equal(x.calls[3][4].center,true,"GPS follow resumes after ◎");
}

// Explicit stop and permission denial must turn Safe Mode follow off.
{
  const x=harness();
  x.context.startGpsWatch();
  x.context.stopGpsWatch(false);
  assert.equal(x.h.followEnabled,false);
  assert.equal(x.context.safeModeGpsFollowEnabled,false);
}
{
  const x=harness();
  x.context.startGpsWatch();
  x.context.handleGpsWatchError({code:1});
  assert.equal(x.h.followEnabled,false);
  assert.equal(x.context.safeModeGpsFollowEnabled,false);
}

// Normal regional route mode keeps its original four-argument setGps call.
{
  const x=harness("chiba");
  x.context.startGpsWatch();
  x.context.handleGpsPosition(sample);
  assert.equal(x.calls.length,1);
  assert.equal(x.calls[0].length,4);
}

console.log("PASS: Safe Mode centers every accepted fix; user gesture pauses; ◎ resumes; stop/permission denial disable follow; normal region call unchanged");
