// 惠策通 · v22 引导式助手层 Playwright+Edge 实测
// 在 v10 的 35 项断言基础上，更新与新布局匹配：助手卡标题「补信息 / 追问」、
// 首屏无技术徽标、audit-details 技术审计折叠、三值分组渲染、NA 组自动展开、
// 需确认行 missing 摘要、强匹配定义句、dossier 新名称、390 无溢出、0 console error。
// 依赖：本地 Node + Playwright（C:/Users/haoxu/node_modules/playwright）+ Edge。
// 用法：GUIDE_BASE=http://127.0.0.1:8855 node demo/evaluation/verify_guide_ui.mjs
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";
import { fileURLToPath as _fu } from "node:url";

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

// ---- 0. 首屏：无技术徽标 + 主名/副标题 + 导航 + 结果区 audit-details 默认关闭 ----
await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
const heroV22 = await page.evaluate(() => {
  const badge = document.getElementById("official-badge");
  const heroEl = document.getElementById("hero");
  const audit = document.getElementById("audit-details");
  return {
    badgeInHero: !!(badge && heroEl && heroEl.contains(badge)),
    brand: (document.querySelector(".hero-brand")?.textContent || ""),
    role: (document.querySelector(".hero-role")?.textContent || ""),
    nav: [...document.querySelectorAll(".nav a")].map(a => a.textContent.trim()),
    builtWith: (() => { const b = document.getElementById("built-with"); return b ? b.textContent.trim() : ""; })(),
    builtWithLink: (() => { const b = document.getElementById("built-with")?.querySelector("a"); return b ? b.href : ""; })(),
    localPillExists: !!document.querySelector(".local-pill"),
    auditExists: !!audit, auditOpen: audit ? audit.open : null,
  };
});
check("v22 首屏无技术徽标 + 主名/副标题可见 + 导航四链接 + 右上角来源标（openJiuwen/本地运行、无「官方」），无「查看技术说明」pill",
  !heroV22.badgeInHero && heroV22.brand.includes("惠策通 · 政策兑现智能体") &&
  heroV22.role.includes("小微企业政策核对助手") &&
  heroV22.nav.join("|") === "开始核对|政策原文|看示例|技术说明" &&
  heroV22.builtWith.includes("openJiuwen") && heroV22.builtWith.includes("本地运行") &&
  !heroV22.builtWith.includes("官方") && heroV22.builtWithLink.includes("openjiuwen.com") &&
  !heroV22.localPillExists,
  JSON.stringify(heroV22));
check("v22 audit-details 存在且默认关闭（技术审计折叠）",
  heroV22.auditExists && heroV22.auditOpen === false, JSON.stringify(heroV22));

// ---- 1. 默认示例：#go → 04/01/00；助手可见；强匹配定义句 + 分组 ----
const guideCollapsedBefore = await page.evaluate(() => document.getElementById("guide-panel")?.hidden === true);
const guideTitle = await page.evaluate(() => document.querySelector(".guide-card-title")?.textContent || "");
check("助手卡标题改为「补信息 / 追问」且默认收拢",
  guideTitle === "补信息 / 追问" && guideCollapsedBefore, guideTitle);
