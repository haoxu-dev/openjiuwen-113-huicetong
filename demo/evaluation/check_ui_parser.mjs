// 前端 parseBrief 与后端 chat.parse_profile 的冻结用例核对（可选开发检查；仅需 Node.js，无浏览器依赖）
// 用法：node demo/evaluation/check_ui_parser.mjs
// 说明：直接读取 demo/web/index.html 中的 parseBrief 源码，在 Node 中执行，
//      对 cases_v1.jsonl 的 15 条 text 用例逐字段与 expected.fields 比较；
//      vat_taxpayer 归一化（前端显示「一般纳税人」，后端/期望为「一般」）。
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..", "..");
const html = fs.readFileSync(path.join(REPO, "demo", "web", "index.html"), "utf8");
const start = html.indexOf("  function firstNum(text, re){");
const end = html.indexOf("  function profileSummary(p){", start);
if (start < 0 || end < 0) {
  console.error("PARSE_UI_FAIL: cannot locate parseBrief/firstNum in index.html");
  process.exit(1);
}
const src = html.slice(start, end);
const parseBrief = new Function(src + "\nreturn parseBrief;")();

const raw = fs.readFileSync(path.join(HERE, "cases_v1.jsonl"), "utf8").trim().split(/\r?\n/);
const cases = raw.map((l) => JSON.parse(l)).filter((c) => c.input_type === "text");
let checked = 0;
let ok = 0;
const fails = [];
for (const c of cases) {
  const got = parseBrief(c.text);
  for (const [k, want] of Object.entries(c.expected.fields || {})) {
    checked++;
    let g = got[k];
    if (k === "vat_taxpayer" && g === "一般纳税人") g = "一般";
    if (typeof want === "number" && g !== null && g !== undefined && Number(g) === Number(want)) {
      ok++;
      continue;
    }
    if (g === want) {
      ok++;
    } else {
      fails.push({ case_id: c.case_id, field: k, expected: want, got: g });
    }
  }
}
console.log(`UI parseBrief vs cases_v1 text cases: ${ok}/${checked} fields match, ${fails.length} mismatches, ${cases.length} cases`);
if (fails.length) {
  console.log(JSON.stringify(fails.slice(0, 30), null, 2));
  process.exit(1);
}
console.log("PARSE_UI_PARITY_OK");
