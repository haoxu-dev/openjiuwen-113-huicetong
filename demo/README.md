# 惠策通 · 可运行 DEMO

源代码个人仓地址：https://gitcode.com/TurboBrz/openjiuwen-113-huicetong

这是参赛材料里那份方案的**真实可运行实现**，不是示意图、不是伪代码。
输入一家企业的画像，五个智能体（一个调度加四个业务智能体）跑完流水线，输出每条政策的三值判定，
每条判定都带回指到 gov.cn 原文第几行的证据链。

---

## 一分钟跑起来

```bash
cd demo                       # zip 解压后脚本在 demo/ 子目录里
python -m pip install -r requirements.txt
python setup_official_runtime.py   # 一条命令，从随包 wheel 装官方 openJiuwen 运行时（不联网）
python server.py
```

然后浏览器打开 <http://127.0.0.1:8848/>

需要 Python 3.11 ~ 3.13（与随包官方 SDK 的 `Requires-Python: >=3.11,<3.14` 一致）。`requirements.txt` 已包含 Web 依赖与官方 SDK 的全部传递依赖，一次 `pip install -r requirements.txt` 即可装齐。主匹配流程**不需要 GPU、不需要模型 API**：
所有政策原文随包带上（`corpus.json`，33 KB），断网也能秒开判定。
如果 8848 端口已被占用，启动时设环境变量 `HUICE_PORT`（例如 `$env:HUICE_PORT=8859`）换端口即可，判定结果不依赖任何外部服务。

**官方引擎默认启用**：运行 `setup_official_runtime.py` 后，五个智能体由官方
`openjiuwen 0.1.21` 的 `Workflow + Runner` 图引擎调度，页面「执行轨迹」顶部和
`/api/runtime` 显示 `openjiuwen.Workflow`（`"active":"openjiuwen.Workflow","sdk_version":"0.1.21"`）。
该脚本从随包 `vendor/openjiuwen-0.1.21-py3-none-any.whl` 本地安装到 `.sdk/`，全程不联网、幂等可重跑。
若确实无法安装（如 Python 版本不符），`server.py` 自动回退到本地 `Orchestrator`，判定结果逐项一致。

### 真·智能体协作（模型驱动，可选）

`agentic.py` 是另一条**模型驱动**的多智能体运行时：调度角色先写调度计划，再由模型自主选择工具
（`survey_corpus` / `read_policy_clause` / `extract_gates` / `compare_profile` / `draft_material`）
读取真实原文、抽门槛、比画像、出材料，随后四个角色交叉复核并给企业建议。
模型地址只从环境变量 `HUICE_LLM_BASE_URL` 读取，配置缺失或调用失败时自动回退到确定性内核，
判定口径与秒开流程完全一致。模型只负责"想清楚该查什么、怎么解释"，所有数字和三值判定仍由
`core.py` 给出，模型无法编造政策数值。

页面「核对意见 → 多智能体执行轨迹（现场可验）」提供**现场重跑**入口：按当前画像现场规划要读哪几条政策原文、逐条调用工具读取带行号的原文、再由四个业务角色交叉复核；输出明确标注 `AgenticOrchestrator (规则规划+工具)`，不冒充模型思考，不依赖任何外部模型端点，判定与默认核对结果逐项一致。这是无需模型端点即可现场核验的多智能体协作路径。

若评审方配了模型端点，页面「用模型自主决策重跑」按钮会由 `/api/agentic/capability` 自动点亮；点击后走 `POST /api/agentic/run?mode=model`，由模型自主调度五角色、选工具、读原文、交叉复核，runtime 如实标注 `AgenticOrchestrator (模型+工具)`。端点只从服务端环境变量 `HUICE_LLM_BASE_URL` / `HUICE_LLM_MODEL` 读取，不随包交付、不写死地址或凭证；未配置时该按钮禁用，接口明确返回 503 `MODEL_ENDPOINT_NOT_CONFIGURED`，绝不静默用规则轨迹冒充模型思考。

