import assert from "node:assert/strict";
import {createOrientationController,normalizeBearing,smoothBearing,magneticToTrueBearing,safariCompassEventToTrueHeading,requestSafariAbsoluteCompassPermission} from "../experiments/navigation-orientation.js";
const now=10000;
assert.equal(normalizeBearing(360),0);assert.equal(normalizeBearing(-1),359);assert.equal(smoothBearing(359,1,.5),0);
assert.equal(magneticToTrueBearing(7.8,-7.8),0);
assert.equal(magneticToTrueBearing(0,-7.8),352.2);
assert.equal(magneticToTrueBearing(350,15),5);
assert.equal(safariCompassEventToTrueHeading(
  {webkitCompassHeading:7.8,webkitCompassAccuracy:3,alpha:90},
  {declinationDeg:-7.8,timestampMs:now,maxAccuracyDeg:10}
).degrees,0);
assert.equal(safariCompassEventToTrueHeading(
  {webkitCompassHeading:-1,webkitCompassAccuracy:3,alpha:90},
  {declinationDeg:-7.8,timestampMs:now}
),null);
assert.equal(safariCompassEventToTrueHeading(
  {webkitCompassHeading:30,webkitCompassAccuracy:-1},
  {declinationDeg:0,timestampMs:now}
),null);
assert.equal(safariCompassEventToTrueHeading(
  {webkitCompassHeading:30,webkitCompassAccuracy:50},
  {declinationDeg:0,timestampMs:now,maxAccuracyDeg:45}
),null);
assert.equal(safariCompassEventToTrueHeading(
  {webkitCompassHeading:30,webkitCompassAccuracy:2,alpha:90},
  {declinationDeg:NaN,timestampMs:now}
),null);
let permissionCalls=0,permissionWasRequestedSynchronously=false;
function FakeDeviceOrientationEvent() {}
FakeDeviceOrientationEvent.requestPermission=(absolute)=>{
  permissionCalls++;
  permissionWasRequestedSynchronously=absolute===true;
  return Promise.resolve("granted");
};
const permissionPromise=requestSafariAbsoluteCompassPermission(FakeDeviceOrientationEvent);
assert.equal(permissionWasRequestedSynchronously,true);
assert.equal(await permissionPromise,"granted");
assert.equal(permissionCalls,1);
assert.equal(await requestSafariAbsoluteCompassPermission({}),"unavailable");
function LegacyOrientationEvent() {}
assert.equal(await requestSafariAbsoluteCompassPermission(LegacyOrientationEvent),"not-required");


const filtered=createOrientationController({mode:"heading-up",follow:true,smoothingAlpha:.5});
assert.equal(filtered.resolve({heading:{degrees:359,timestampMs:now,accuracyDeg:1},nowMs:now}).bearingDeg,359);
assert.equal(filtered.resolve({heading:{degrees:1,timestampMs:now,accuracyDeg:1},nowMs:now}).bearingDeg,0);
assert.equal(filtered.resolve({heading:{degrees:10,timestampMs:now,accuracyDeg:1},nowMs:now}).bearingDeg,5);
assert.equal(filtered.resolve({heading:{degrees:90,timestampMs:now-9000,accuracyDeg:1},nowMs:now}).bearingDeg,5);
assert.throws(()=>createOrientationController({smoothingAlpha:1.1}),/smoothingAlpha/);
const c=createOrientationController({mode:"north-up",follow:true});
assert.equal(c.resolve({heading:{degrees:90,timestampMs:now,accuracyDeg:1},nowMs:now}).bearingDeg,0);
c.setMode("heading-up");assert.equal(c.resolve({heading:{degrees:90,timestampMs:now-100,accuracyDeg:2},nowMs:now}).bearingDeg,90);
assert.equal(c.resolve({heading:{degrees:180,timestampMs:now-9000,accuracyDeg:2},nowMs:now}).bearingDeg,90);
c.manualRotate();assert.equal(c.resolve({heading:{degrees:100,timestampMs:now,accuracyDeg:1},nowMs:now}).cameraRotate,false);
c.recenter();assert.equal(c.snapshot().mode,"heading-up");
const resumed=c.resolve({heading:{degrees:100,timestampMs:now,accuracyDeg:1},nowMs:now});
assert.equal(resumed.cameraRotate,true);
c.setMode("course-up");
assert.equal(c.resolve({course:{degrees:200,timestampMs:now,accuracyDeg:1},speedMps:.5,gpsAccuracyM:5,nowMs:now}).bearingDeg,resumed.bearingDeg);
assert.equal(c.resolve({course:{degrees:200,timestampMs:now,accuracyDeg:1},speedMps:5,gpsAccuracyM:50,nowMs:now}).bearingDeg,resumed.bearingDeg);
assert.equal(c.resolve({course:{degrees:200,timestampMs:now,accuracyDeg:1},speedMps:5,gpsAccuracyM:5,nowMs:now}).bearingDeg,200);
console.log("navigation-orientation: PASS");
