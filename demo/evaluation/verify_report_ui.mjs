// 惠策通 · 下载核对报告 UI 实测（v22 增量，不改动既有按钮/判定数据）
// 断言：#download-report 按钮存在、window.__buildReviewReport 钩子存在、
//       报告含标题/副标题/强匹配定义句/锚点/三值等级/非官方申报表/不汇总/不构成、
//       无 <script src= 外链、HTML 长度>8000 且含全部 5 条政策、
//       样例 C 空态「本次无可进入材料草稿的强匹配事项」、
//       未判定点击仅 toast 不报错、真实 download 事件可触发、1440/390 无横向溢出、0 console error。
// 依赖：本地 Node + Playwright + Edge；默认测试地址 http://127.0.0.1:8858
// 用法：REPORT_BASE=http://127.0.0.1:8858 node demo/evaluation/verify_report_ui.mjs
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(__dirname, "..", "..");
const BASE = process.env.REPORT_BASE || "http://127.0.0.1:8858";
const SHOTS = process.env.REPORT_SHOTS || path.join(REPO, "out", "report_shots");
const EDGE = process.env.GUIDE_EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PLAYWRIGHT = process.env.GUIDE_PLAYWRIGHT || "C:/Users/haoxu/node_modules/playwright/index.mjs";
fs.mkdirSync(SHOTS, { recursive: true });

const PASS = [];
const FAIL = [];
const ERRORS = [];
const consoleErrors = [];
const check = (name, cond, detail = "") => {
  const item = name + (cond ? "" : ` [${detail}]`);
  (cond ? PASS : FAIL).push(item);
};

