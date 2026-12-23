// 惠策通 · v22 一致性修订 UI 实测（官方证据移入技术审计折叠区）
// 断言：首屏无技术徽标、audit-details 默认关闭可展开、A 样例 4/1/0、C 样例 0/0/5 且 NA 组展开、
//       需确认行显示 missing、强匹配定义可见、dossier 新名称、390 无溢出、0 console error。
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

// 1. 首屏无技术徽标：official-badge 不在 hero 可视区，主名/副标题可见
const hero = await page.evaluate(() => {
  const badge = document.getElementById("official-badge");
  const heroEl = document.getElementById("hero");
  const brand = document.querySelector(".hero-brand");
  const role = document.querySelector(".hero-role");
  const badgeInHero = !!(badge && heroEl && heroEl.contains(badge));
  const badgeVisible = (() => {
    if (!badge) return false;
    const r = badge.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.top >= 0 && r.top < window.innerHeight;
  })();
  return {
    badgeInHero, badgeVisible,
    brand: brand ? brand.textContent : "", role: role ? role.textContent : "",
  };
});
check("首屏无技术徽标（official-badge 不在 hero 且不在可视区）+ 主名/副标题可见",
  !hero.badgeInHero && !hero.badgeVisible &&
  hero.brand.includes("惠策通 · 政策兑现智能体") && hero.role.includes("小微企业政策核对助手"),
  JSON.stringify(hero));

// 2. 导航与右上角来源标（v23：#built-with 替代旧「查看技术说明」pill）
const navTxt = await page.evaluate(() => ({
  nav: [...document.querySelectorAll(".nav a")].map(a => a.textContent.trim()),
  builtWith: (() => { const b = document.getElementById("built-with"); return b ? b.textContent.trim() : ""; })(),
  builtWithLink: (() => { const b = document.getElementById("built-with")?.querySelector("a"); return b ? b.href : ""; })(),
  localPillExists: !!document.querySelector(".local-pill"),
}));
check("导航：开始核对/政策原文/看示例/技术说明；右上角为 #built-with 来源标（openJiuwen/本地运行、无「官方」、无旧 pill）",
  navTxt.nav.join("|") === "开始核对|政策原文|看示例|技术说明" &&
  navTxt.builtWith.includes("openJiuwen") && navTxt.builtWith.includes("本地运行") &&
  !navTxt.builtWith.includes("官方") && navTxt.builtWithLink.includes("openjiuwen.com") &&
  !navTxt.localPillExists,
  JSON.stringify(navTxt));

// 3. 结果总览：标题/真实画像摘要/三值计数来自接口（摘要取后端 profile.name，名称解析以后端为准）
const overview = await page.evaluate(() => ({
  title: document.querySelector(".result-title")?.textContent || "",
  summary: document.getElementById("result-summary")?.textContent || "",
  def: document.getElementById("strong-definition")?.textContent || "",
  strong: document.getElementById("count-strong")?.textContent.trim() || "",
  check: document.getElementById("count-check")?.textContent.trim() || "",
  na: document.getElementById("count-na")?.textContent.trim() || "",
}));
check("结果总览：「本次核对结论」+ 画像摘要来自后端 profile.name 且含真实计数 4/1/0 + 强匹配定义句常显",
  overview.title === "本次核对结论" &&
  overview.summary.length > 20 &&
  overview.summary.includes("4 条强匹配、1 条需确认、0 条不适用") &&
  overview.summary.includes("86 人") &&
  overview.strong === "04" && overview.check === "01" && overview.na === "00" &&
  overview.def.startsWith("“强匹配”指填报信息与原文全部硬性条件初步相符"),
  JSON.stringify(overview));

// 4. 三值分组渲染：顺序 强匹配→需确认→不适用；A 样例 na=0 不渲染 NA 组而显示「本次 0 条不适用」
const groups = await page.evaluate(() => {
  const gs = [...document.querySelectorAll(".verdict-group")];
  const titles = gs.map(g => (g.querySelector(".group-title")?.textContent || "").trim());
  const na = document.querySelector(".group-na");
  const naEmpty = document.querySelector(".group-na-empty")?.textContent || "";
  const missingLines = [...document.querySelectorAll(".group-check .missing-line")].map(m => m.textContent);
  const strongHint = document.querySelector(".group-strong .group-hint")?.textContent || "";
  return { titles, naExists: !!na, naEmpty, missingLines, strongHint,
    order: gs.map(g => g.className) };
});
check("三值分组：强匹配（N 条）→需确认（补齐后重算）；A 样例 na=0 → 无 NA 组且显示「本次 0 条不适用」",
  /^强匹配（\d+ 条）$/.test(groups.titles[0]) &&
  groups.titles[1] === "需确认（补齐后重算）" &&
  groups.naExists === false &&
  groups.naEmpty.includes("本次 0 条不适用") &&
  groups.strongHint.includes("顺序仅表示核对状态，不是推荐或优先级"),
  JSON.stringify(groups));