评审方想在现场直接核验模型自主决策（不必改动服务进程），运行随包的一键脚本，端点由评审方自备、运行时临时传入：

```bash
python verify_model_mode.py --base-url http://<你的端点>/v1 --model <模型名>
```

脚本只输出本次真实运行结果：runtime、是否 agentic、判定条数、执行轨迹步数、工具调用次数；真跑通打印 `MODEL_MODE_OK`（退出码 0），没给端点则明确 `SKIP`（退出码 2）。包内不内置任何端点或凭证，地址不落盘、不写死。

页面首屏入口「查看模型协作实录」（展开折叠区「核对过程与模型协作实录」后，轨迹区顶部也有同名按钮），展示的是一次**过往真实运行**的完整
逐字记录（`web/agentic_proof.json`，含调度思考、模型选的工具、工具返回的真实原文锚点、交叉复核、
企业建议）。点击后页面明确标注「历史真实运行 · 非本次现场实时模型调用」，不冒充现场实时推理。它是历史实跑留下的证据、不是预置动画，但**现场默认不重跑**：评委开箱的默认路径不依赖
任何外部模型，点「开始核对」走的是秒开的确定性内核 + 官方引擎编排。若评委要求现场重演模型驱动
路径，需要现场配置 `HUICE_LLM_BASE_URL` 指向一个可用模型端点，否则该路径不可用——不把这段
实录冒充成"现场随时能演示"的能力，主匹配流程也不把几十秒的模型往返压到用户每次点击上。

---

## 它到底做了什么

```
企业画像 ──▶ 官方 Workflow / 本地 Orchestrator
                            ┬──▶ PolicyWatcher   巡库：9 份政府文件 / 153 条原文
                            ├──▶ PolicyParser    解析：从原文正则抽出 12 个数值门槛
                            ├──▶ PolicyMatcher   判定：强匹配 / 需确认 / 不适用
                            └──▶ MaterialComposer 备料：只把强匹配项写成申报依据
```

官方编排的证据与复现见 `OFFICIAL_RUNTIME_EVIDENCE.md`。

生态边界：这里的四个业务智能体由一个 Orchestrator 调度；Skill 已按 JiuwenSwarm 标准接入并可被平台自主调用，`WorkSwarm` 群体调度尚未启用，不把它写成已经生效。

### 关键设计：数字不许写死

`core.py` 里没有任何一个「300 万」「10 万元」「25%」这样的常量。
所有门槛都是运行时从 `corpus.json` 的原文里正则抽出来的：

```python
RE_AMOUNT_WAN = re.compile(r"不超过(\d+(?:\.\d+)?)万元")
...
cap_income = grab(RE_AMOUNT_WAN, definition.text, "年应纳税所得额上限")
```

抽不到就 `raise LookupError`，程序直接崩，不会用默认值兜底。
这样做的好处：政府改了文件、把 300 万调成 500 万，重新下载语料就行，代码一行不用动。

### 关键设计：三值而不是布尔

| 取值 | 含义 | 触发条件 |
|---|---|---|
| 强匹配 | 全部硬条件命中 | 所有门槛字段都有值且全部满足 |
| 需确认 | 有字段缺失或口径歧义 | 缺数据，明确列出缺哪些字段 |
| 不适用 | 有硬条件不满足 | 例如所得 680 万 > 300 万门槛 |

四种典型企业形态的实测分布（`selftest.py` 会跑一遍并断言三值都出现过）：

```
A 小规模·小微·有研发     ✓小微所得税 ✓增值税减免 ✓研发加计 ✓六税两费 ?专精特新
B 一般纳税人但属小微      ✓小微所得税 ×增值税减免 ✓研发加计 ✓六税两费 ?专精特新
C 餐饮业·大额所得        ×小微所得税 ×增值税减免 ×研发加计 ×六税两费 ×专精特新
D 信息大面积缺失          ?小微所得税 ?增值税减免 ?研发加计 ✓六税两费 ?专精特新
                                      四次合计：强匹配 7 / 需确认 7 / 不适用 6
```

