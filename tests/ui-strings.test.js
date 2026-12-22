// Smoke test for corrupted or misleading user-facing Japanese strings.
const fs = require("fs");
const files = fs.readdirSync("js").filter(f => f.endsWith(".js")).map(f => "js/" + f).concat(["index.html"]);
const jp = /[\u3040-\u30ff\u4e00-\u9fff]/;
const suspicious = [[/\ufffd/, "replacement character"], [/‼/, "double exclamation mark inside UI text"],
  [/[\u3040-\u30ff\u4e00-\u9fff][^"'\x60\n]{0,8}\bnumber\b[^"'\x60\n]{0,8}[\u3040-\u30ff\u4e00-\u9fff]/, "stray English word 'number' inside Japanese text"],
  [/ペ刖|リーーリ/, "known corrupted fragment"]];
const problems = [];
for (const f of files) fs.readFileSync(f, "utf8").split("\n").forEach((line, i) => {
  if (!jp.test(line)) return;
  for (const [re, why] of suspicious) if (re.test(line)) problems.push(f + ":" + (i + 1) + ": " + why + ": " + line.trim().slice(0, 90));
});
if (problems.length) { console.error("FAIL: possible corrupted UI text\n - " + problems.join("\n - ")); process.exit(1); }
console.log("PASS: no corrupted UI text patterns in " + files.length + " files");
