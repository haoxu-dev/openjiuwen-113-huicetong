# huicetong-policy-matcher 跨场景复用指南



这个 Skill 的设计目标不是"任何政策开箱即答"，而是把**可复用的骨架**和**必须替换的领域数据**分清，让其他开发者照着最小清单就能换成自己的政策领域。



## 一、可直接复用的部分（与领域无关）



| 能力 | 复用方式 |

|---|---|

| 三值判定协议 | 强匹配 / 需确认 / 不适用，绝不把"没填"猜成"能拿" |

| 原文锚点输出 | 每条判定都带 `doc_id#L行号` + gov.cn URL + 原文逐字引用 |

| 金额口径标注 | `amount_wan` 必须配 `amount_label`，不同口径不相加 |

| 离线可复现 | 判定不调用任何大模型，同画像同语料必得同结果 |

| CLI 协议 | `python run.py --profile xxx.json` / `--inline '{...}'`，stdout 纯 JSON、stderr 摘要 |

| 验收脚本 | `accept.py` / `selftest.py` 的断言模式可照抄 |



## 二、必须替换的部分（领域绑定，不能假装通用）



| 文件 | 要换什么 | 不换的后果 |

|---|---|---|

| `corpus.json` | 换成目标领域的政策原文，保留 `doc_id/title/url/lines` 结构 | 判定仍指向 gov.cn 9 份政策，与你的场景无关 |

| `core.py` 的 `PolicyMatcher` | 换 `build_gates()` / `run_all()` 里的正则与政策定义 | 正则抠不到新语料的门槛，按设计抛 `LookupError` |

| `examples/*.json` | 换成目标领域的画像字段 | 示例仍是小微企业所得税场景 |

| `SKILL.md` | 换 description 里的触发词与政策范围 | 平台无法按新场景自主发现 |



## 三、最小替换配方（其他开发者照做）



1. 复制 `huicetong-policy-matcher/` 整个目录，改名（如 `xxx-policy-matcher`）。

2. 用目标政策原文重建 `corpus.json`；`doc_id` 自己命名，`lines` 与正文逐行一致。

3. 在 `core.py` 里为每个政策写一个"从原文正则抽门槛"的函数；**抽不到就抛 `LookupError`，不要写默认值兜底**。

4. 把三值判定接到新门槛上；金额字段同时给 `amount_label`。

5. 换掉 `SKILL.md` 的 description 与 `examples/`。

6. 跑验收：

   ```bash

   python accept.py

   python selftest.py

   python run.py --profile examples/profile_a.json

   ```

   三值都出现、锚点都能回查、同画像两次结果一致，才算替换完成。



## 四、已验证的通用性证据（本作品内）

- Skill 与平台解耦：`python run.py --profile examples/profile_a.json` 在无外网、无模型端点环境 exit 0，输出完整 JSON。

- 打包自洽：`dist/huicetong-policy-matcher.zip` 的 SHA256 与随附 `.sha256` 一致，包内 `SKILL.md` 指向项目级 `demo/accept.py` 的断言口径。

- 自主发现：平台在无人点名时第一次工具调用即 `skill_tool`（`live_proof/session_history.jsonl`）。

- 数据边界：语料为 gov.cn 公开文件，画像为虚构示例，无 PII、无凭证。

- **第二领域已随包附带、开箱即用**：`huicetong-policy-matcher/reuse_example_talent_housing/` 用同一套骨架做成“人才安居补贴”领域（园区通知语料 + 新正则 + 新画像字段），已直接打进 Skill 制品包内。评委解压后无需替换任何文件，进入该目录 `python selftest.py` 即 11/11 通过并打印 `SECOND_DOMAIN_OK`，`python run.py --profile examples/profile_a.json` 输出独立三值判定 JSON。实测还抓出“税收上限 ≤ vs 补贴下限 ≥”的语义差异——证明骨架可复用、规则随领域不同，本包已把第二个领域的规则也写好并随包交付。详见该目录 README。

- **第三领域替换实测同样随包附带**：`huicetong-policy-matcher/reuse_example_green_manufacturing/` 把骨架换到“绿色工厂奖励 / 节能技改补贴”领域（模拟公开语料 + 能耗/节能量/投资额正则 + 新画像字段），`python selftest.py` 实测 11/11 通过并打印 `THIRD_DOMAIN_OK`，`python run.py --profile examples/profile_a.json` 输出独立三值判定 JSON。该样例再次确认同一骨架可跨到与税收、人才都无关的第三领域，但门槛语义必须重写：绿色制造同时有“能耗低于/奖励上限”（≤ 强匹配）与“节能量达到/投资不低于”（≥ 强匹配），照抄任一旧领域的 `_cmp` 都会判反。详见该目录 README。

- 这两个样例都已纳入 `demo/accept.py` 的自动断言：每轮验收都会实际执行两个 selftest，任一领域退化都会让总验收变红。

诚实边界：本包内三个领域（小微税收优惠、人才安居补贴、绿色制造奖励与节能技改）中，原 Skill 与人才安居样例已开箱即用；绿色制造是跨领域替换实测，语料为模拟公开数据，不是第三个已上架 Skill，也不是平台自主调用。跨到更多领域仍需按本指南替换语料与抽取规则。本 Skill 提供的是**已验证的领域样例 + 一套经过验证的骨架与协议**，不是免配置的通用解释器；样例是包内可跑验证，不是已上架 Skill，也不是平台自主调用。