---

## 语料来源（全部 gov.cn 原页，逐字未改）

| 编号 | 文件 | 链接 |
|---|---|---|
| F2023-06 | 财政部 税务总局公告2023年第6号（执行期至 2024-12-31，企业所得税部分由 F2023-12 延续至 2027 年底；历史语料，不单独作为现行判定依据） | https://www.gov.cn/zhengce/zhengceku/2023-03/27/content_5748507.htm |
| F2023-12 | 财政部 税务总局公告2023年第12号（延续至 2027） | https://www.gov.cn/zhengce/zhengceku/202308/content_6896379.htm |
| F2023-06-ZG | 国家税务总局公告2023年第6号（征管） | https://www.gov.cn/zhengce/zhengceku/2023-03/28/content_5748737.htm |
| F2023-07 | 财政部 税务总局公告2023年第7号（现行研发加计依据，替代已废止的 2022 年第 16 号） | https://www.gov.cn/zhengce/zhengceku/2023-03/28/content_5748747.htm |
| F2022-16 | 财政部 税务总局 科技部公告2022年第16号（历史背景，已被 F2023-07 明文废止，不用于判定） | https://www.gov.cn/zhengce/zhengceku/2022-04/03/content_5683341.htm |
| F2023-44 | 财政部等四部门公告2023年第44号 | https://www.gov.cn/zhengce/zhengceku/202309/content_6905802.htm |
| F2023-19 | 财政部 税务总局公告2023年第19号（增值税） | https://www.gov.cn/zhengce/zhengceku/202308/content_6896287.htm |
| F2023-01-ZG | 国家税务总局公告2023年第1号（征管） | https://www.gov.cn/zhengce/zhengceku/2023-01/10/content_5736056.htm |
| F2022-63-JD | 《优质中小企业梯度培育管理暂行办法》解读 | http://www.gov.cn/zhengce/2022-06/03/content_5693839.htm |

每份政策都保留 gov.cn 原始 URL、抓取文号与正文行；获取方式、授权边界、清洗规则和使用范围见包内 `补充材料/06_数据来源与合规说明.md`：语料共 9 份 gov.cn 政策原文（33 KB 级），逐字保留、不改写，只用于本地判断与引用，不含个人信息或付费数据。

每条原文在 `corpus.json` 里保留原始行号。判定结果里的 `F2023-12#L7` 是语料内部的 0 基行号锚点，判定卡展开后原样显示（如「打开 gov.cn 原文 · F2023-12#L7」）；
`/api/corpus/line` 的 `line` 入参按 1 基计，查同一行传 8（= 锚点行号 + 1）。
界面上展开判定卡的「看政策原文与锚点」，显示的就是这次判定命中的**原文逐字行**（直接来自判定结果里的证据，不是预先拼好的展示文案），旁边是 gov.cn 原页链接。

服务提供 11 个 API 端点，另有首页：

| 端点 | 作用 |
|---|---|
| `GET /` | 前端页面（单文件，无构建步骤） |
| `GET /api/corpus` | 原文库清单与总行数 |
| `GET /api/corpus/line` | 按 `doc_id` + 行号取原文逐字行（`line` 为 1 基） |
| `POST /api/match` | 企业画像 → 三值判定 + 证据链 + 材料草稿 + 轨迹（页面「开始核对」走的就是它） |
| `POST /api/agentic/run` | 现场重跑规则规划轨迹（页面「重新跑一次核对过程」；`mode=model` 需模型端点） |
| `GET /api/agentic/capability` | 模型路径是否可用（页面据此点亮或禁用「用模型自主决策重跑」） |
| `POST /api/analyze` | 深度分析：对一组判定做交叉复核，无模型端点也能跑 |
| `POST /api/chat` | 对话式追问：把一句提问翻译成对确定性内核的调用，只说原文里查得到的内容 |
| `GET /api/runtime` | 运行时核验，判断走官方 Workflow 还是本地兜底 |
| `GET /api/watchlist` | 盯窗：在跟政策的截止日与 7/3/1 天提醒 |
| `POST /api/batch` | 园区批量：一次给多家企业跑同一套判定 |
| `GET /api/channels` | 通知渠道模板与本地记忆 |

