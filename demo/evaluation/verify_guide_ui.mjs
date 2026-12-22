// 惠策通 · 引导式助手层 Playwright+Edge 实测（35 项断言）
// 依赖：本地 Node + Playwright（C:/Users/haoxu/node_modules/playwright）+ Edge（非外网依赖，
//       但需要外部安装 Playwright 与 Edge 才能运行；默认值为本机地址，可全部用环境变量覆盖）。
// 用法：
//   GUIDE_BASE=http://127.0.0.1:8855 node demo/evaluation/verify_guide_ui.mjs
// 环境变量（均有默认值，默认值不含任何凭证）：
//   GUIDE_BASE       被测服务地址（默认 http://127.0.0.1:8855，临时 dev server 建议 8855/8856）
//   GUIDE_SHOTS     截图输出目录（默认 <REPO>/out/guide_shots，out/ 不入干净包）
//   GUIDE_MODEL_BASE 模型辅助模式测试用 OpenAI 兼容端点（默认 http://127.0.0.1:7874/v1，
//                   仅填页面内存、不落盘；该端点需服务端 HUICE_ALLOW_LOCAL_LLM=1 才放行回环）
//   GUIDE_MODEL_NAME 模型名（默认 glm-5.4，仅名称，非凭证）
//   GUIDE_EDGE       Edge 可执行文件路径（默认 Windows 标准路径）
// 断言 35 项与产品 v10 验证脚本一致：默认示例/追问/建议/已认定/chip 即时重算/
// 味远不追问/缺字段选择题/跳过/模型模式/坏端点降级/离线切换/空输入/响应式/控制台错误。
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(__dirname, "..", "..");

const BASE = process.env.GUIDE_BASE || "http://127.0.0.1:8855";
const SHOTS = process.env.GUIDE_SHOTS || path.join(REPO, "out", "guide_shots");
const MODEL_BASE = process.env.GUIDE_MODEL_BASE || "http://127.0.0.1:7874/v1";
const MODEL_NAME = process.env.GUIDE_MODEL_NAME || "glm-5.4";
const EDGE = process.env.GUIDE_EDGE ||
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PLAYWRIGHT = process.env.GUIDE_PLAYWRIGHT ||
  "C:/Users/haoxu/node_modules/playwright/index.mjs";

fs.mkdirSync(SHOTS, { recursive: true });

const PASS = [];
const FAIL = [];
const check = (name, cond, detail = "") => {
  (cond ? PASS : FAIL).push(name + (cond ? "" : ` [${detail}]`));
};

const pageErrors = [];
const consoleErrors = [];

async function counts(page) {
  return page.evaluate(() => ({
    strong: document.getElementById("count-strong").textContent.trim(),
    check: document.getElementById("count-check").textContent.trim(),
    na: document.getElementById("count-na").textContent.trim(),
  }));
}

async function waitCounts(page, expected, timeout = 8000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const c = await counts(page);
    if (c.strong === expected.strong && c.check === expected.check && c.na === expected.na) return true;
    await page.waitForTimeout(150);
  }
  return false;
}

async function noOverflow(page, w, h) {
  await page.setViewportSize({ width: w, height: h });
  await page.waitForTimeout(500);
  return page.evaluate(() => ({
    scrollW: document.documentElement.scrollWidth,
    clientW: document.documentElement.clientWidth,
  }));
}

