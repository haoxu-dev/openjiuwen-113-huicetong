# -*- coding: utf-8 -*-
"""生态通道 Demo：IM 通知模板 + 本地向量记忆适配器。

合规边界：
- 只生成 payload 模板，不向任何真实账号/机器人/API 发送消息；
- payload 里必须带政策原文锚点与 gov.cn 核验链接，方便人自己核对；
- 本地向量记忆是可复现实现，不冒充平台向量数据库服务。
"""
from __future__ import annotations

import json
import re
from typing import Any


def build_notification(title: str, deadline: str, anchor: str, url: str) -> dict[str, str]:
    common = f"【惠策通盯窗】{title}；执行至 {deadline}。原文 {anchor}，核验：{url}。请人工核对，本工具不代提交。"
    return {
        "wecom": common,
        "dingtalk": common,
        "feishu": json.dumps({
            "msg_type": "interactive",
            "card": {
                "header": {"title": {"tag": "plain_text", "content": f"惠策通盯窗：{title}"}},
                "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": common}}],
            },
        }, ensure_ascii=False),
    }


def render_wecom_markdown(channels: dict[str, str]) -> str:
    return f"### 惠策通盯窗\n> {channels['wecom']}"


def render_dingtalk_markdown(channels: dict[str, str]) -> str:
    return f"### 惠策通盯窗\n\n{channels['dingtalk']}"


def render_feishu_card(channels: dict[str, str]) -> str:
    # 已由 build_notification 生成合法 JSON，这里保持原样返回，便于直接查看/复制。
    return channels["feishu"]


class VectorMemory:
    """本地向量记忆：字符 2-gram 计权，余弦相似；无需联网或外部服务。"""

    def __init__(self) -> None:
        self._items: list[dict[str, Any]] = []

    @staticmethod
    def _vector(text: str) -> dict[str, int]:
        tokens = re.findall(r"[A-Za-z0-9]+|[一-鿿]{2}", text)
        vec: dict[str, int] = {}
        for token in tokens:
            vec[token] = vec.get(token, 0) + 1
        return vec

    def add(self, anchor: str, text: str, metadata: dict[str, Any] | None = None) -> None:
        self._items.append({"anchor": anchor, "text": text,
                            "vector": self._vector(text), "metadata": metadata or {}})

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        qv = self._vector(query)
        if not qv:
            return []
        scored = []
        for item in self._items:
            v = item["vector"]
            dot = sum(w * v.get(k, 0) for k, w in qv.items())
            nq = sum(w * w for w in qv.values()) ** 0.5
            nv = sum(w * w for w in v.values()) ** 0.5
            score = dot / (nq * nv) if nq and nv else 0.0
            if score > 0:
                scored.append({"anchor": item["anchor"], "score": score,
                               "text": item["text"], "metadata": item["metadata"]})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]


def vector_memory() -> VectorMemory:
    return VectorMemory()