---

## 自检与验收

```bash
# 人看的：完整跑一遍，打印每一步
python selftest.py

# 机器验的：229 条断言，任何一条红即退出码非 0
python accept.py

# 界面细节回归（字体子集/页脚层级/单位/文案/解析/材料草稿/内联补字段/首屏视觉/判定卡着色/折叠锚点）16 项断言
python selftest_ui.py

# 产品化链路（巡检/去重/批量/IM 模板/向量记忆）25 项断言
python selftest_watchlist.py

# 生态贡献外部证据（只读复核 GitCode/GitHub/HUB）
python verify_ecosystem_evidence.py
```

`accept.py` 覆盖的内容：

1. 语料必须带 gov.cn 原始 URL、正文非空、没有软 404 通用首页
2. 10 条关键条款必须能在原文里**逐字找到**（不是改写、不是润色）
3. 11 个数值门槛逐个核对取值，12 个门槛的命中串必须真的出现在它锚定的那一行里
4. 四种企业形态的判定结果必须不同（证明不是写死）
5. 金额算式核对（268×25%×20% = 13.40 万）
6. 每条证据的锚点必须与语料逐字一致
7. 四个智能体 + 调度共五个节点都在 trace 里出现、端到端 < 3 秒
8. HTTP 接口：`/api/corpus`、`/api/match`、`/api/agentic/run`、`/api/agentic/capability`、`/api/analyze`、`/api/runtime` 六个端点实测 200；园区批量 `/api/batch` 与通道模板 `/api/channels` 的端到端检查在 `healthcheck_zero.py`

当前结果：**229 项全过**。

---

## 接入 JiuwenSwarm

本目录已打成标准 Skill 包：`jiuwenswarm_skill/huicetong-policy-matcher/`

```bash
# 1) 拷进平台技能目录（Windows）
xcopy /E /I jiuwenswarm_skill\huicetong-policy-matcher "%USERPROFILE%\.jiuwenswarm\agent\workspace\skills\huicetong-policy-matcher"

# 2) 单独跑这个 Skill（不依赖平台）
python jiuwenswarm_skill\huicetong-policy-matcher\run.py --profile jiuwenswarm_skill\huicetong-policy-matcher\examples\profile_a.json

# 3) 在真实 JiuwenSwarm 里验证平台能扫到并跑通
python verify_skill.py
```

`verify_skill.py` 会建一个临时 workspace，用平台自己的 `SkillManager` 扫一遍，
断言 `source == "local"`、description 解析正确、入口脚本能跑出 5 条判定。
当前结果：**10 项全过**（用装有 `jiuwenswarm` 的 Python 环境跑，`python verify_skill.py` 返回 10/10；
若该环境没装 `jiuwenswarm`，脚本会打印"跳过框架验证"并返回退出码 2，这是环境缺失，不是 Skill 有问题）。

但这只证明「平台扫得到」。真正要看的是「平台会不会自己去调它」，所以还有一步：

```bash
python live_run.py ^
    --api-base http://<你的模型端点>/v1 --model <模型名>
```

`live_run.py` 会起平台自己的 agentserver + gateway（临时 workspace、独占端口、不碰
`~/.jiuwenswarm`），提一句**不点名 Skill** 的自然语言问题，然后从平台自己写的
`history.jsonl` 里把工具调用序列抽出来。

当前结果：**`skill_invoked: true`** —— 平台第一个工具调用就是
`skill_tool({"skill_name": "huicetong-policy-matcher"})`，随后自己读源码、自己跑
`python run.py`、自己给出带 `#L行号` 锚点的结论。完整证据在 `live_proof/`。

---

## WorkSwarm 是什么、跟我们的关系、专家怎么审

这一节是对官方规则与官网原文逐条核对后的落地口径；**不是把 WorkSwarm 当成"一句华为 API"来调用**。

