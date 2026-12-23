const readonly = names => Object.fromEntries(names.split(/\s+/).filter(Boolean).map(name => [name, "readonly"]));

const ecmaGlobals = readonly(`Array ArrayBuffer Atomics BigInt BigInt64Array BigUint64Array Boolean DataView Date
  Error EvalError FinalizationRegistry Float32Array Float64Array Function Infinity Int8Array Int16Array
  Int32Array Intl JSON Map Math NaN Number Object Promise Proxy RangeError ReferenceError Reflect RegExp
  Set SharedArrayBuffer String Symbol SyntaxError TypeError URIError Uint8Array Uint8ClampedArray
  Uint16Array Uint32Array WeakMap WeakRef WeakSet decodeURI decodeURIComponent encodeURI encodeURIComponent
  escape eval isFinite isNaN parseFloat parseInt unescape globalThis`);

const browserGlobals = readonly(`window document navigator location localStorage sessionStorage caches self clients
  fetch Request Response Headers Blob File FileReader URL URLSearchParams AbortController DOMException
  DecompressionStream TextDecoder TextEncoder crypto indexedDB performance console setTimeout clearTimeout
  setInterval clearInterval requestAnimationFrame cancelAnimationFrame queueMicrotask alert confirm prompt
  MutationObserver Event CustomEvent Element HTMLElement HTMLDialogElement Image ImageData URLSearchParams
  BroadcastChannel Worker MessageChannel ResizeObserver IntersectionObserver devicePixelRatio SpeechSynthesisUtterance`);

const libraryGlobals = readonly(`pmtiles maplibregl basemaps`);

const naviGlobals = readonly(`NaviMap NaviMapLibre NaviOSMGraph NaviGraph NaviRouter NaviNavigation NaviGPS NaviStorage
  NaviDataManager NaviVoice NaviCamera NaviDiagnostics NAVI_BUILD_ID`);

export default [{
  files: ["**/*.js"],
  languageOptions: {
    ecmaVersion: "latest",
    sourceType: "script",
    globals: { ...ecmaGlobals, ...browserGlobals, ...libraryGlobals, ...naviGlobals }
  },
  rules: { "no-undef": "error" }
}];
