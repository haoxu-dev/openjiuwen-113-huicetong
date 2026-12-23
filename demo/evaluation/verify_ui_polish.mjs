// 惠策通 · v23 UI 打磨实测（A 首屏能力来源 + C 一页办事清单 + 小助手）
// 断言：#built-with 可见且文案合规（含 openJiuwen/开源智能体框架/本地运行、不含「官方」、不含 Workflow+Runner/gov.cn）；
//       #onepager 可见、标题「一页办事清单」、样例 A 4 chips + 缺字段提示、下载按钮触发真实 download（与 #download-report 同函数）；
//       样例 C 空态「本次没有对上的条目」+ 暂无；1440/390 无横向溢出；0 pageerror/console error；
//       既有 #download-report 行为不变（仍可重复下载）。
//       v23 视觉体系：.onepager-paper 暗玻璃非白底、.guide-card 玫瑰灰玻璃、.guide-kicker 小标、标题不变且无重叠。
// 依赖：本地 Node + Playwright + Edge；默认测试地址 http://127.0.0.1:8858（POLISH_BASE 优先）
// 用法：POLISH_BASE=http://127.0.0.1:8861 node demo/evaluation/verify_ui_polish.mjs
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(__dirname, "..", "..");
const BASE = process.env.POLISH_BASE || process.env.OFFICIAL_BASE || "http://127.0.0.1:8858";
const SHOTS = process.env.POLISH_SHOTS || path.join(REPO, "out", "ui_polish_shots");
const EDGE = process.env.POLISH_EDGE || process.env.GUIDE_EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PLAYWRIGHT = process.env.POLISH_PLAYWRIGHT || process.env.GUIDE_PLAYWRIGHT || "C:/Users/haoxu/node_modules/playwright/index.mjs";
fs.mkdirSync(SHOTS, { recursive: true });

const PASS = [];
const FAIL = [];
const ERRORS = [];
const consoleErrors = [];
const check = (name, cond, detail = "") => {
  const item = name + (cond ? "" : ` [${detail}]`);
  (cond ? PASS : FAIL).push(item);
};

async function waitCounts(page, expected, timeout = 8000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const c = await page.evaluate(() => ({
      strong: document.getElementById("count-strong")?.textContent.trim() || "",
      check: document.getElementById("count-check")?.textContent.trim() || "",
      na: document.getElementById("count-na")?.textContent.trim() || "",
    }));
    if (c.strong === expected.strong && c.check === expected.check && c.na === expected.na) return true;
    await page.waitForTimeout(150);
  }
  return false;
}