### 一、先把最容易误解的三件事说清楚

1. **官方没有要求接 openJiuwen 的官方 API。**
   官方赛事介绍原文：`作品须围绕Agent（智能体）展开，应具有明确的场景定位、目标用户与需求痛点，具备一定的创新性与实用性；`
   `推荐使用openJiuwen社区的AgentOS平台：WorkSwarm。`
   "推荐"不是"必须"，更不是"必须调用某个官方接口"。官方 FAQ 里跟 API 密钥有关的表述是**合规红线**：
   不得泄露密钥、令牌、API 密钥、数据库连接信息、私钥证书、内部接口地址、内部系统架构信息及真实用户数据。

2. **WorkSwarm 不是作品里要调的一个 API，而是一套 Agent 工作台 / 生态平台。**
   官网首页原文：`基于 JiuwenSwarm 通用元智能体构建的办公、编码统一工作台`；
   `办公（Work）、编码（Code）、集群（Swarm）、单 Agent 模式，覆盖日常事务到复杂多智能体协同场景。`
   官网 WorkSwarm 页原文：`为每个用户提供智能世界的入口`；
   `通过你日常使用的通讯应用，把大语言模型的能力直接延伸至指尖`；并写明 `自动识别智能体轨迹中的异常错误，实现 Skills 自主演进`。
   所以它的正确用法是：**把作品做成它生态里能识别、能加载、能运行的 Agent / Skill，并留下真实运行证据**，而不是在网页里配置一个 API 地址。

3. **我们没有把内部模型接口写进交付物。**
   网页默认路径不依赖任何外部大模型；模型驱动实录的路径只从环境变量 `HUICE_LLM_BASE_URL` 读取，
   地址不在源码、文档、视频、截图里。这样既满足"能跑"，也不碰 Q41 的泄密红线。

### 二、用官方生态在评审里占多少分

官方《DEMO 开发说明》第五章给出了公开的量化评分表：总分 100 分 = Agent 创新与应用价值 30 +
Agent 技术与系统设计 30 + openJiuwen 生态使用 20 + openJiuwen 生态贡献 20。生态使用与生态贡献
各占 20 分，分别评价，不以使用数量或贡献数量简单决定得分（评审说明第 1 条）。
本作品的做法是把"用了什么、怎么跑的、证据在哪"全部写清楚，让评委**可复现、可核验**；
逐条对照见 `补充材料/08_官方评分口径证据对照.md`，而不是在文档里自己给每一项打分。

### 三、WorkSwarm 本身怎么装、怎么用（官网原文）

它不是一个要填地址的 API，而是本地装的工作台。官网 WorkSwarm 页给出的完整步骤：

```bash
pip install workswarm       # 普通用户一条命令就能装，不需要华为账号或专线
workswarm-init              # 初始化
workswarm-start             # 启动
```

然后浏览器打开 `http://localhost:5173`。还有终端版：`pip install workswarm-tui` → `workswarm-tui`。
它支持 OpenAI 兼容 / 华为云 MaaS 等多种模型，用自带的 API Key 配置即可，
**不绑定某一家华为模型**。它基于 JiuwenSwarm 构建，所以底下认的标准 Skill 包跟我们做的
`SKILL.md` 目录是同一套格式；官方的 Swarm Skills Hub 是用来"浏览、发布、复用 JiuwenSwarm Skills"的。

> 华为实名认证只在**报名提交阶段**由赛事平台要求，跟 WorkSwarm 运行本身无关。
> 不要把"报名要实名"误认为"作品必须调用华为的某个 API"。

### 四、我们实际怎么用 WorkSwarm 生态（已做成、已验证）