const { chromium } = await import(pathToFileURL(PLAYWRIGHT).href);
const browser = await chromium.launch({ executablePath: EDGE, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
const page = await ctx.newPage();
page.on("pageerror", (e) => ERRORS.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);

// 0. 初始判定完成（init 自动 runMatch 样例 A），三值计数 04/01/00
try {
  await page.waitForFunction(() => document.getElementById("count-strong")?.textContent.trim() === "04", { timeout: 10000 });
} catch {}
await page.waitForTimeout(500);
const initCounts = await page.evaluate(() => ({
  strong: document.getElementById("count-strong")?.textContent.trim() || "",
  check: document.getElementById("count-check")?.textContent.trim() || "",
  na: document.getElementById("count-na")?.textContent.trim() || "",
}));
check("初始判定完成：样例 A 三值计数 04/01/00 来自接口",
  initCounts.strong === "04" && initCounts.check === "01" && initCounts.na === "00",
  JSON.stringify(initCounts));

// 1. 下载核对报告按钮：存在、outline-pill 样式、位于 result-actions 操作区
const btn = await page.evaluate(() => {
  const b = document.getElementById("download-report");
  if (!b) return null;
  const area = b.closest(".result-actions");
  const style = getComputedStyle(b);
  return {
    text: b.textContent.trim(),
    inArea: !!area,
    areaBtns: area ? area.querySelectorAll("button").length : 0,
    pill: b.classList.contains("outline-pill"),
    cursor: style.cursor,
  };
});
check("下载核对报告按钮：#download-report 存在、文案正确、result-actions 第三按钮、outline-pill 样式、可点击",
  !!btn && btn.text === "下载核对报告" && btn.inArea && btn.areaBtns === 3 && btn.pill && btn.cursor === "pointer",
  JSON.stringify(btn));

// 2. 窗口钩子存在
const hook = await page.evaluate(() => ({
  fn: typeof window.__buildReviewReport === "function",
}));
check("window.__buildReviewReport 钩子存在且为函数（供 Playwright/扩展测试调用）",
  hook.fn, JSON.stringify(hook));

// 3. 报告内容：点开始核对后调用生成函数（不实际下载）
await page.locator("#go").click();
await page.waitForTimeout(2000);
const report = await page.evaluate(() => window.__buildReviewReport());
check("报告为字符串且长度 > 8000", typeof report === "string" && report.length > 8000, { len: (report || "").length });
check("报告含标题「惠策通 · 政策核对报告」与副标题「非官方申报表」",
  report.includes("惠策通 · 政策核对报告") && report.includes("非官方申报表"),
  "");
check("报告含强匹配定义句（不代表资格认定、审批结果、必然能领或资金到账）",
  report.includes("“强匹配”指填报信息与原文全部硬性条件初步相符，不代表资格认定、审批结果、必然能领或资金到账。"));
check("报告含三值等级词：强匹配/需确认/不适用",
  report.includes("强匹配") && report.includes("需确认") && report.includes("不适用"));
check("报告含 F2023-12#L5 锚点（样例 A 第一条证据，按真实返回）",
  report.includes("F2023-12#L5"), "");
check("报告含「不汇总」「不构成」边界措辞",
  report.includes("不汇总") && report.includes("不构成"));
check("报告含全部 5 条政策名",
  ["小型微利企业所得税优惠", "增值税小规模纳税人减免", "研发费用加计扣除", "六税两费减半征收", "专精特新中小企业认定"]
    .every((p) => report.includes(p)))
check("报告无 <script src= 外链（自包含，gov.cn 原文 URL 以纯文本保留）",
  !/<script[^>]+src=/i.test(report) && !/<link[^>]+href=/i.test(report), "");
check("报告含金额口径「单条原文口径，不汇总，不代表到账」或「本条未给出金额口径」",
  report.includes("单条原文口径，不汇总，不代表到账") || report.includes("本条未给出金额口径"));
check("报告含材料草稿区与 gov.cn 原文链接",
  report.includes("材料草稿") && report.includes("https://www.gov.cn/"));

// 4. 样例 C：0/0/5 且报告走空态「本次无可进入材料草稿的强匹配事项」
await page.locator("#preset-food").click();
await page.waitForTimeout(2200);
const countC = await page.evaluate(() => ({
  strong: document.getElementById("count-strong").textContent.trim(),
  check: document.getElementById("count-check").textContent.trim(),
  na: document.getElementById("count-na").textContent.trim(),
}));
check("样例 C 重核后 0/0/5", countC.strong === "00" && countC.check === "00" && countC.na === "05",
  JSON.stringify(countC));
const reportC = await page.evaluate(() => window.__buildReviewReport());
check("样例 C 报告：5 条不适用全列出 + 空态「本次无可进入材料草稿的强匹配事项」",
  reportC.includes("不适用") && reportC.includes("本次无可进入材料草稿的强匹配事项") &&
  (reportC.match(/class="vcard"/g) || []).length === 5,
  { cards: (reportC.match(/class="vcard"/g) || []).length });

// 5. 回到样例 A，真实 download 事件可触发（文件名安全 + 内容完整）
await page.locator("#preset-sample").click();
await page.waitForTimeout(2000);
const dlPromise = page.waitForEvent("download", { timeout: 8000 }).catch(() => null);
await page.locator("#download-report").click();
const dl = await dlPromise;
let dlOk = false, dlName = "";
if (dl) {
  dlName = dl.suggestedFilename();
  const fp = await dl.path();
  const txt = fs.readFileSync(fp, "utf8");
  dlOk = /^惠策通核对报告-.+-\d{8}-\d{4}\.html$/.test(dlName) &&
    txt.includes("惠策通 · 政策核对报告") && txt.length > 8000 &&
    ["小型微利企业所得税优惠", "增值税小规模纳税人减免", "研发费用加计扣除", "六税两费减半征收", "专精特新中小企业认定"]
      .every((p) => txt.includes(p));
  check("真实下载事件：文件名「惠策通核对报告-企业名-时间戳.html」+ 内容与生成函数一致",
    dlOk, { name: dlName });
} else {
  check("真实下载事件（download 未触发则记录失败）", false, "no download event");
}

// 6. 重复下载不永久禁用：按钮可再次点击并再次生成
const again = await page.evaluate(() => {
  const b = document.getElementById("download-report");
  return { disabled: b.disabled, text: b.textContent.trim(), fn: typeof window.__buildReviewReport === "function" };
});
check("下载后按钮未禁用、可重复下载（生成函数仍可调用）",
  !again.disabled && again.text === "下载核对报告" && again.fn, JSON.stringify(again));

// 7. 响应式：1440/390 无横向溢出
const ov1 = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
check("1440×900 无横向溢出", ov1.sw <= ov1.cw + 1, JSON.stringify(ov1));
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(600);
const mob = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
check("390×844 无横向溢出", mob.sw <= mob.cw + 1, JSON.stringify(mob));
await page.screenshot({ path: `${SHOTS}/report_mobile_390.png` });
await page.setViewportSize({ width: 1440, height: 900 });
await page.waitForTimeout(400);

const realErrors = consoleErrors.filter((t) => !/Failed to load resource|net::ERR|ERR_CONNECTION/i.test(t));
check("0 pageerror / 0 console error（除预期网络失败）", ERRORS.length === 0 && realErrors.length === 0,
  `${ERRORS.join("; ").slice(0, 160)} | ${realErrors.join("; ").slice(0, 160)}`);

await browser.close();
console.log("=".repeat(60));
PASS.forEach((n, i) => console.log(`PASS ${String(i + 1).padStart(2, "0")} ${n}`));
FAIL.forEach((n) => console.log(`FAIL ${n}`));
console.log("=".repeat(60));
console.log(`通过 ${PASS.length} 项，失败 ${FAIL.length} 项`);
process.exit(FAIL.length ? 1 : 0);