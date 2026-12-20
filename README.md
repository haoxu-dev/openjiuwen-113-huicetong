# 惠策通 · openJiuwen 智能体创新大赛复赛 DEMO



## 源代码个人仓地址



https://gitcode.com/TurboBrz/openjiuwen-113-huicetong


同一仓库的 AtomGit 地址：<https://atomgit.com/TurboBrz/openjiuwen-113-huicetong>（两站内容一致，任选其一可匿名访问）


## 项目文档（FAQ Q18 对 README 的要求逐项对应）

| 要求 | 位置 |
|---|---|
| 作品名称 | 惠策通 · 政策兑现智能体 |
| 项目介绍 | 本文件「包内目录」；`作品简介与创意说明.md` |
| 技术架构 | `docs/architecture.md`；架构图 `补充材料/01_系统架构图.png` |
| 应用场景 | `作品简介与创意说明.md` 第三节；`补充材料/03_需求与场景分析.md` |
| 依赖清单 | `demo/requirements.txt`；第三方依赖的来源/版本/协议/用途见 `补充材料/06_数据来源与合规说明.md` 1.3 节 |
| 部署步骤 | `docs/deployment.md`；本文件「一分钟跑起来」 |
| 快速上手教程 | `cd demo` → `python -m pip install -r requirements.txt` → `python start.py` → 浏览器打开 <http://127.0.0.1:8848/> |



## 一分钟跑起来



```bash

cd demo

python -m pip install -r requirements.txt

python start.py    # 一键：从随包 wheel 离线装官方 openJiuwen 运行时 + 启动服务

```



> `start.py` 会自动先跑 `setup_official_runtime.py`（本地 wheel、不联网、幂等）再启动服务。也可以分步执行 `python setup_official_runtime.py` + `python server.py`，效果相同。

> `setup_official_runtime.py` 用 zipfile 直接把随包 wheel 解到 `.sdk/`，不调用 pip、不写系统临时目录；只有 wheel 缺失或损坏才回退离线内核，判定结果逐项一致。



浏览器打开 <http://127.0.0.1:8848/>：界面是「策林 / THE POLICY GROVE」：月光与极光下的夜土生态——153 条政策是 153 粒带汉字关键词的发光种荚，铺在会呼吸的土壤里，地下根脉与孢子缓慢流动；页面打开先自动播放一段电影感开场（种子裂开→发光根网破土蔓延→点亮 153 粒种荚→光树绽放→孢子回落），随后定格为可玩的活体土壤。首屏左侧是书法标题「策林」+朱印「惠策通」，下方一个半嵌入土的古铜判词台（唯一输入框、撒下判词、填入示例企业、已识别摘要）；鼠标/手指在土壤上拖拽会拉出发光「探根」，划过的种子会亮起；点击任意种子抽出显示真实政策标题、原文片段与 gov.cn 锚点；输入企业情况时相关种子会朝判词台倾斜发光。点「撒下判词」后：强匹配种子破土长成高大发光金树、需确认长成半高玉树+未绽芽苞、不适用缩回土里显示「休眠 · 未触发」；树冠与地下根脉喷出光尘，右上给出 04 成材 / 01 待定 / 00 休眠真实计数；底部升起不透明暖纸「根纸」长卷，根节标签可切换 5 条判定，逐条给出结论、金额口径、缺字段可点「现在补上」（补完当场重算，需确认的玉树会当场长高变成金树）、可展开「看政策原文与锚点」与「申报材料草稿」；点树或「收拢根纸」可回到森林全景。右上「技术根系」进入「探入根系 · 技术细节」：核对流程四步、执行记录、重新跑一次、历史模型协作实录与回放、批量核对、通知渠道与记忆。点「查看模型协作实录」可看一次过往真实模型驱动协作的逐字记录（明确标注为历史真实运行、非本次现场实时模型调用）。页面已预填示例企业，点「撒下判词」即可核对。



评测页：<http://127.0.0.1:8848/static/zero.html>



自检：



```bash

python accept.py                 # 229 条验收断言

python selftest_ui.py            # 界面回归 24 项（策林夜土视觉/种荚与根纸/探根交互/树与根纸联动/补字段树升级/技术根系入口/单位/文案/解析/草稿/内联补字段）

python selftest.py               # 四企业形态判定分布

python selftest_official_memory.py  # 官方 LongTermMemory 经验层自检

python selftest_watchlist.py     # 巡检/去重/批量/IM 模板/向量记忆自检

python healthcheck_zero.py       # 评测页端到端自检（需 server.py 已启动）

python verify_ecosystem_evidence.py  # 生态贡献外部证据现场复核（只读 GET）

```



## 包内目录



| 目录 | 内容 |

|---|---|

| `demo/` | 可运行原型：服务端、四 Agent 编排、确定性内核、政策语料、评测页、自检脚本、JiuwenSwarm Skill、官方运行时 wheel、两段演示视频 |

| `docs/` | 技术方案、系统架构、部署说明 |

| `presentation/` | 15 页答辩 PPTX（第 10 页为生态贡献：4 个 PR（1 合并 / 3 在审）、五类 18 件资产（10 Skill / 4 SwarmSkill / 2 连接器 / 1 专家 / 1 专家团）与现场指标；第 14 页为团队介绍） |