| 层级 | 做法 | 证据 |
|---|---|---|
| Agent 形态 | 五个角色按"自主感知—规划—调用工具—产出"展开，不是五段固定文案 | `core.py` / `agentic.py` / `web/agentic_proof.json`（16 步真实模型协作，含自主选工具与交叉复核） |
| Skill 标准包 | 按 JiuwenSwarm Skill 规范打成 `huicetong-policy-matcher`，含 `SKILL.md` / `run.py` / 示例画像 | `jiuwenswarm_skill/huicetong-policy-matcher/` |
| 平台能扫到 | 用平台自己的 `SkillManager` 加载 Skill，断言 `source=local`、描述可解析、入口能跑出 5 条判定 | `verify_skill.py`（10 项全过） |
| 平台自己会调 | 真实起平台 agentserver + gateway，提一句**不点名 Skill** 的业务问题，看平台是否自主选中 | `live_proof/live_run_result.json`：`skill_invoked: true`；首个工具即 `skill_tool({"skill_name":"huicetong-policy-matcher"})`；原始会话 `live_proof/session_history.jsonl`（8 次工具调用）可逐条核对 |
| 官方上架路径 | 官方文档《资产广场预置指导 → 六、Skill》原文：Skill 制品包 ZIP 上传到 OBS `skill/{skill_id}/{version_id}/package.zip`，再写 `t_skill` / `t_skill_version`，`published_asset=1` 上架资产广场 | <https://www.openjiuwen.com/docs-page?path=%E8%B5%84%E4%BA%A7%E5%B9%BF%E5%9C%BA%E9%A2%84%E7%BD%AE%E6%8C%87%E5%AF%BC.md&version=studio-v0.2.1-zh-dunZMCIJ>；该路径是平台运营方预置上架流程，参赛作品无需操作，这里列出是为了说明生态边界 |

### 五、专家拿到 Demo 后怎么审（不需要输入任何 API）

1. 解压 zip → `cd demo` → `python -m pip install -r requirements.txt` → `python setup_official_runtime.py` → `python server.py` → 浏览器打开 `http://127.0.0.1:8848/`。
   官方 `openjiuwen.Workflow` 是默认路径，断网也能跑，不需要外部模型、不需要 API Key；SDK 装不上时自动回退 `offline.Orchestrator`，判定逐项一致。
2. 看首屏（深墨绿液态水波 + 玻璃顶栏/输入台，顶部有滚动进度条）预填的一句话企业情况 → 页面已自动跑一次核对；改一句话或不改都行，点「开始核对」可现场重跑 → 看「核对结果」的三值判定、原文锚点与待补字段（可点「现在补上」在卡片内直接补字段重算）；判定卡下方是「申报材料草稿」，只汇总强匹配项的申报依据与原文锚点，需确认项另列「还需补齐」；点「重新跑一次核对过程」看执行轨迹（折叠区自动展开）。
3. 想核验"真智能体"那一层：点首屏「查看模型协作实录」，看 `web/agentic_proof.json` 里 16 步
   真实模型协作记录（含规划、工具选择、交叉复核）。这是一次预先跑好的**静态实录**，
   展示不需要模型地址；若要现场重跑，运行 `agentic.py` 时通过环境变量 `HUICE_LLM_BASE_URL`
   提供模型端点即可，端点由评审方自备。
4. 平台生态核验：跑 `python verify_skill.py`（10 项）与 `python live_run.py`；
   或直接看 `live_proof/live_run_result.json` 与 `live_proof/` 原始会话记录。

> 一句话：评委审的是"这个 Agent 是不是自主规划、调用工具、有真实证据链"，
> 不是"你接没接我们某个 API"。默认路径用官方 Workflow 编排四个业务智能体，
> 保证断网一定能跑；模型驱动的规划—选工具—交叉复核由 `agentic.py` 提供，
> 配合静态实录和 JiuwenSwarm 平台的自主调用记录，完整展示智能体能力。

---

## 录屏

### 一、平台侧：自主调用实证

> 说明：这一节对应的成片是 `video/惠策通_JiuwenSwarm平台运行_1080p字幕版.mp4`（147 秒，1920×1080，
> 内嵌中文字幕），随包提供，硬字幕版为同目录的 `…_硬字幕.mp4`。原始会话记录见随包的
> `live_run_result.json` 和 `live_proof/session_history.jsonl`——这两份文件逐字记录、可复核。
> 下面是那次运行的完整过程描述，与录像逐段对应。