const { chromium } = await import(pathToFileURL(PLAYWRIGHT).href);
const browser = await chromium.launch({ executablePath: EDGE, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
page.on("pageerror", (e) => pageErrors.push(String(e)));
const guideReqs = [];
page.on("console", (m) => {
  if (m.type() === "error") consoleErrors.push(m.text());
});
page.on("request", (req) => { if (req.url().includes("/api/assistant/guide")) guideReqs.push(Date.now()); });
async function openAdvanced(page){
  await page.evaluate(() => { const d = document.getElementById("advanced-settings"); if (d) d.open = true; });
  await page.waitForTimeout(180);
}

// ---- 1. 默认示例：#go → 04/01/00；助手可见 ----
await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
const guideCollapsedBefore = await page.evaluate(() => document.getElementById("guide-panel")?.hidden === true);
await page.locator("#guide-toggle").click();
await page.waitForTimeout(250);
let c = await counts(page);
check("默认示例初始计数 04/01/00", c.strong === "04" && c.check === "01" && c.na === "00", JSON.stringify(c));
check("助手工作台默认收拢，点击展开后可见识别/追问/建议",
  guideCollapsedBefore && await page.evaluate(() => {
    const p = document.getElementById("guide-panel");
    return !!p && !p.hidden && document.getElementById("guide-chips").children.length > 0;
  }));
check("识别条含关键字段 chips",
  await page.evaluate(() => {
    const txt = document.getElementById("guide-chips").textContent;
    return txt.includes("增值税纳税人") && txt.includes("行业") && txt.includes("从业人数") && txt.includes("研发费用");
  }));
check("追问区出现创新型中小企业问题（缺 innovative）",
  await page.evaluate(() => {
    const qs = document.getElementById("guide-qs");
    return !document.getElementById("guide-qs-block").hidden &&
      qs.textContent.includes("创新型中小企业") &&
      [...qs.querySelectorAll(".g-opt")].some(b => b.textContent === "已认定");
  }));
check("建议区可见（先补哪项/风险与边界/下一步）",
  await page.evaluate(() => {
    const adv = document.getElementById("guide-advice").textContent;
    return !document.getElementById("guide-adv-block").hidden &&
      adv.includes("先补哪项") && adv.includes("风险与边界") && adv.includes("下一步");
  }));
check("结果区可见官方运行证据（openjiuwen Workflow+Runner / 4 角色 / LongTermMemory / 独立 Session）",
  await page.evaluate(() => {
    const node = document.getElementById("official-runtime");
    const txt = node ? node.textContent : "";
    return txt.includes("官方运行证据：openjiuwen") && txt.includes("Workflow+Runner") &&
      txt.includes("4 个角色") && txt.includes("LongTermMemory") &&
      txt.includes("独立 Session") && !txt.includes("离线回退");
  }),
  await page.evaluate(() => document.getElementById("official-runtime").textContent));
await page.screenshot({ path: `${SHOTS}/guide_default_sample.png`, fullPage: false });

async function waitGuideState(page, re, timeout = 6000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const txt = await page.evaluate(() => document.getElementById("guide-state").textContent);
    if (re.test(txt)) return txt;
    await page.waitForTimeout(150);
  }
  return await page.evaluate(() => document.getElementById("guide-state").textContent);
}

// ---- 2. 点第 5 条补「已认定」→ 05/00/00 ----
const certifiedBtn = page.locator("#guide-qs .g-opt", { hasText: "已认定" }).first();
guideReqs.length = 0;
await certifiedBtn.click();
check("点已认定后计数 05/00/00", await waitCounts(page, { strong: "05", check: "00", na: "00" }),
  JSON.stringify(await counts(page)));
await page.waitForTimeout(1000); // 等 refreshGuide 异步完成
check("作答只触发 1 次 guide 请求（无重复 refreshGuide）", guideReqs.length === 1, `guideReqs=${guideReqs.length}`);
check("反馈气泡出现（已记录/第 5 条已更新）",
  await page.evaluate(() => {
    const fb = document.getElementById("guide-feedback");
    return !fb.hidden && (fb.textContent.includes("已记录") || fb.textContent.includes("已更新"));
  }),
  await page.evaluate(() => document.getElementById("guide-feedback").textContent));
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/guide_after_certified.png`, fullPage: false });

// ---- 3. 点味远 → 00/00/05 ----
await page.locator("#preset-food").click();
check("味远餐饮计数 00/00/05", await waitCounts(page, { strong: "00", check: "00", na: "05" }),
  JSON.stringify(await counts(page)));
check("味远：助手不追问创新型（行业排除）",
  await page.evaluate(() => {
    const qs = document.getElementById("guide-qs").textContent;
    return !qs.includes("创新型中小企业认定？");
  }));
await page.screenshot({ path: `${SHOTS}/guide_food.png`, fullPage: false });

// ---- 4. chip 即时重算：改纳税人 ----
await page.locator("#preset-sample").click();
await waitCounts(page, { strong: "04", check: "01", na: "00" });
// 点识别条里的「增值税纳税人·小规模」chip
const vatChip = page.locator("#guide-chips .g-chip", { hasText: "增值税纳税人" }).first();
await vatChip.click();
await page.waitForTimeout(300);
check("chip 编辑面板出现选择题",
  await page.evaluate(() => {
    const ed = document.getElementById("guide-edit");
    return !ed.hidden && ed.textContent.includes("修改") &&
      [...ed.querySelectorAll(".g-opt")].some(b => b.textContent === "一般");
  }));
await page.locator("#guide-edit .g-opt", { hasText: "一般" }).first().click();
// 小规模→一般：vat_small_scale 不适用、six_taxes_two_fees 转需确认 → 03/01/01
check("改一般纳税人后即时重算（03/01/01）",
  await waitCounts(page, { strong: "03", check: "01", na: "01" }, 9000),
  JSON.stringify(await counts(page)));
await page.screenshot({ path: `${SHOTS}/guide_chip_edit.png`, fullPage: false });

// ---- 5. 缺字段文本：追问选择题 ≤3，选项点击后结果更新 ----
await page.fill("#brief", "我们是一家机械厂，小规模纳税人，研发费用 10 万");
await page.locator("#go").click();
await page.waitForTimeout(1600);
const qCount = await page.evaluate(() => document.querySelectorAll("#guide-qs .g-q").length);
check("缺字段文本：追问选择题 ≤3 且 ≥1", qCount >= 1 && qCount <= 3, `qCount=${qCount}`);
const qTexts = await page.evaluate(() =>
  [...document.querySelectorAll("#guide-qs .g-q-text")].map(e => e.textContent));
check("缺字段文本：问题为数值/分类缺口（无未验证强判金额）",
  qTexts.every(t => t.length < 60) && !qTexts.some(t => /万元|元/.test(t) && !/是多少|填写|输入/.test(t)),
  JSON.stringify(qTexts));
// 点一个选项（不确定）看是否收敛
const uncertainBtn = page.locator("#guide-qs .g-opt", { hasText: "不确定" }).first();
if (await uncertainBtn.count()) {
  await uncertainBtn.click();
  await page.waitForTimeout(1200);
  const c2 = await counts(page);
  check("不确定作答后不出现未验证强判（计数合法）",
    ["00","01","02","03","04","05"].includes(c2.strong) && ["00","01","02","03","04","05"].includes(c2.check),
    JSON.stringify(c2));
}
// 跳过按钮（不确定 / 先看结果）必须生效并隐藏该题
await page.fill("#brief", "我们是一家机械厂，小规模纳税人，研发费用 10 万");
await page.locator("#go").click();
await page.waitForTimeout(1200);
const qBefore = await page.evaluate(() => document.querySelectorAll("#guide-qs .g-q").length);
const firstSkip = page.locator("#guide-qs .g-skip").first();
check("缺字段：存在跳过按钮（不确定/先看结果）", (await firstSkip.count()) > 0);
if (await firstSkip.count()) {
  await firstSkip.click();
  await page.waitForTimeout(1300);
}
const qAfter = await page.evaluate(() => document.querySelectorAll("#guide-qs .g-q").length);
const fbSkip = await page.evaluate(() => document.getElementById("guide-feedback").textContent);
check("跳过按钮生效：题目减少且反馈已记录", qAfter < qBefore && fbSkip.includes("不确定") && fbSkip.includes("已记录"), `q ${qBefore}->${qAfter}; fb=${fbSkip}`);
await page.screenshot({ path: `${SHOTS}/guide_missing_fields.png`, fullPage: false });

// ---- 6. 模型辅助模式（被测服务需已启动；回环端点需 HUICE_ALLOW_LOCAL_LLM=1） ----
await page.locator("#preset-sample").click();
await waitCounts(page, { strong: "04", check: "01", na: "00" });
await openAdvanced(page);
await page.locator("#mode-model").click();
await page.waitForTimeout(400);
check("模型辅助模式提示需配置端点（未填时）",
  await page.evaluate(() => {
    const el = document.getElementById("mode-note");
    const txt = el ? (el.textContent || "") + (el.innerHTML || "") : "";
    return txt.includes("需配置") || txt.includes("端点");
  }),
  await page.evaluate(() => document.getElementById("mode-note").textContent));
// 填端点（仅页面内存，不落盘）；端点字段在技术抽屉里，先打开抽屉
await page.evaluate(() => {
  const btn = document.querySelector('[data-action="tech"]');
  if (btn) btn.click();
});
await page.waitForTimeout(400);
await page.fill("#llm-base-url", MODEL_BASE);
await page.fill("#llm-model", MODEL_NAME);
await page.evaluate(() => document.getElementById("scrim").click()); // 关闭抽屉
await page.waitForTimeout(300);
await openAdvanced(page);
await page.locator("#mode-model").click(); // 重新触发 setGuideMode 刷新 note
await page.waitForTimeout(300);
check("填端点后模式提示更新",
  await page.evaluate(() => document.getElementById("mode-note").textContent.includes("模型辅助")),
  await page.evaluate(() => document.getElementById("mode-note").textContent));
// #go → 引导走 /api/assistant/guide（model 模式），判定仍正确
await page.locator("#go").click();
await page.waitForTimeout(2500);
const guideState = await waitGuideState(page, /MODEL/);
check("模型模式：guide-state 显示 MODEL 或 MODEL · DEGRADED",
  /MODEL/.test(guideState), guideState);
const stepsTxt = await page.evaluate(() => document.getElementById("guide-steps").textContent);
check("模型模式：四步状态可见（读描述/找缺口/核原文/给建议）",
  stepsTxt.includes("读描述") && stepsTxt.includes("给建议"), stepsTxt);
const cModel = await counts(page);
check("模型模式：判定仍 04/01/00（模型不改判定）",
  cModel.strong === "04" && cModel.check === "01" && cModel.na === "00", JSON.stringify(cModel));
check("模型模式：识别条保留完整数值 chips（模型子集不丢）",
  await page.evaluate(() => {
    const txt = document.getElementById("guide-chips").textContent;
    return txt.includes("研发费用") && txt.includes("资产总额") && txt.includes("从业人数");
  }), await page.evaluate(() => document.getElementById("guide-chips").textContent));
check("模型模式：三条建议保留确定性风险边界（不代申报）",
  await page.evaluate(() => {
    const adv = document.getElementById("guide-advice").textContent;
    return adv.includes("先补哪项") && adv.includes("风险与边界") && adv.includes("不代申报") && adv.includes("下一步");
  }), await page.evaluate(() => document.getElementById("guide-advice").textContent));
check("模型模式：端点提示明确告知本句将发送至端点",
  await page.evaluate(() => document.getElementById("mode-note").textContent.includes("发送")),
  await page.evaluate(() => document.getElementById("mode-note").textContent));
await page.screenshot({ path: `${SHOTS}/guide_model_mode.png`, fullPage: false });

// ---- 7. 坏端点降级 ----
await page.evaluate(() => {
  const btn = document.querySelector('[data-action="tech"]');
  if (btn) btn.click();
});
await page.waitForTimeout(400);
await page.fill("#llm-base-url", "http://127.0.0.1:9/v1");
await page.evaluate(() => document.getElementById("scrim").click());
await page.waitForTimeout(300);
await openAdvanced(page);
await page.locator("#mode-model").click();
await page.locator("#go").click();
let degraded = { state: "", toast: "" };
const _dt0 = Date.now();
while (Date.now() - _dt0 < 12000) {
  degraded = await page.evaluate(() => ({
    state: document.getElementById("guide-state").textContent,
    toast: document.getElementById("toast").textContent,
  }));
  if (degraded.state.includes("DEGRADED") || degraded.toast.includes("模型辅助未响应")) break;
  await page.waitForTimeout(250);
}
check("坏端点：guide-state 含 DEGRADED 或 toast 提示降级",
  degraded.state.includes("DEGRADED") || degraded.toast.includes("模型辅助未响应"),
  JSON.stringify(degraded));
check("坏端点：判定不受影响（仍 04/01/00）",
  await waitCounts(page, { strong: "04", check: "01", na: "00" }, 6000),
  JSON.stringify(await counts(page)));
await page.screenshot({ path: `${SHOTS}/guide_model_degraded.png`, fullPage: false });

// 切回离线模式：不再发模型请求
await openAdvanced(page);
await page.locator("#mode-offline").click();
const offState = await waitGuideState(page, /OFFLINE/);
check("切回离线模式：guide-state 为 OFFLINE",
  offState.includes("OFFLINE"), offState);

// ---- 8. 空/超短输入不崩 ----
await page.fill("#brief", "");
await page.locator("#go").click();
await page.waitForTimeout(1200);
check("空文本：guide 仍可见且给出引导（不崩）",
  await page.evaluate(() => {
    const p = document.getElementById("guide-panel");
    return !p.hidden && (p.textContent.includes("先补哪项") || p.textContent.includes("尚未输入"));
  }));
await page.fill("#brief", "机械");
await page.locator("#go").click();
await page.waitForTimeout(1200);
check("超短文本：guide 提示补充信息（不崩）",
  await page.evaluate(() => document.getElementById("guide-panel").textContent.includes("先补哪项") ||
    document.getElementById("guide-panel").textContent.includes("补充")));

// ---- 9. 响应式：1440×900 / 390×844 无横向溢出 ----
let ov = await noOverflow(page, 1440, 900);
check("1440×900 无横向溢出", ov.scrollW <= ov.clientW + 1, JSON.stringify(ov));
ov = await noOverflow(page, 390, 844);
check("390×844 无横向溢出", ov.scrollW <= ov.clientW + 1, JSON.stringify(ov));
await page.screenshot({ path: `${SHOTS}/guide_mobile_390.png`, fullPage: false });
await page.setViewportSize({ width: 1440, height: 900 });
await page.waitForTimeout(400);

// ---- 10. 控制台错误 ----
const realConsoleErrors = consoleErrors.filter(t => !/Failed to load resource|net::ERR|ERR_CONNECTION/i.test(t));
check("0 pageerror", pageErrors.length === 0, pageErrors.join("; ").slice(0, 200));
check("0 console error（除预期网络失败）", realConsoleErrors.length === 0,
  realConsoleErrors.join("; ").slice(0, 200));

await browser.close();

console.log("=".repeat(60));
PASS.forEach((n, i) => console.log(`PASS ${String(i + 1).padStart(2, "0")} ${n}`));
FAIL.forEach(n => console.log(`FAIL ${n}`));
console.log("=".repeat(60));
console.log(`通过 ${PASS.length} 项，失败 ${FAIL.length} 项`);
process.exit(FAIL.length ? 1 : 0);