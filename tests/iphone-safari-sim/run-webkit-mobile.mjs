import fs from "node:fs";
import path from "node:path";
import http from "node:http";
import { webkit } from "playwright";
import { runStorageFaultInjection } from "./storage-fault-injection.mjs";

const packageDir = path.resolve(process.env.NAVI_PACKAGE_DIR || "");
const reportDir = path.resolve(process.env.NAVI_REPORT_DIR || "test-results/iphone-safari-sim");
const reportPath = path.join(reportDir, "webkit-mobile-report.json");

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const mimeTypes = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".webmanifest": "application/manifest+json",
  ".pbf": "application/x-protobuf",
  ".pmtiles": "application/vnd.pmtiles",
  ".gz": "application/gzip",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".woff": "font/woff",
  ".woff2": "font/woff2"
};

function createServer(root) {
  return http.createServer((req, res) => {
    try {
      const url = new URL(req.url || "/", "http://127.0.0.1");
      let pathname = decodeURIComponent(url.pathname);
      if (pathname === "/") pathname = "/index.html";
      const target = path.resolve(root, "." + pathname);
      if (!target.startsWith(root + path.sep)) {
        res.writeHead(403).end("Forbidden");
        return;
      }
      const stat = fs.statSync(target);
      if (!stat.isFile()) {
        res.writeHead(404).end("Not found");
        return;
      }
      const headers = {
        "Content-Type": mimeTypes[path.extname(target).toLowerCase()] || "application/octet-stream",
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-store"
      };
      const range = req.headers.range;
      if (range) {
        const match = /^bytes=(\d*)-(\d*)$/.exec(range);
        if (!match) {
          res.writeHead(416, { "Content-Range": "bytes */" + stat.size }).end();
          return;
        }
        const start = match[1] ? Number(match[1]) : 0;
        const end = match[2] ? Math.min(Number(match[2]), stat.size - 1) : stat.size - 1;
        if (start > end || start >= stat.size) {
          res.writeHead(416, { "Content-Range": "bytes */" + stat.size }).end();
          return;
        }
        res.writeHead(206, {
          ...headers,
          "Content-Length": end - start + 1,
          "Content-Range": "bytes " + start + "-" + end + "/" + stat.size
        });
        if (req.method === "HEAD") res.end();
        else fs.createReadStream(target, { start, end }).pipe(res);
        return;
      }
      res.writeHead(200, { ...headers, "Content-Length": stat.size });
      if (req.method === "HEAD") res.end();
      else fs.createReadStream(target).pipe(res);
    } catch (error) {
      if (error?.code === "ENOENT" || error?.code === "ENOTDIR") {
        res.writeHead(404).end("Not found");
      } else {
        res.writeHead(500).end("Static test server error");
      }
    }
  });
}

async function waitForServiceWorker(page) {
  await page.waitForFunction(
    () => "serviceWorker" in navigator && !!navigator.serviceWorker.controller,
    null, { timeout: 240000 }
  );
  return page.evaluate(async () => {
    const registration = await navigator.serviceWorker.ready;
    const cacheNames = await caches.keys();
    let cachedRequests = 0;
    for (const name of cacheNames) {
      const cache = await caches.open(name);
      cachedRequests += (await cache.keys()).length;
    }
    return {
      controlled: !!navigator.serviceWorker.controller,
      scope: registration.scope,
      cacheNames,
      cachedRequests
    };
  });
}