那次实录录的是**平台自己的终端窗口**（不是网页，也不是我们自己写的脚本输出）。
单次连续、未加速，从头到尾 6 步（尾部 2 秒静态结论页），成片 2 分 27 秒，按真实速度、无任何倍速或剪辑。

| 步 | 画面里发生的事 |
|---|---|
| 1 | 把 `huicetong-policy-matcher` 拷进平台的 `skills/` 目录，逐文件列字节数 |
| 2 | 打印平台会读到的那段 `description`（模型据此决定调不调） |
| 3 | 起平台自己的服务，画面滚动它自己的启动日志，直到打出网关地址 |
| 4 | 提一句**不含 Skill 名称、不含 `run.py`** 的业务问题 |
| 5 | 平台自己决定怎么做并自己跑起来（走哪条路由模型自己定，见下方 A/B 表），最后自己按原文锚点给结论 |
| 6 | 从平台自己写的 `agent/sessions/*/history.jsonl` 里把工具调用序列读出来核验 |

**判据**：只要平台在没人点名 Skill、没人告诉它 `run.py` 在哪的前提下，
自己找上这个 Skill 并把它跑起来，就说明**是平台自己选的**。平台走哪条路是模型自己决定的，
两条我们都在真实会话记录里见过，判定脚本都认：

| 路径 | 平台的动作 | 在哪见过 |
|---|---|---|
| A | 直接调 `skill_tool({"skill_name": "huicetong-policy-matcher"})`，随后自己跑 `run.py` | 两段真实会话都走了这条：最终版 `session_history.jsonl` 记 **8 次**（55.0 秒，见 `live_run_result.json`），更早的 `session_history_18calls.jsonl` 记 **18 次**；两者第一个工具调用都是 `skill_tool` |
| B | 不进 `skill_tool`，自己进 `skills/` 目录 → 读 `SKILL.md` 和源码 → 自己执行 `run.py` | 这条路径在本次交付的实录里**没有出现**，只有路径 A 有真实会话佐证（`live_proof/session_history.jsonl`）；此处仅说明平台可能自行选路，不作为已发生的证据 |

两段记录里平台走的是**路径 A**，画面上能看到它自己发出
`skill_tool({"skill_name": "huicetong-policy-matcher"})`。两段都不是我们写死命令去调 `run.py` ——
提示词里既没有 Skill 名，也没有 `run.py`。注意区分：**最终版是 8 次（55.0 秒），18 次是更早那次跑得更长的会话**，
不要混为一谈。

### 二、原型侧：`video/惠策通_DEMO_运行录像_1080p字幕版.mp4`

网页折叠区「核对过程一步步在做什么」底部会写明本次运行方式：装了官方 SDK 时由 openJiuwen `Workflow + Runner`
编排五个智能体（一个调度加四个业务智能体），未装时自动退回同一套本地规则引擎，判定结果一致。
Skill 自主调用的两份原始会话记录分别在 `live_proof/session_history.jsonl`（8 次工具调用）
和 `live_proof/session_history_18calls.jsonl`（18 次工具调用），两次都是平台第一个工具就选中本 Skill。

1 分 02 秒，1920×1080（1080P），30 fps 共 1860 帧，内嵌中文解说字幕并附 mov_text 字幕流，单次连续录制、未加速（每一帧都是真实浏览器画面，没有摆拍）。
录的是把 `server.py` 真跑起来、在真浏览器里真点、真改字段。