const { chromium } = await import(pathToFileURL(PLAYWRIGHT).href);
const browser = await chromium.launch({ executablePath: EDGE, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
const page = await ctx.newPage();
page.on("pageerror", (e) => ERRORS.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
// 首屏默认自动跑样例 A（04/01/00）
await waitCounts(page, { strong: "04", check: "01", na: "00" });
await page.waitForTimeout(600);

// 1. #built-with 在 .hero-top 右上角可见且文案合规（v23：替代旧「查看技术说明」pill）
const bw = await page.evaluate(() => {
  const b = document.getElementById("built-with");
  if (!b) return null;
  const r = b.getBoundingClientRect();
  const st = getComputedStyle(b);
  return {
    text: b.textContent.trim(),
    visible: r.width > 0 && r.height > 0 && st.visibility !== "hidden" && st.display !== "none" &&
      r.top >= 0 && r.top < window.innerHeight,
    inHeroTop: !!document.querySelector(".hero-top")?.contains(b),
    fontSize: parseFloat(st.fontSize),
    link: b.querySelector("a")?.href || "",
    role: b.getAttribute("role") || "",
    localPillExists: !!document.querySelector(".local-pill"),
    navHasTech: [...document.querySelectorAll(".nav a")].some(a => a.textContent.trim() === "技术说明"),
  };
});
check("1) #built-with 在 .hero-top 内可见、字号≥11、含 openJiuwen/开源智能体框架/本地运行、链接含 openjiuwen.com、role=note、无「官方」；无 .local-pill、nav 仍含「技术说明」",
  !!bw && bw.visible && bw.inHeroTop && bw.fontSize >= 11 &&
  bw.text.includes("openJiuwen") && bw.text.includes("开源智能体框架") && bw.text.includes("本地运行") &&
  bw.link.includes("openjiuwen.com") && bw.role === "note" &&
  !bw.text.includes("官方") && !bw.localPillExists && bw.navHasTech,
  JSON.stringify(bw));

// 2. #onepager 可见、标题、位置在 result-overview 与 result-grid 之间
const op = await page.evaluate(() => {
  const s = document.getElementById("onepager");
  if (!s) return null;
  const r = s.getBoundingClientRect();
  const overview = document.querySelector(".result-top.result-overview");
  const grid = document.querySelector(".result-grid");
  const title = s.querySelector(".op-title")?.textContent || "";
  return {
    visible: r.width > 0 && r.height > 0 && getComputedStyle(s).display !== "none",
    title,
    paper: !!s.querySelector(".onepager-paper"),
    stamp: s.querySelector(".op-stamp")?.textContent || "",
    stampAria: s.querySelector(".op-stamp")?.getAttribute("aria-label") || "",
    nonofficial: s.querySelector(".op-nonofficial")?.textContent || "",
    between: !!(overview && grid &&
      (overview.compareDocumentPosition(s) & Node.DOCUMENT_POSITION_FOLLOWING) &&
      (s.compareDocumentPosition(grid) & Node.DOCUMENT_POSITION_FOLLOWING)),
  };
});
check("2) #onepager 可见、标题含「一页办事清单」、非官方标签/提示印章/纸张容器存在、位于总览与结果网格之间",
  !!op && op.visible && op.title.includes("一页办事清单") && op.paper &&
  op.stamp.includes("先核对") && op.stampAria.includes("非官方") &&
  op.nonofficial.includes("非官方") && op.between,
  JSON.stringify(op));

// 3. 样例 A 初始：企业名 + 4 条强匹配 chip + 缺字段提示
const opA = await page.evaluate(() => ({
  company: document.getElementById("op-company")?.textContent || "",
  summary: document.getElementById("op-summary")?.textContent || "",
  chips: [...document.querySelectorAll("#op-strong .op-chip")].map(c => c.textContent.trim()),
  next: document.getElementById("op-next")?.textContent || "",
  footnote: document.getElementById("op-footnote")?.textContent || "",
}));
check("3) 样例 A：#op-company 含企业名；#op-strong 4 个 chip；#op-next 含「创新型中小企业认定状态」；摘要 4 条口径",
  opA.company.includes("常州阿尔法") &&
  opA.chips.length === 4 &&
  opA.next.includes("创新型中小企业认定状态") &&
  opA.summary.includes("本次先看 4 条") && opA.summary.includes("还有 1 条补齐信息后重算"),
  JSON.stringify(opA).slice(0, 400));
check("3b) #op-footnote 固定边界文案完整且首句标明非官方表格",
  opA.footnote.includes("非官方表格") &&
  opA.footnote.includes("只基于 9 份 gov.cn 原文 / 5 条政策") &&
  opA.footnote.includes("不代申报、不汇总金额、不代表到账"),
  JSON.stringify(opA.footnote));

// 4. #download-onepager 真实 download：文件名 + 内容；可重复点击
const dl1Promise = page.waitForEvent("download", { timeout: 8000 }).catch(() => null);
await page.locator("#download-onepager").click();
const dl1 = await dl1Promise;
let dl1Ok = false, dl1Name = "";
if (dl1) {
  dl1Name = dl1.suggestedFilename();
  const txt = fs.readFileSync(await dl1.path(), "utf8");
  dl1Ok = /^惠策通核对报告-.+\.html$/.test(dl1Name) && txt.includes("惠策通 · 政策核对报告");
}
check("4) #download-onepager 触发真实 download：文件名 惠策通核对报告-*.html + 内容含报告标题",
  dl1Ok, { name: dl1Name });
const dl2Promise = page.waitForEvent("download", { timeout: 8000 }).catch(() => null);
await page.locator("#download-onepager").click();
const dl2 = await dl2Promise;
check("4b) #download-onepager 可再次点击并再次下载", !!dl2, dl2 ? dl2.suggestedFilename() : "no download event");

// 5. 既有 #download-report 仍存在且行为不变
const drBtn = await page.evaluate(() => {
  const b = document.getElementById("download-report");
  return !!b && b.textContent.trim() === "下载核对报告" &&
    !!b.closest(".result-actions") && !b.disabled;
});
const dl3Promise = page.waitForEvent("download", { timeout: 8000 }).catch(() => null);
await page.locator("#download-report").click();
const dl3 = await dl3Promise;
let dl3Ok = false;
if (dl3) {
  const txt = fs.readFileSync(await dl3.path(), "utf8");
  dl3Ok = /^惠策通核对报告-.+\.html$/.test(dl3.suggestedFilename()) && txt.includes("惠策通 · 政策核对报告");
}
check("5) 既有 #download-report 存在、文案不变、仍可真实下载同格式报告",
  drBtn && dl3Ok, { btn: drBtn, dl: dl3 ? dl3.suggestedFilename() : null });

// 6. 样例 C（0/0/5）空态：摘要空态句 + 暂无 + 还差什么有内容
await page.locator("#preset-food").click();
const gotC = await waitCounts(page, { strong: "00", check: "00", na: "05" });
await page.waitForTimeout(600);
const opC = await page.evaluate(() => ({
  company: document.getElementById("op-company")?.textContent || "",
  summary: document.getElementById("op-summary")?.textContent || "",
  chips: [...document.querySelectorAll("#op-strong .op-chip")].map(c => c.textContent.trim()),
  next: document.getElementById("op-next")?.textContent || "",
}));
check("6) 样例 C 重核后 0/0/5 且清单空态：摘要含「本次没有对上的条目」、#op-strong 显示「暂无强匹配政策」、#op-next 有内容",
  gotC &&
  opC.summary.includes("本次没有对上的条目") &&
  opC.chips.length === 1 && opC.chips[0] === "暂无强匹配政策" &&
  opC.next.length > 4 &&
  opC.company.includes("杭州味远"),
  JSON.stringify(opC).slice(0, 300));

// 7. 响应式：1440×900 与 390×844 无横向溢出
const ov1440 = await page.evaluate(() => ({
  sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
}));
check("7) 1440×900 无横向溢出", ov1440.sw <= ov1440.cw + 1, JSON.stringify(ov1440));
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(600);
const ov390 = await page.evaluate(() => ({
  sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
  opVisible: (() => { const s = document.getElementById("onepager"); if (!s) return false; const r = s.getBoundingClientRect(); return r.width > 0; })(),
  bwVisible: (() => { const b = document.getElementById("built-with"); if (!b) return false; const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.right <= 391 && r.left >= -1; })(),
}));
check("7b) 390×844 无横向溢出、#onepager 仍可见、右上角 #built-with 完整可见且不溢出",
  ov390.sw <= ov390.cw + 1 && ov390.opVisible && ov390.bwVisible, JSON.stringify(ov390));
await page.screenshot({ path: `${SHOTS}/polish_mobile_390.png` });
await page.setViewportSize({ width: 1440, height: 900 });
await page.waitForTimeout(400);
await page.evaluate(() => { document.getElementById("onepager")?.scrollIntoView({ block: "center" }); });
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/polish_onepager_1440.png` });
await page.evaluate(() => window.scrollTo(0, 0));
await page.waitForTimeout(400);
await page.screenshot({ path: `${SHOTS}/polish_hero_1440.png` });

// 8. .built-with 不堆技术术语（Workflow+Runner / gov.cn 等）
const bwTerm = await page.evaluate(() => {
  const b = document.getElementById("built-with");
  return b ? b.textContent : "";
});
check("8) .built-with 不含 Workflow+Runner / gov.cn / Workflow / Runner 等技术术语",
  !/Workflow|Runner|gov\.cn/i.test(bwTerm), bwTerm);

// 8b. 多个 verdict 共享 missing 字段时去重（行业仍需保留）
const dedupe = await page.evaluate(() => {
  window.__renderOnePager([
    { level: "需确认", policy_name: "甲", missing: ["innovative_sme_certified"] },
    { level: "需确认", policy_name: "乙", missing: ["innovative_sme_certified", "industry"] },
  ], { name: "去重测试企业" });
  const text = document.getElementById("op-next")?.textContent || "";
  return { text, count: (text.match(/创新型中小企业认定状态/g) || []).length };
});
check("8b) 多 verdict 共享 missing 字段只显示一次且保留其它字段",
  dedupe.count === 1 && dedupe.text.includes("行业"), JSON.stringify(dedupe));

// 10. v23 视觉体系 · .onepager-paper 暖调暗玻璃（非白纸底）+ 无横线纹理
const paperStyle = await page.evaluate(() => {
  const p = document.querySelector(".onepager-paper");
  if (!p) return null;
  const st = getComputedStyle(p);
  const before = getComputedStyle(p, "::before");
  return {
    backgroundImage: st.backgroundImage,
    backgroundColor: st.backgroundColor,
    beforeImage: before.backgroundImage,
    beforeContent: before.content,
  };
});
const isLightBg = /^rgb\((2[0-5]\d|1\d\d),\s*(2[0-5]\d|1\d\d),\s*(2[0-5]\d|1\d\d)\)$/i.test(paperStyle?.backgroundColor || "");
const hasLineTexture = !!paperStyle &&
  (paperStyle.beforeImage.includes("repeating-linear-gradient") ||
   /repeating-linear-gradient/.test(paperStyle.backgroundImage));
check("10) .onepager-paper 计算样式：backgroundImage 含 gradient、backgroundColor 非白（非浅底）、无 repeating-linear-gradient 横线纹理（v23 去横线）",
  !!paperStyle &&
  /gradient/i.test(paperStyle.backgroundImage) &&
  !/rgb\(251,\s*248,\s*240\)|rgb\(246,\s*241,\s*229\)/i.test(paperStyle.backgroundColor) &&
  !isLightBg && !hasLineTexture,
  JSON.stringify(paperStyle));

// 11. v23 视觉体系 · .op-title 浅色字（暗底上）+ #download-onepager 暖沙按钮
const opTitleStyle = await page.evaluate(() => {
  const t = document.querySelector(".op-title");
  const b = document.getElementById("download-onepager");
  if (!t || !b) return null;
  return {
    titleColor: getComputedStyle(t).color,
    btnBg: getComputedStyle(b).backgroundColor,
  };
});
check("11) .op-title 计算样式为浅色（rgb(248,244,240））、#download-onepager 背景为暖沙（rgb(216,181,150）",
  !!opTitleStyle &&
  opTitleStyle.titleColor === "rgb(248, 244, 240)" &&
  opTitleStyle.btnBg === "rgb(216, 181, 150)",
  JSON.stringify(opTitleStyle));

// 12. v23 视觉体系 · .guide-card 玫瑰灰暗玻璃 + .guide-kicker 小标
const guideCardStyle = await page.evaluate(() => {
  const c = document.querySelector(".guide-card");
  if (!c) return null;
  const st = getComputedStyle(c);
  const kicker = c.querySelector(".guide-kicker")?.textContent || "";
  return {
    backgroundImage: st.backgroundImage,
    borderColor: st.borderColor,
    kicker,
  };
});
check("12) .guide-card 计算样式：backgroundImage 含 gradient、border-color 含玫瑰（rgba(211,138,168）、.guide-kicker 文案=「核对小助手」",
  !!guideCardStyle &&
  /gradient/i.test(guideCardStyle.backgroundImage) &&
  /rgba\(211,\s*138,\s*168/i.test(guideCardStyle.borderColor) &&
  guideCardStyle.kicker.trim() === "核对小助手",
  JSON.stringify(guideCardStyle));

// 13. v23 视觉体系 · .guide-card-title 仍精确「补信息 / 追问」且布局无重叠/溢出
const guideLayout = await page.evaluate(() => {
  const card = document.querySelector(".guide-card");
  const title = document.querySelector(".guide-card-title");
  const grid = document.querySelector(".result-grid");
  if (!card || !title || !grid) return null;
  const cardRect = card.getBoundingClientRect();
  const titleRect = title.getBoundingClientRect();
  const gridRect = grid.getBoundingClientRect();
  return {
    titleText: title.textContent,
    cardInGrid: !!grid.contains(card),
    noOverflow: cardRect.right <= gridRect.right + 1 && cardRect.left >= gridRect.left - 1,
    titleInsideCard: titleRect.right <= cardRect.right && titleRect.left >= cardRect.left,
  };
});
check("13) .guide-card-title 仍精确「补信息 / 追问」（不因新增 kicker 改变）、.guide-card 在 .result-grid 内且无溢出/重叠",
  !!guideLayout &&
  guideLayout.titleText === "补信息 / 追问" &&
  guideLayout.cardInGrid &&
  guideLayout.noOverflow &&
  guideLayout.titleInsideCard,
  JSON.stringify(guideLayout));

// 14. v23 视觉体系 · 390 下清单可见、无横向滚动、脚注/按钮在容器内
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(600);
const mobileOverlap = await page.evaluate(() => {
  const onepager = document.getElementById("onepager");
  const paper = document.querySelector(".onepager-paper");
  const footnote = document.querySelector(".op-footnote");
  const btn = document.getElementById("download-onepager");
  const guide = document.getElementById("guide-card");
  if (!onepager || !paper || !footnote || !btn || !guide) return { ok: false, reason: "missing elements" };
  const opRect = onepager.getBoundingClientRect();
  const paperRect = paper.getBoundingClientRect();
  const fnRect = footnote.getBoundingClientRect();
  const btnRect = btn.getBoundingClientRect();
  const guideRect = guide.getBoundingClientRect();
  return {
    ok: opRect.width > 0 && fnRect.top >= paperRect.top && fnRect.bottom <= paperRect.bottom + 1 &&
      btnRect.left >= paperRect.left && btnRect.right <= paperRect.right + 1,
    noHorizScroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1,
    onePagerVisible: opRect.width > 0 && opRect.height > 0,
    guideVisible: guideRect.width > 0 && guideRect.height > 0,
  };
});
check("14) 390 下 #onepager/#guide-card 可见、document 无横向滚动、脚注/按钮在容器内不溢出",
  !!mobileOverlap && mobileOverlap.ok && mobileOverlap.noHorizScroll && mobileOverlap.onePagerVisible && mobileOverlap.guideVisible,
  JSON.stringify(mobileOverlap));

// 9. 0 pageerror / 0 console error（除预期网络失败）
const realErrors = consoleErrors.filter((t) => !/Failed to load resource|net::ERR|ERR_CONNECTION/i.test(t));
check("9) 0 pageerror / 0 console error（除预期网络失败）",
  ERRORS.length === 0 && realErrors.length === 0,
  `${ERRORS.join("; ").slice(0, 160)} | ${realErrors.join("; ").slice(0, 160)}`);

await browser.close();
console.log("=".repeat(60));
PASS.forEach((n, i) => console.log(`PASS ${String(i + 1).padStart(2, "0")} ${n}`));
FAIL.forEach((n) => console.log(`FAIL ${n}`));
console.log("=".repeat(60));
console.log(`通过 ${PASS.length} 项，失败 ${FAIL.length} 项`);
process.exit(FAIL.length ? 1 : 0);