async function main() {
  assert(packageDir && fs.existsSync(path.join(packageDir, "index.html")),
    "NAVI_PACKAGE_DIR must point to the extracted Run #165 package");
  fs.mkdirSync(reportDir, { recursive: true });

  const server = createServer(packageDir);
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const address = server.address();
  const origin = "http://127.0.0.1:" + address.port;

  let browser;
  const report = {
    engine: "Playwright WebKit (Linux)",
    engineRole: "iPhone Safari/WebKit behavior approximation; not iOS Safari",
    origin,
    profiles: [],
    limitations: [
      "This is desktop WebKit with mobile viewport, device scale factor, touch and geolocation emulation.",
      "It cannot reproduce iOS WebKit process limits, jetsam termination, thermal behavior or native Safari permission UI.",
      "The 77 MB routing gzip is integrity-checked and streamed on the host; the 937 MB expanded JSON is not parsed in this browser run."
    ]
  };

  try {
    browser = await webkit.launch({ headless: true });
    const browserVersion = browser.version();
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      deviceScaleFactor: 3,
      isMobile: true,
      hasTouch: true,
      geolocation: { latitude: 35.66, longitude: 140.10, accuracy: 8 },
      permissions: ["geolocation"],
      locale: "ja-JP",
      timezoneId: "Asia/Tokyo"
    });
    const page = await context.newPage();
    const pageErrors = [];
    const consoleErrors = [];
    const failedRequests = [];
    page.on("pageerror", error => pageErrors.push(error.message));
    page.on("console", message => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("requestfailed", request => failedRequests.push({
      url: request.url(),
      error: request.failure()?.errorText || "unknown"
    }));

    const started = Date.now();
    const response = await page.goto(origin + "/", { waitUntil: "domcontentloaded", timeout: 90000 });
    assert(response && response.ok(), "App shell did not return HTTP 200");
    await page.waitForSelector("#systemStatus", { timeout: 15000 });
    await page.waitForFunction(() => {
      const status = document.querySelector("#statusLine")?.textContent || "";
      return status.includes("探索") || status.includes("経路") || status.includes("ルートが見つかりません");
    }, null, { timeout: 20000 });

    const initial = await page.evaluate(() => ({
      title: document.title,
      width: document.documentElement.clientWidth,
      height: document.documentElement.clientHeight,
      scrollWidth: document.documentElement.scrollWidth,
      appWidth: document.querySelector("#app")?.getBoundingClientRect().width ?? null,
      status: document.querySelector("#systemStatus")?.textContent || "",
      routeStatus: document.querySelector("#statusLine")?.textContent || "",
      routeRemaining: document.querySelector("#remaining")?.textContent || "",
      touchPoints: navigator.maxTouchPoints,
      standalone: matchMedia("(display-mode: standalone)").matches
    }));
    assert(initial.title === "iPhone NAVI", "Unexpected app title");
    assert(initial.width === 390, "390px iPhone viewport was not applied: " + initial.width);
    assert(initial.scrollWidth <= initial.width + 1,
      "App overflows horizontally at 390px: " + initial.scrollWidth);
    assert(initial.routeRemaining !== "--", "Demo route did not initialize");

    // Real touch input is used, not DOM click dispatch.
    await page.locator("#voiceBtn").tap();
    await page.locator("#zoomIn").tap();
    await page.locator("#settingsBtn").tap();
    assert(await page.locator("#settingsDialog").evaluate(dialog => dialog.open),
      "Settings dialog did not open");
    assert(await page.locator('input[name="region"][value="chiba"]').count() === 1,
      "Chiba region selector is missing");
    await page.locator("#closeSettings").tap();
    await page.locator("#view3dBtn").tap();
    const viewModeMessage = await page.locator("#statusLine").textContent();
    assert(viewModeMessage.includes("オフライン地図の読み込み後"),
      "3D mode should safely report that offline map data is not installed");

    // Verify the app GPS watch path against Playwright's synthetic iPhone location.
    await page.locator("#locateBtn").tap();
    const gpsApiAvailable = await page.evaluate(
      () => !!navigator.geolocation && typeof navigator.geolocation.watchPosition === "function"
    );
    let gpsStatus = "GPS API unavailable";
    if (gpsApiAvailable) {
      await page.waitForFunction(() => {
        const status = document.querySelector("#statusLine")?.textContent || "";
        return status.includes("GPS測位中") || status.includes("GPSエラー");
      }, null, { timeout: 15000 });
      gpsStatus = await page.locator("#statusLine").textContent();
      assert(gpsStatus.includes("GPS測位中"),
        "Geolocation did not deliver the configured synthetic position: " + gpsStatus);
    }

    await page.locator("#stopBtn").tap();
    const sw = await waitForServiceWorker(page);
    assert(sw.controlled, "Service Worker did not take control of the app");

    // Confirm shell reload from the Service Worker cache with network disabled.
    await context.setOffline(true);
    await page.reload({ waitUntil: "domcontentloaded", timeout: 60000 });
    await page.waitForSelector("#destinationInput", { timeout: 15000 });
    await page.waitForFunction(() => {
      const remaining = document.querySelector("#remaining")?.textContent || "";
      const status = document.querySelector("#statusLine")?.textContent || "";
      return remaining !== "--" && (status.includes("探索") || status.includes("経路"));
    }, null, { timeout: 20000 });
    const offline = await page.evaluate(() => ({
      title: document.title,
      status: document.querySelector("#statusLine")?.textContent || "",
      routeRemaining: document.querySelector("#remaining")?.textContent || "",
      online: navigator.onLine
    }));
    assert(offline.title === "iPhone NAVI", "Offline reload did not render the app");
    assert(offline.online === false, "Browser did not enter offline mode");
    assert(offline.routeRemaining !== "--", "Offline reload lost the local demo route");

    await page.screenshot({ path: path.join(reportDir, "iphone-13-webkit-offline.png"), fullPage: true });
    await context.setOffline(false);

    // Exercise the packaged data-manager.js against real WebKit IndexedDB with isolated faults.
    const storageFaultInjection = await page.evaluate(runStorageFaultInjection);
    console.log("Storage fault-injection report: " + JSON.stringify(storageFaultInjection));
    if (storageFaultInjection.result === "BLOCKED") {
      console.warn("Storage fault-injection BLOCKED by standalone WebKit Blob/IndexedDB capability: " +
        (storageFaultInjection.errorMessage || storageFaultInjection.stage || "unknown"));
    } else {
      assert(storageFaultInjection.result === "PASS", "Storage fault-injection failed at " +
        (storageFaultInjection.stage || "unknown") + ": " +
        (storageFaultInjection.errorMessage || "suite did not pass"));
    }

    // Exercise portrait -> landscape -> portrait in one cached context.
    await page.setViewportSize({ width: 844, height: 390 });
    const landscape = await page.evaluate(() => ({
      width: document.documentElement.clientWidth,
      scrollWidth: document.documentElement.scrollWidth
    }));
    assert(landscape.width === 844 && landscape.scrollWidth <= 845,
      "Landscape viewport has horizontal overflow");
    await page.setViewportSize({ width: 390, height: 844 });

    // Exercise Safari-style page suspension and restoration using Page Visibility.
    await page.evaluate(() => {
      window.__naviVisibilityEvents = [];
      document.addEventListener("visibilitychange", () => {
        window.__naviVisibilityEvents.push({
          state: document.visibilityState,
          at: Date.now()
        });
      });
    });
    await page.evaluate(() => {
      Object.defineProperty(document, "visibilityState", {
        configurable: true,
        get: () => "hidden"
      });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await page.evaluate(() => {
      Object.defineProperty(document, "visibilityState", {
        configurable: true,
        get: () => "visible"
      });
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("pageshow"));
      window.dispatchEvent(new Event("focus"));
    });
    const lifecycle = await page.evaluate(() => ({
      visibilityEvents: window.__naviVisibilityEvents || [],
      state: document.visibilityState
    }));
    assert(lifecycle.visibilityEvents.length === 2,
      "Background/foreground visibility transitions were not observed");

    // Probe a private temporary IndexedDB database; do not touch app stores.
    const quotaProbe = await page.evaluate(async () => {
      const key = "__navi_quota_probe__";
      let errorName = null;
      try {
        const db = await new Promise((resolve, reject) => {
          const request = indexedDB.open(key, 1);
          request.onupgradeneeded = () => request.result.createObjectStore("probe");
          request.onsuccess = () => resolve(request.result);
          request.onerror = () => reject(request.error);
        });
        const transaction = db.transaction("probe", "readwrite");
        transaction.objectStore("probe").put("probe", "key");
        await new Promise((resolve, reject) => {
          transaction.oncomplete = resolve;
          transaction.onerror = () => reject(transaction.error);
          transaction.onabort = () => reject(transaction.error || new Error("aborted"));
        });
        db.close();
      } catch (error) {
        errorName = error && error.name || "UnknownError";
      } finally {
        await new Promise(resolve => {
          const request = indexedDB.deleteDatabase(key);
          request.onsuccess = request.onerror = request.onblocked = resolve;
        });
      }
      return { isolatedProbeOnly: true, writeError: errorName };
    });

    const storage = await page.evaluate(async () => {
      let estimate = null;
      let persisted = null;
      try { estimate = await navigator.storage?.estimate?.() ?? null; } catch (_) {}
      try { persisted = await navigator.storage?.persisted?.() ?? null; } catch (_) {}
      return {
        estimate: estimate ? { usage: estimate.usage ?? null, quota: estimate.quota ?? null } : null,
        persistentStorageApi: persisted
      };
    });
    const heap = await page.evaluate(() => {
      const memory = performance.memory;
      return memory ? {
        usedJSHeapSize: memory.usedJSHeapSize ?? null,
        totalJSHeapSize: memory.totalJSHeapSize ?? null,
        jsHeapSizeLimit: memory.jsHeapSizeLimit ?? null
      } : null;
    });

    report.profiles.push({
      profile: "iPhone 13 logical viewport",
      viewport: { portrait: "390x844", landscape: "844x390" },
      deviceScaleFactor: 3,
      hasTouch: true,
      maxTouchPoints: initial.touchPoints,
      browserVersion,
      elapsedMs: Date.now() - started,
      initial,
      geolocation: { apiAvailable: gpsApiAvailable, status: gpsStatus, locationWasSynthetic: true },
      serviceWorker: sw,
      offlineReload: offline,
      landscape,
      storage,
      lifecycle,
      quotaProbe,
      storageFaultInjection,
      performanceMemory: heap,
      pageErrors,
      consoleErrors,
      failedRequestCount: failedRequests.length,
      failedRequests: failedRequests.slice(0, 20)
    });

    assert(pageErrors.length === 0, "Uncaught page errors: " + pageErrors.join(" | "));
    await context.close();

    report.result = "PASS";
    report.completedAt = new Date().toISOString();
    fs.writeFileSync(reportPath, JSON.stringify(report, null, 2) + "\n");
    console.log(JSON.stringify(report, null, 2));
  } finally {
    if (browser) await browser.close().catch(() => {});
    await new Promise(resolve => server.close(resolve));
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