画面里能看到：
- 开场：首屏已预填样例企业并自动跑完一次核对（4 强匹配 / 1 需确认 / 0 不适用），四张智能体卡片各带「已完成」状态
- 点「填入示例企业」：提示条变成「已填入样例企业，点“开始核对”。」；鼠标沿输入框下方 9 项画像字段逐个划过——都是从一句话里抽出来的
- 点「开始核对」：「核对结果」先给三个计数，再逐条给判定卡；「需确认」那张直说「还需确认：创新型中小企业认定」，旁边是「现在补上」（点击在卡片内出现输入框，回车或点确定即重算）
- 判定卡下方是「申报材料草稿」：只列出强匹配项的申报依据与原文锚点，需确认项另列「还需补齐（补齐通过核对后才写进草稿）」
- 展开第一张判定卡的「看政策原文与锚点」：逐字原文、`F2023-12#L5` 这样的锚点和 gov.cn 链接
- 点「重新跑一次核对过程」：折叠的技术细节区自动展开并滚到轨迹，31 行真实记录逐行出现（巡检读入 5 条政策 → 解析 12 个门槛 → 匹配逐条判定 → 备料 4 段申报依据 → 交叉复核 → 经验层读回写）
- 点「一次核对多家企业」「通知与记忆」：园区批量核对一次给出两家企业的对照，通知渠道给出企业微信、钉钉、飞书三种结论模板（显示中文渠道名与模板正文）
- 换一家 420 人、一般纳税人的餐饮企业再点「开始核对」：5 条全部不适用——企业换了，结论跟着变，证明判定是真的在算

> 录制方式：真浏览器画面逐帧抓取后按 30 fps 合成，单次连续、未加速；录制脚本不随作品提交。

---

## 文件清单

| 文件 | 作用 |
|---|---|
| `core.py` | 政策匹配内核：语料读取、正则抽取、三值判定 |
| `agents.py` | 四个智能体 + 调度器，全程记录 trace |
| `server.py` | FastAPI 服务，11 个 API 端点（判定、现场轨迹、运行时核验、按锚点读取原文行、盯窗、批量、通道模板等） |
| `jiuwen_runtime.py` | 官方 `WorkflowComponent + Workflow + Runner` 接入层 |
| `OFFICIAL_RUNTIME_EVIDENCE.md` | 官方运行时接入的可复现证据 |
| `web/index.html` | 前端页面（单文件，无构建步骤） |
| `corpus.json` | 政策原文库（9 份文件、153 条条款，现行研发依据 2023 年第 7 号） |
| `selftest.py` | 命令行演示 |
| `accept.py` | 229 条验收断言 |
| `selftest_ui.py` | 界面细节回归（16 项断言，离线只读 index.html） |
| `jiuwenswarm_skill/huicetong-policy-matcher/` | 标准 JiuwenSwarm Skill 包 |
| `verify_skill.py` | 平台 `SkillManager` 加载验证（10 条断言） |
| `live_run.py` | 平台自主调用验证（端到端起真服务） |
| `live_proof/` | 上面那次的原始会话记录 + 人可读报告 |
| `live_proof/live_run_result.json` + `live_proof/session_history.jsonl` | 平台侧自主调用的结构化证据 + 原始会话记录：`skill_invoked: true`、首个工具即 `skill_tool`、8 次调用逐条可核（平台侧录像随包：`video/惠策通_JiuwenSwarm平台运行_1080p字幕版.mp4`，147 秒） |
| `video/惠策通_DEMO_运行录像_1080p字幕版.mp4` | 原型侧 1 分 02 秒：真浏览器里一句话输入 → 开始核对 → 原文锚点 → 现场重跑轨迹 → 批量与通知 → 换企业对比，1920×1080 / 30 fps，内嵌中文字幕 + mov_text 字幕流 |
| `../补充材料/界面截图/图1~图5.png` | 新界面关键截图：输入与判定 / 解析出的门槛 / 申报材料草稿 / 执行轨迹 / 不适用 |

---

## 边界

- 只做「有没有资格、能不能申报」的判断与原文引用，**不代为提交、不接触企业资金账户**。
- 「需确认」类结果明确提示用户向主管部门核实，不做猜测式匹配。
- 企业信息只在本地内存处理，不落盘、不上传。
- 本 DEMO 覆盖 5 条高频税收政策；完整方案里还有材料生成、窗口提醒、经验回写三层，见 ../作品简介与创意说明.md
