# 惠策通 · openJiuwen 智能体创新大赛复赛 DEMO

## 源代码个人仓地址

https://gitcode.com/TurboBrz/openjiuwen-113-huicetong

## 一分钟跑起来

```bash
cd demo
python -m pip install -r requirements.txt
python setup_official_runtime.py   # 必做：从随包 wheel 离线安装官方 openJiuwen 运行时
python server.py
```

> 评测时请先执行 `python setup_official_runtime.py`（从随包 wheel 安装官方 SDK）。若未先执行，`/api/runtime` 会显示 `sdk_version: unknown` 或回退到离线编排；这是安装步骤未完成，不是代码缺陷。脚本一本机离线、幂等可重跑。

浏览器打开 <http://127.0.0.1:8848/>，填企业信息后点「核对原文」。
评测页：<http://127.0.0.1:8848/static/zero.html>

自检：

```bash
python accept.py            # 168 条验收断言
python selftest.py          # 四企业形态判定分布
python healthcheck_zero.py  # 评测页端到端自检（需 server.py 已启动）
```

## 包内目录

| 目录 | 内容 |
|---|---|
| `demo/` | 可运行原型：服务端、四 Agent 编排、确定性内核、政策语料、评测页、自检脚本、JiuwenSwarm Skill、官方运行时 wheel、两段演示视频 |
| `docs/` | 技术方案、系统架构、部署说明 |
| `presentation/` | 13 页答辩 PPTX |
| `补充材料/` | 7 类补充说明：架构图、创意亮点、需求场景、技术可行性、原型示意、数据合规、参考文档 |

## 演示视频

- `demo/video/惠策通_DEMO_运行录像_1080p字幕版.mp4`：1920×1080，62 秒，内嵌中文解说字幕 + mov_text 字幕流。
- `demo/video/惠策通_JiuwenSwarm平台运行_1080p字幕版.mp4`：1920×1080，147 秒，平台自主调用 Skill 实录，内嵌中文解说字幕 + mov_text 字幕流。

两段均为 MP4、1080P、时长小于 5 分钟、大小小于 500 MB、含解说字幕。

## 页面与判定口径

判定分三值：相符（强匹配）、待补（需确认）、不适用。所有数值门槛从政策原文运行时抽取，
金额口径单独标注（应缴税额 / 加计扣除基数 / 无形资产摊销额），每条判定附政策原文出处链接。

自检实测分布：强匹配 7 / 需确认 7 / 不适用 6。

## 结论与边界

本项目不调用模型 API、不联网、不需要 GPU；政策文本来自 gov.cn 公开文件，逐字引用并标注出处。
企业画像均为虚构测试数据。详细边界见 `docs/technical_solution.md` 与 `补充材料/06_数据来源与合规说明.md`。