await page.locator("#guide-toggle").click();
await page.waitForTimeout(250);
let c = await counts(page);
check("默认示例初始计数 04/01/00", c.strong === "04" && c.check === "01" && c.na === "00", JSON.stringify(c));
check("助手卡点击展开后可见识别/追问/建议",
  await page.evaluate(() => {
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
// A 样例 na=0：不渲染 .group-na 组，而显示「本次 0 条不适用」小字
check("v22 结果区强匹配定义句 + 三值分组顺序 + 需确认行 missing 摘要 + A 样例 na=0 无 NA 组",
  await page.evaluate(() => {
    const def = document.getElementById("strong-definition")?.textContent || "";
    const titles = [...document.querySelectorAll(".verdict-group .group-title")].map(t => t.textContent.trim());
    const missing = [...document.querySelectorAll(".group-check .missing-line")].map(m => m.textContent);
    const na = document.querySelector(".group-na");
    const naEmpty = document.querySelector(".group-na-empty")?.textContent || "";
    return def.startsWith("“强匹配”指填报信息与原文全部硬性条件初步相符") &&
      /^强匹配（\d+ 条）$/.test(titles[0]) && titles[1] === "需确认（补齐后重算）" &&
      missing.length >= 1 && missing.some(t => t.includes("需补：")) &&
      !na && naEmpty.includes("本次 0 条不适用");
  }),
  await page.evaluate(() => JSON.stringify({
    def: document.getElementById("strong-definition")?.textContent,
    titles: [...document.querySelectorAll(".verdict-group .group-title")].map(t => t.textContent),
    missing: [...document.querySelectorAll(".group-check .missing-line")].map(m => m.textContent),
    naEmpty: document.querySelector(".group-na-empty")?.textContent,
  })));
// SDK 存在时显示「本地 openJiuwen 编排已运行」；本机未装 SDK 时如实显示「离线回退运行」。
check("v22 运行证据移入 audit-details（本地 openJiuwen 编排形态或如实离线回退，均无「官方认证」）",
  await page.evaluate(() => {
    const audit = document.getElementById("audit-details");
    const rt = document.getElementById("official-runtime")?.textContent || "";
    const title = document.getElementById("official-title")?.textContent || "";
    const inAudit = !!(audit && audit.contains(document.getElementById("official-evidence")));
    const noOfficial = !rt.includes("官方") && !title.includes("官方");
    const sdkForm = rt.includes("运行证据：openjiuwen") && title.includes("本地 openJiuwen 编排已运行");
    const offForm = rt.includes("运行证据：离线回退") && title === "离线回退运行";
    return inAudit && noOfficial && (sdkForm || offForm);
  }),
  await page.evaluate(() => JSON.stringify({
    rt: document.getElementById("official-runtime")?.textContent,
    title: document.getElementById("official-title")?.textContent,
  })));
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

// ---- 3. 点味远 → 00/00/05 且 NA 组自动展开 ----
await page.locator("#preset-food").click();
check("味远餐饮计数 00/00/05", await waitCounts(page, { strong: "00", check: "00", na: "05" }),
  JSON.stringify(await counts(page)));
check("v22 味远 0/0/5 时不适用组自动展开（5 行）",
  await page.evaluate(() => {
    const na = document.querySelector(".group-na");
    return na && na.open === true && na.querySelectorAll(".verdict-row").length === 5;
  }),
  await page.evaluate(() => { const na = document.querySelector(".group-na"); return na ? { open: na.open, rows: na.querySelectorAll(".verdict-row").length } : null; }));
check("味远：助手不追问创新型（行业排除）",
  await page.evaluate(() => {
    const qs = document.getElementById("guide-qs").textContent;
    return !qs.includes("创新型中小企业认定？");
  }));
await page.screenshot({ path: `${SHOTS}/guide_food.png`, fullPage: false });

// ---- 4. chip 即时重算：改纳税人 ----
await page.locator("#preset-sample").click();
await waitCounts(page, { strong: "04", check: "01", na: "00" });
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
const uncertainBtn = page.locator("#guide-qs .g-opt", { hasText: "不确定" }).first();
if (await uncertainBtn.count()) {
  await uncertainBtn.click();
  await page.waitForTimeout(1200);
  const c2 = await counts(page);
  check("不确定作答后不出现未验证强判（计数合法）",
    ["00","01","02","03","04","05"].includes(c2.strong) && ["00","01","02","03","04","05"].includes(c2.check),
    JSON.stringify(c2));
}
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

// ---- 6. 模型辅助模式 ----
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
await page.evaluate(() => {
  const btn = document.querySelector('[data-action="tech"]');
  if (btn) btn.click();
});
await page.waitForTimeout(400);
await page.fill("#llm-base-url", MODEL_BASE);
await page.fill("#llm-model", MODEL_NAME);
await page.evaluate(() => document.getElementById("scrim").click());
await page.waitForTimeout(300);
await openAdvanced(page);
await page.locator("#mode-model").click();
await page.waitForTimeout(300);
check("填端点后模式提示更新",
  await page.evaluate(() => document.getElementById("mode-note").textContent.includes("模型辅助")),
  await page.evaluate(() => document.getElementById("mode-note").textContent));
check("填端点后模式提示含隐私口径（脱敏/不发判定金额）",
  await page.evaluate(() => {
    const t = document.getElementById("mode-note").textContent;
    return t.includes("发送前脱敏") && t.includes("不发送判定与金额") && t.includes("仅发送核对所需字段");
  }),
  await page.evaluate(() => document.getElementById("mode-note").textContent));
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
  await page.evaluate(() => document.getElementById("mode-note").textContent.includes("本句将发送至你配置的端点")),
  await page.evaluate(() => document.getElementById("mode-note").textContent));
check("模型模式：端点提示含隐私口径（仅核对字段/脱敏/不发判定金额）",
  await page.evaluate(() => {
    const t = document.getElementById("mode-note").textContent;
    return t.includes("仅发送核对所需字段") && t.includes("发送前脱敏") && t.includes("不发送判定与金额");
  }),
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

// ---- 9. v22 dossier 新名称 + audit 展开后 trace 可达 ----
await page.locator("#preset-sample").click();
await waitCounts(page, { strong: "04", check: "01", na: "00" });
await page.locator("#make-dossier").click();
await page.waitForTimeout(400);
const dossierV22 = await page.evaluate(() => {
  const o = document.getElementById("dossier-overlay");
  return { open: o.classList.contains("open"), h2: o.querySelector("h2")?.textContent || "",
    footer: o.querySelector(".dossier-footer")?.textContent || "" };
});
check("v22 dossier 标题「申报依据与材料草稿（非官方申报表）」+ footer 边界",
  dossierV22.open && dossierV22.h2.includes("申报依据与材料草稿（非官方申报表）") &&
  dossierV22.footer.includes("不代申报、不构成法律/税务意见"),
  JSON.stringify(dossierV22));
await page.keyboard.press("Escape");
await page.waitForTimeout(300);
await page.evaluate(() => { document.getElementById("audit-details").open = true; });
await page.waitForTimeout(200);
await page.locator("#trace-toggle").click();
await page.waitForTimeout(500);
const traceV22 = await page.evaluate(() => {
  const drawer = document.getElementById("trace-drawer");
  const box = document.getElementById("workflow-trace");
  return { open: drawer.classList.contains("open"), h2: drawer.querySelector("h2")?.textContent || "",
    text: box.textContent };
});
check("v22 audit 展开后 trace-toggle 打开抽屉：openJiuwen Workflow 运行轨迹（技术审计）",
  traceV22.open && traceV22.h2.includes("openJiuwen Workflow 运行轨迹（技术审计）") &&
  traceV22.text.includes("PolicyWatcher") && !traceV22.text.includes("官方"),
  JSON.stringify(traceV22).slice(0, 200));
await page.keyboard.press("Escape");
await page.waitForTimeout(300);
await page.evaluate(() => { const d = document.getElementById("audit-details"); if (d) d.open = false; });

// ---- 10. 响应式：1440×900 / 390×844 无横向溢出 ----
let ov = await noOverflow(page, 1440, 900);
check("1440×900 无横向溢出", ov.scrollW <= ov.clientW + 1, JSON.stringify(ov));
ov = await noOverflow(page, 390, 844);
check("390×844 无横向溢出", ov.scrollW <= ov.clientW + 1, JSON.stringify(ov));
await page.screenshot({ path: `${SHOTS}/guide_mobile_390.png`, fullPage: false });
await page.setViewportSize({ width: 1440, height: 900 });
await page.waitForTimeout(400);

// ---- 11. 控制台错误 ----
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