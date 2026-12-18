"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node router-surface-probe.test.js <app-dir>");
const routerPath = path.join(appDir, "js/router.js");
const graphPath = path.join(appDir, "js/osm-graph.js");
assert(fs.existsSync(routerPath), "V1.6.1 archive must contain js/router.js");
assert(fs.existsSync(graphPath), "V1.6.1 archive must contain js/osm-graph.js");

const window = {};
const context = {
  window, console, Math, Map, Set, Object, Number, String, Array, Error, TypeError,
  performance, setTimeout, clearTimeout, Promise
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(graphPath, "utf8"), context, { filename: graphPath });
vm.runInContext(fs.readFileSync(routerPath, "utf8"), context, { filename: routerPath });

const router = window.NaviRouter || context.NaviRouter;
const graphApi = window.NaviOSMGraph || context.NaviOSMGraph;
assert(router, "router.js must expose NaviRouter");
assert(graphApi, "osm-graph.js must expose NaviOSMGraph");

const routerMethods = Object.keys(router).filter(k => typeof router[k] === "function").sort();
const graphMethods = Object.keys(graphApi).filter(k => typeof graphApi[k] === "function").sort();
const source = fs.readFileSync(routerPath, "utf8");
const evidence = {
  hasFindPath: typeof router.findPath === "function",
  hasPathStats: typeof router.pathStats === "function",
  hasPrepareGraph: typeof router.prepareGraph === "function",
  sourceMentionsMaxVisitedStates: /maxVisitedStates|maxExpandedStates|maxSearchStates/.test(source),
  sourceMentionsAbortSignal: /AbortSignal|signal\.aborted|throwIfAborted/.test(source),
  sourceMentionsDeadline: /deadline|timeBudget|maxDuration|timeoutMs/.test(source),
  sourceMentionsRetry: /retry|fallback|budgetExceeded|searchBudgetExceeded/i.test(source)
};

console.log(JSON.stringify({
  pass: true,
  archiveVersion: fs.readFileSync(path.join(appDir,"VERSION.txt"),"utf8").trim(),
  routerMethods,
  graphMethods,
  evidence,
  note: "API/source surface probe only. No route search was run and no production behavior is changed."
}, null, 2));
assert(evidence.hasFindPath, "production router must expose findPath for the next controlled route benchmark");
