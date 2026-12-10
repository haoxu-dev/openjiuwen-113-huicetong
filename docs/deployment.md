# 部署说明（deployment）

## 一句话

装少量 Python 依赖 → 跑一条命令初始化官方引擎（必做）→ 启动服务 → 浏览器打开，全程不联网。

## 环境与依赖

- Python 3.11 ~ 3.13（随包官方 SDK 的 `Requires-Python: >=3.11,<3.14`）
- `requirements.txt`：fastapi / uvicorn / pydantic
- 官方引擎：`vendor/` 内随包 wheel，直接解包到项目内 `.sdk/`，不需要外网，也不依赖 pip 的临时目录权限
- 可选：`pypdf` 只用于本地 PDF 政策源正文抽取；TXT 巡检不需要

## 启动步骤（评委开箱）

```bash
# 一键启动（推荐）：装官方 SDK + 起服务，全程不联网
python -m pip install -r requirements.txt
python start.py

# 或者分步执行（等价）：
# python setup_official_runtime.py
# python server.py
```

浏览器打开 `http://127.0.0.1:8848/`。额外接口：`POST /api/batch`（园区批量画像）与 `GET /api/channels`（IM 模板与本地向量记忆），由 `healthcheck_zero.py` 一并自检。

若 8848 被占用，启动时设环境变量 `HUICE_PORT`（例如 PowerShell 里 `$env:HUICE_PORT=8859`）即可换端口，无需改代码。

## 验证装没装成功

```bash
curl http://127.0.0.1:8848/api/runtime
```

返回 `"active":"openjiuwen.Workflow"` 表示官方引擎已启用。正常情况下 `setup_official_runtime.py` 用 zipfile 直接把随包 wheel 解到 `.sdk/`，不会调用 pip、不会写系统临时目录；若随包 wheel 缺失或损坏才回退离线内核，此时 `/api/runtime` 显示 `offline.Orchestrator`，判定结果仍逐项一致。

## 自测

```bash
python accept.py          # 229 项验收断言
python selftest.py        # 基础自测
python selftest_memory_layers.py
python selftest_watchlist.py
python verify_ecosystem_evidence.py  # 只读复核生态贡献外部证据
```

## 目录结构

```
demo/
├── README.md             总说明
├── server.py             FastAPI 入口
├── core.py / agents.py   判定内核与四个智能体
├── jiuwen_runtime.py     openJiuwen 官方编排
├── verify_model_mode.py  模型自主决策现场验证（端点由评审方自备）
├── corpus.json           9 份政策原文
├── web/index.html        单页前端
├── docs/                 本套技术文档
├── ecosystem/            生态使用与贡献说明
├── live_proof/           平台自主调用实录
├── jiuwenswarm_skill/    可上架 Skill 源码包
├── vendor/               官方 SDK wheel（本地安装用）
└── video/                演示视频
```

## 隐私与合规

- 不含任何作者本机路径、内部端口、私有模型通道；模型端点一律环境变量读取，文件内只有占位符。
- 评审方要现场核验模型自主决策，可运行 `python verify_model_mode.py --base-url http://<你的端点>/v1 --model <模型名>`：端点由评审方自备、运行时临时传入，不落盘、不写死；真跑通打印 `MODEL_MODE_OK`。不给端点则 `SKIP`，属安全默认，不是能力缺失。
- 政策原文为 gov.cn 公开文件，企业画像为虚构示例。