check("需确认行显示 missing 摘要（需补：+ 字段名），不含金额承诺",
  groups.missingLines.length >= 1 &&
  groups.missingLines.some(t => t.includes("需补：") && t.includes("创新型中小企业认定状态")) &&
  !groups.missingLines.some(t => /万元|金额/.test(t)),
  JSON.stringify(groups.missingLines));

// 5. audit-details 默认关闭；展开后含 6 步状态 + 运行证据 + 轨迹入口
const auditBefore = await page.evaluate(() => {
  const d = document.getElementById("audit-details");
  return { exists: !!d, open: d ? d.open : null,
    summary: d ? d.querySelector(".audit-summary")?.textContent : "" };
});
check("audit-details 存在且默认关闭，summary 为技术审计入口",
  auditBefore.exists && auditBefore.open === false &&
  auditBefore.summary.includes("本次如何得出（技术审计）") &&
  auditBefore.summary.includes("openJiuwen Workflow+Runner"),
  JSON.stringify(auditBefore));
await page.evaluate(() => { document.getElementById("audit-details").open = true; });
await page.waitForTimeout(300);
const audit = await page.evaluate(() => {
  const d = document.getElementById("audit-details");
  const status = d.querySelector(".audit-status")?.textContent || "";
  const rt = document.getElementById("official-runtime")?.textContent || "";
  const title = document.getElementById("official-title")?.textContent || "";
  const badge = document.getElementById("official-badge")?.textContent || "";
  const chain = document.getElementById("official-chain")?.textContent || "";
  return { open: d.open, status, rt, title, badge, chain,
    evInAudit: d.contains(document.getElementById("official-evidence")) };
});
// 本机未安装 openjiuwen SDK 时 runtime=offline.Orchestrator → 如实显示「离线回退运行」；
// SDK 存在时显示「本地 openJiuwen 编排已运行」。两种形态都必须无「官方认证/官方背书」字样。
const auditOk = audit.open &&
  audit.status.includes("4 个业务组件对应") && audit.status.includes("本地模块") && audit.status.includes("未实现（路线图）") &&
  audit.badge.includes("本地 openJiuwen 编排证据（开源框架）") &&
  audit.evInAudit &&
  !audit.rt.includes("官方") && !audit.title.includes("官方") && !audit.badge.includes("官方认证");
const auditSdkForm = audit.rt.includes("运行证据：openjiuwen") && audit.title.includes("本地 openJiuwen 编排已运行");
const auditOfflineForm = audit.rt.includes("运行证据：离线回退") && audit.title === "离线回退运行";
check("audit-details 展开：4 个业务组件状态文本 + 本地编排证据徽标 + 运行证据行（SDK 形态或如实离线回退，均无「官方认证」）",
  auditOk && (auditSdkForm || auditOfflineForm),
  JSON.stringify(audit).slice(0, 400));

// 6. 查看运行轨迹仍打开抽屉，标题为 openJiuwen Workflow 运行轨迹（技术审计）
await page.locator("#trace-toggle").click();
await page.waitForTimeout(500);
const trace = await page.evaluate(() => {
  const box = document.getElementById("workflow-trace");
  const drawer = document.getElementById("trace-drawer");
  const h2 = drawer.querySelector("h2")?.textContent || "";
  return { text: box ? box.textContent : "", visible: !!(box && box.offsetWidth > 0),
    drawerOpen: !!drawer && drawer.classList.contains("open"), h2,
    flow: box ? box.querySelector(".trace-flow")?.textContent : "" };
});
check("trace-toggle 打开抽屉：openJiuwen Workflow 运行轨迹（技术审计）+ Start→4 角色→End + trace 分组",
  trace.drawerOpen && trace.visible && trace.h2.includes("openJiuwen Workflow 运行轨迹（技术审计）") &&
  trace.text.includes("PolicyWatcher") && trace.text.includes("MaterialComposer") &&
  trace.flow.includes("Start") && trace.flow.includes("End") &&
  trace.text.includes("条 trace") && !trace.text.includes("官方"),
  JSON.stringify(trace).slice(0, 300));
await page.keyboard.press("Escape");
await page.waitForTimeout(400);
await page.evaluate(() => { const d = document.getElementById("audit-details"); if (d) d.open = false; });

