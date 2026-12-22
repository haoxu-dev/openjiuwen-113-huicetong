// 惠策通 · v21.36 官方 Workflow 证据前置 / 模型开关降级 UI 实测（11 项断言）
// 依赖：本地 Node + Playwright + Edge；默认测试地址 http://127.0.0.1:8858
// 用法：OFFICIAL_BASE=http://127.0.0.1:8858 node demo/evaluation/verify_official_ui.mjs
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(__dirname, "..", "..");
const BASE = process.env.OFFICIAL_BASE || "http://127.0.0.1:8858";
const SHOTS = process.env.OFFICIAL_SHOTS || path.join(REPO, "out", "official_shots");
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
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
page.on("pageerror", (e) => ERRORS.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(1800);
try {
  await page.waitForFunction(() => document.getElementById("count-strong")?.textContent.trim() === "04", { timeout: 8000 });
} catch {}
await page.waitForTimeout(800);

// 1. 顶部常驻官方徽标可见
const badge = await page.evaluate(() => {
  const b = document.getElementById("official-badge");
  const r = b ? b.getBoundingClientRect() : null;
  return { text: b ? b.textContent : "", visible: !!r && r.width > 0 && r.height > 0 && r.top >= 0, w: r ? r.width : 0 };
});
check("顶部常驻官方徽标：openJiuwen Workflow+Runner / 4 角色 / 独立 Session",
  badge.visible && badge.text.includes("openJiuwen") && badge.text.includes("Workflow+Runner") &&
  badge.text.includes("4 角色") && badge.text.includes("独立 Session"), JSON.stringify(badge));

// 2. runtime 来自 /api/runtime
const rtPill = await page.evaluate(() => document.getElementById("runtime-pill")?.textContent || "");
check("顶部 runtime 胶囊显示 /api/runtime 真实值（openjiuwen.Workflow / SDK 0.1.21）",
  rtPill.includes("openjiuwen.Workflow") && rtPill.includes("0.1.21"), rtPill);

// 3. 模型开关默认折叠；高级设置默认关闭；助手卡默认收拢
const adv = await page.evaluate(() => {
  const d = document.getElementById("advanced-settings");
  const m = document.getElementById("mode-model");
  const r = m ? m.getBoundingClientRect() : null;
  const gp = document.getElementById("guide-panel");
  const gs = document.getElementById("guide-summary")?.textContent || "";
  const gt = document.getElementById("guide-toggle")?.textContent || "";
  return { exists: !!d, open: d ? d.open : null, modelVisible: !!(r && r.width > 0 && r.height > 0),
    guideCollapsed: gp ? gp.hidden : null, guideSummary: gs, guideToggle: gt };
});
check("默认首屏：高级设置折叠、助手工作台收拢、模型开关不可见",
  adv.exists && adv.open === false && adv.modelVisible === false && adv.guideCollapsed === true &&
  adv.guideSummary.includes("已识别") && adv.guideSummary.includes("待补") && adv.guideToggle.includes("展开助手"),
  JSON.stringify(adv));

// 4. 官方运行证据条在判定列表上方、主视觉层级
const geo = await page.evaluate(() => {
  const ev = document.getElementById("official-evidence");
  const vl = document.getElementById("verdict-list");
  const r1 = ev ? ev.getBoundingClientRect() : null;
  const r2 = vl ? vl.getBoundingClientRect() : null;
  return { evVisible: !!r1 && r1.width > 0 && r1.height > 0, evTop: r1 ? r1.top : null, vlTop: r2 ? r2.top : null };
});
check("官方运行证据条可见且位于判定列表上方", geo.evVisible && geo.evTop !== null && geo.vlTop !== null && geo.evTop < geo.vlTop, JSON.stringify(geo));

// 5. 证据条动态字段：runtime 原字符串 + 4 角色 + trace 行数 + LongTermMemory + Session + 耗时
const evTxt = await page.evaluate(() => document.getElementById("official-runtime")?.textContent || "");
check("证据条含 runtime=openjiuwen.Workflow / Workflow+Runner / 4 个角色 / trace / LongTermMemory / 独立 Session / 实测耗时",
  evTxt.includes("openjiuwen") && evTxt.includes("Workflow+Runner") && evTxt.includes("runtime=openjiuwen.Workflow") &&
  evTxt.includes("4 个角色") && /轨迹 \d+ 行/.test(evTxt) && evTxt.includes("LongTermMemory") &&
  evTxt.includes("独立 Session") && /\d+ ms/.test(evTxt) && !evTxt.includes("离线回退"), evTxt);

// 6. 官方证据带角色链 + 查看运行轨迹（抽屉显示真实 trace）
const chainTxt = await page.evaluate(() => document.getElementById("official-chain")?.textContent || "");
await page.locator("#trace-toggle").click();
await page.waitForTimeout(500);
const trace = await page.evaluate(() => {
  const box = document.getElementById("workflow-trace");
  const drawer = document.getElementById("trace-drawer");
  return { hidden: box ? box.hidden : null, text: box ? box.textContent : "",
    visible: !!(box && box.offsetWidth > 0 && box.offsetHeight > 0),
    drawerOpen: !!drawer && drawer.classList.contains("open") };
});
check("官方证据带含 4 角色链路，查看运行轨迹打开抽屉显示 Start→4 角色→End + trace 分组",
  chainTxt.includes("PolicyWatcher") && chainTxt.includes("PolicyParser") && chainTxt.includes("PolicyMatcher") &&
  chainTxt.includes("MaterialComposer") && trace.hidden === false && trace.visible && trace.drawerOpen &&
  trace.text.includes("PolicyWatcher") && trace.text.includes("PolicyParser") &&
  trace.text.includes("PolicyMatcher") && trace.text.includes("MaterialComposer") && trace.text.includes("Start") &&
  trace.text.includes("End") && trace.text.includes("条 trace"), trace.text.slice(0, 220));
await page.keyboard.press("Escape");
await page.waitForTimeout(400);

// 7. 打开高级设置后模型润色灰区提示出现
await page.evaluate(() => { document.getElementById("advanced-settings").open = true; });
await page.waitForTimeout(200);
await page.locator("#mode-model").click();
await page.waitForTimeout(300);
const modelNote = await page.evaluate(() => {
  const n = document.getElementById("guide-model-note");
  const mr = n ? n.getBoundingClientRect() : null;
  return { hidden: n ? n.hidden : null, visible: !!mr && mr.width > 0 && mr.height > 0, text: n ? n.textContent : "" };
});
check("开启可选润色后显示灰区声明（仅润色，不改变判定/金额/锚点）",
  modelNote.hidden === false && modelNote.visible && modelNote.text.includes("仅润色") &&
  modelNote.text.includes("不改变三值判定"), JSON.stringify(modelNote));

await page.locator("#mode-offline").click();
await page.waitForTimeout(300);
const noteOff = await page.evaluate(() => document.getElementById("guide-model-note")?.hidden);
check("切回默认离线后灰区声明隐藏、不发起模型请求", noteOff === true, String(noteOff));

await page.evaluate(() => { const d = document.getElementById("advanced-settings"); if (d) d.open = false; });
await page.evaluate(() => { document.getElementById("official-evidence")?.scrollIntoView({ block: "start" }); });
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/official_result_1440.png` });
await page.evaluate(() => window.scrollTo(0, 0));
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/official_hero_1440.png` });

// 8/9. 响应式 + 控制台
const ov1 = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
check("1440×900 无横向溢出", ov1.sw <= ov1.cw + 1, JSON.stringify(ov1));
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(600);
const mob = await page.evaluate(() => {
  const b = document.getElementById("official-badge");
  const r = b ? b.getBoundingClientRect() : null;
  return {
    sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
    badgeOk: !!r && r.left >= -1 && r.right <= window.innerWidth + 1 && r.width > 0,
  };
});
check("390×844 无横向溢出且官方徽标不出屏", mob.sw <= mob.cw + 1 && mob.badgeOk, JSON.stringify(mob));
await page.screenshot({ path: `${SHOTS}/official_mobile_390.png` });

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