| `补充材料/` | 8 类补充说明：架构图、创意亮点、需求场景、技术可行性、原型示意、数据合规、参考文档、官方评分口径证据对照 |



## 演示视频



- `demo/video/惠策通_DEMO_运行录像_1080p字幕版.mp4`：1920×1080、30 fps（1860 帧）、62 秒，单次连续录制未加速，内嵌中文解说字幕 + mov_text 字幕流。

- `demo/video/惠策通_JiuwenSwarm平台运行_1080p字幕版.mp4`：1920×1080，147 秒，平台自主调用 Skill 实录，内嵌中文解说字幕 + mov_text 字幕流。




- **硬字幕保险版**（推荐评委用浏览器/<video> 直接播放）：
  - `demo/video/惠策通_DEMO_运行录像_1080p字幕版_硬字幕.mp4`：字幕已烧进画面，无需播放器加载 mov_text 软字幕流；ffprobe 仅 1 条 h264 视频流。
  - `demo/video/惠策通_JiuwenSwarm平台运行_1080p字幕版_硬字幕.mp4`：同上，平台自主调用实录的硬字幕版。
  - `demo/demo_video.mp4` 是第一段硬字幕版的副本，方便按官方 4.2 建议目录直接找到演示视频。

两段均为 MP4、1080P、时长小于 5 分钟、大小小于 500 MB、含解说字幕。



## 页面与判定口径



判定分三值：相符（强匹配）、待补（需确认）、不适用。所有数值门槛从政策原文运行时抽取，

金额口径单独标注（应缴税额 / 加计扣除基数 / 无形资产摊销额），每条判定附政策原文出处链接。



自检实测分布：强匹配 7 / 需确认 7 / 不适用 6。



产品化链路通过 `/api/batch`（园区批量画像）、`/api/channels`（IM 模板与本地向量记忆）现场核验；`healthcheck_zero.py` 已把这两个接口纳入端到端检查。社区贡献：就社区既有 issue #3523（提出者非本队）提交的文档类修复 PR #12151（1 个文件 +7/−7）已于 2026-12-11 20:39 CST 由 openJiuwen-bot 合并进 develop，该 issue 已受理、截至 2026-12-19 仍开放；GitCode / GitHub 双 issue、已合并 PR、2026-12-20 提交的 2 个 skillhub 修复 PR（GitCode !381/!382 = GitHub #364/#365，待审）与 2026-12-21 提交的第 3 个 skillhub 修复 PR（GitCode !387，修平台注入占位符 MCP_PACKAGE_ENTRYPOINT 被误判为凭据，待审）与 Agentic Hub 当前状态（五类共 18 条资产记录：10 Skill / 4 SwarmSkill / 2 连接器 / 1 专家 / 1 专家团；2026-12-21 新增 13 件代码型资产（9 Skill / 3 SwarmSkill / 1 MCP 连接器）均通过 agentichub validate 与各自 selftest，另 10 件仅人设说明、无代码与自测的候选已从 Hub 删除，不凑数量）由 `verify_ecosystem_evidence.py` 现场只读复核，报告落在 `docs/ecosystem_external_evidence.txt`；Hub 政策匹配 Skill（asset_id=1c09526b10d24e899446635762f5350a）2026-12-10 19:35 CST 实测已公开上架（`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` HTTP 200 / total=1 / `moderation_status=APPROVED` / `visibility=public`，现场指标 装机6/点赞0/收藏0/浏览1），以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准；政策修订 SwarmSkill（asset_id=576d6b6989a0445eaf0c1c468b21ad64）2026-12-10 20:35 CST 实测也已公开上架（`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=576d6b6989a0445eaf0c1c468b21ad64` HTTP 200 / total=1 / `APPROVED` / `public`，现场指标 装机5/点赞0/收藏0/浏览0），以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准；合规 MCP 连接器v0.1.0 于 2026-12-10 提交后被审核驳回（登录个人中心实读 `moderation_status=REJECTED`），驳回原文：「该连接器依赖用户环境的 python3，可能导致不可用。建议使用uv 指令启动（exe 版本打包携带）。使用 python3 或者uv 因指令依赖，建议在描述和README中强调下软件环境需求信息。」已按意见修订为 v0.2.0：启动改为 `uv run`（不依赖用户环境的 python3），README 与描述写明软件环境要求，服务器固定 UTF-8 收发，自带协议自测 18 项全过，官方 `agentichub validate/pack` 通过；v0.2.0 已于 2026-12-20 重新提交到 Hub，登录个人中心实读为「审核中」，审核通过前不计入已上架资产；同日提交政策匹配 Skill v1.1.0（SKILL.md 验收口径更新为 229 条断言、新增两个跨领域复用样例，判定内核未变），审核中，线上公开版仍为 v1.0.0。



自演进经验层走官方 `openjiuwen.LongTermMemory` 变量记忆：同一画像第二次判定能读到上次真实缺失的字段提示，

不同画像不串；SDK 不可用时自动回退本地经验层，`python selftest_official_memory.py` 可离线复核。



## 结论与边界



本项目不调用模型 API、不联网、不需要 GPU；政策文本来自 gov.cn 公开文件，逐字引用并标注出处。

企业画像均为虚构测试数据。详细边界见 `docs/technical_solution.md` 与 `补充材料/06_数据来源与合规说明.md`。