// 7. 样例 A 按钮文案 + 填入后计数 4/1/0
const btnTxt = await page.evaluate(() => ({
  a: document.getElementById("preset-sample")?.textContent || "",
  c: document.getElementById("preset-food")?.textContent || "",
  go: document.getElementById("go")?.textContent || "",
}));
check("样例按钮：填入样例 A：常州阿尔法（86人）/ 填入样例 C：杭州味远餐饮 / 开始核对",
  btnTxt.a === "填入样例 A：常州阿尔法（86人）" &&
  btnTxt.c === "填入样例 C：杭州味远餐饮" && btnTxt.go.includes("开始核对"),
  JSON.stringify(btnTxt));
await page.locator("#preset-sample").click();
await page.waitForTimeout(2000);
const countA = await page.evaluate(() => ({
  strong: document.getElementById("count-strong").textContent.trim(),
  check: document.getElementById("count-check").textContent.trim(),
  na: document.getElementById("count-na").textContent.trim(),
  summary: document.getElementById("result-summary").textContent,
}));
check("样例 A 重核后 4/1/0 且摘要数字来自接口",
  countA.strong === "04" && countA.check === "01" && countA.na === "00" &&
  countA.summary.includes("4 条强匹配、1 条需确认、0 条不适用"),
  JSON.stringify(countA));

// 8. 样例 C → 0/0/5 且 NA 组自动展开；首屏 scope 边界完整
await page.locator("#preset-food").click();
await page.waitForTimeout(2200);
const countC = await page.evaluate(() => {
  const na = document.querySelector(".group-na");
  return {
    strong: document.getElementById("count-strong").textContent.trim(),
    check: document.getElementById("count-check").textContent.trim(),
    na: document.getElementById("count-na").textContent.trim(),
    naOpen: na ? na.open : null,
    naRows: na ? na.querySelectorAll(".verdict-row").length : 0,
    summary: document.getElementById("result-summary").textContent,
  };
});
check("样例 C 重核后 0/0/5 且不适用组自动展开（0/0/5 场景）",
  countC.strong === "00" && countC.check === "00" && countC.na === "05" &&
  countC.naOpen === true && countC.naRows === 5,
  JSON.stringify(countC));
const scopeTxt = await page.evaluate(() => ({
  hero: document.querySelector(".hero .scope-line")?.textContent || "",
  result: document.querySelector(".result-scope")?.textContent || "",
  strongDef: document.getElementById("strong-definition")?.textContent || "",
}));
check("scope 边界：首屏完整边界句 + 结果区口径 + 强匹配定义句",
  scopeTxt.hero.includes("给小微企业主 / 财务 / 园区服务人员") &&
  scopeTxt.hero.includes("库外直接拒答") &&
  scopeTxt.hero.includes("不构成法律/税务意见") &&
  scopeTxt.result.includes("仅基于 9 份 gov.cn 原文 / 5 条政策") &&
  scopeTxt.strongDef.includes("不代表资格认定、审批结果、必然能领或资金到账"),
  JSON.stringify(scopeTxt).slice(0, 300));

// 9. dossier 新名称：点 #make-dossier 打开同一 overlay
await page.evaluate(() => { const d = document.getElementById("audit-details"); if (d) d.open = false; });
await page.locator("#make-dossier").click();
await page.waitForTimeout(400);
const dossier = await page.evaluate(() => {
  const o = document.getElementById("dossier-overlay");
  const h2 = o.querySelector("h2")?.textContent || "";
  const footer = o.querySelector(".dossier-footer")?.textContent || "";
  return { open: o.classList.contains("open"), h2, footer };
});
check("dossier：标题「申报依据与材料草稿（非官方申报表）」+ footer 边界文案",
  dossier.open && dossier.h2.includes("申报依据与材料草稿（非官方申报表）") &&
  dossier.footer.includes("不代申报、不构成法律/税务意见"),
  JSON.stringify(dossier));
await page.keyboard.press("Escape");
await page.waitForTimeout(300);

// 10. 响应式 + 控制台
await page.evaluate(() => window.scrollTo(0, 0));
await page.waitForTimeout(300);
const ov1 = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
check("1440×900 无横向溢出", ov1.sw <= ov1.cw + 1, JSON.stringify(ov1));
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(600);
const mob = await page.evaluate(() => ({
  sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
  heroPos: !!document.querySelector(".hero-positioning"),
}));
check("390×844 无横向溢出且 hero-positioning 存在",
  mob.sw <= mob.cw + 1 && mob.heroPos, JSON.stringify(mob));
await page.screenshot({ path: `${SHOTS}/official_mobile_390.png` });
await page.setViewportSize({ width: 1440, height: 900 });
await page.waitForTimeout(400);
await page.evaluate(() => { document.getElementById("audit-details").open = true; document.getElementById("audit-details").scrollIntoView({ block: "start" }); });
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/official_audit_1440.png` });
await page.evaluate(() => { const d = document.getElementById("audit-details"); if (d) d.open = false; window.scrollTo(0, 0); });
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/official_hero_1440.png` });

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