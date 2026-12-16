'use strict';
const assert = require('node:assert/strict');

function validateResumeResponse(response, request) {
  if (!response || response.status !== 206) return {ok:false, reason:'status_not_partial'};
  const contentRange = response.headers.get('content-range');
    const match = contentRange && new RegExp("^bytes ([0-9]+)-([0-9]+)/([0-9]+)$").exec(contentRange);
  if (!match) return {ok:false, reason:'content_range_invalid'};
  const start = Number(match[1]), end = Number(match[2]), total = Number(match[3]);
  if (start !== request.start || end !== request.end || total !== request.total) {
    return {ok:false, reason:'content_range_mismatch'};
  }
  const validator = request.validator;
  if (!validator || !['etag','last-modified'].includes(validator.type) || !validator.value) {
    return {ok:false, reason:'validator_missing'};
  }
  const actual = response.headers.get(validator.type);
  if (actual !== validator.value) return {ok:false, reason:'validator_mismatch'};
  const bytes = Number(response.headers.get('content-length'));
  if (!Number.isSafeInteger(bytes) || bytes !== end - start + 1) return {ok:false, reason:'length_mismatch'};
  return {ok:true,start,end,total,bytes};
}
function make(status, headers) {
  return {status, headers:{get:key => headers[key] ?? null}};
}
const request = {
  start:8388608,end:12582911,total:98985992,
  validator:{type:'etag',value:'"v1"'}
};
assert.deepEqual(
  validateResumeResponse(make(206, {
    'content-range':'bytes 8388608-12582911/98985992',
    etag:'"v1"','content-length':'4194304'
  }), request),
  {ok:true,start:8388608,end:12582911,total:98985992,bytes:4194304}
);
assert.equal(validateResumeResponse(make(200, {}), request).reason, 'status_not_partial');
assert.equal(validateResumeResponse(make(206, {
  'content-range':'bytes 0-4194303/98985992',etag:'"v1"','content-length':'4194304'
}), request).reason, 'content_range_mismatch');
assert.equal(validateResumeResponse(make(206, {
  'content-range':'bytes 8388608-12582911/98985993',etag:'"v1"','content-length':'4194304'
}), request).reason, 'content_range_mismatch');
assert.equal(validateResumeResponse(make(206, {
  'content-range':'bytes 8388608-12582911/98985992',etag:'"v2"','content-length':'4194304'
}), request).reason, 'validator_mismatch');
assert.equal(validateResumeResponse(make(206, {
  'content-range':'bytes 8388608-12582911/98985992','content-length':'4194304'
}), request).reason, 'validator_mismatch');
assert.equal(validateResumeResponse(make(206, {
  'content-range':'bytes 8388608-12582911/98985992',etag:'"v1"','content-length':'4194303'
}), request).reason, 'length_mismatch');
assert.equal(validateResumeResponse(make(206, {
  'content-range':'bytes 8388608-12582911/98985992','content-length':'4194304'
}), {...request,validator:null}).reason, 'validator_missing');
console.log('PASS: PMTiles resume response contract fails closed on status, Content-Range, total size, validators and body length');
