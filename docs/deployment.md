# 部署说明（deployment）

## 一句话

装三个 Python 依赖 → 跑一条命令初始化官方引擎（必做）→ 启动服务 → 浏览器打开，全程不联网。

## 环境与依赖

- Python 3.10+（本机实测 3.13）
- `requirements.txt`：fastapi / uvicorn / pydantic
- 官方引擎：`vendor/` 内随包 wheel，本地安装，不需要外网

## 启动步骤（评委开箱）

```bash
# 1. 安装 Web 依赖
pip install -r requirements.txt

# 2. 一键装官方 openJiuwen 引擎（从随包 vendor/ 本地 wheel，不联网）
python setup_official_runtime.py

# 3. 启动服务
python server.py
```

浏览器打开 `http://127.0.0.1:8848/`。

若 8848 被占用，改 `server.py` 末尾的 `port` 即可。

## 验证装没装成功

```bash
curl http://127.0.0.1:8848/api/runtime
```

返回 `"active":"openjiuwen.Workflow"` 表示官方引擎已启用；若返回 `"offline.Orchestrator"`，是随包 wheel 与本机 Python 版本不兼容，系统自动回退离线内核——**判定结果完全一样**，只是少了官方编排轨迹。

## 自测

```bash
python accept.py          # 168 项验收断言
python selftest.py        # 基础自测
python selftest_memory_layers.py
python selftest_watchlist.py
```

## 目录结构

```
demo/
├── README.md             总说明
├── server.py             FastAPI 入口
├── core.py / agents.py   判定内核与四个智能体
├── jiuwen_runtime.py     openJiuwen 官方编排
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
- 政策原文为 gov.cn 公开文件，企业画像为虚构示例。
