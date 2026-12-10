# -*- coding: utf-8 -*-
"""惠策通 · 官方 long-term memory 经验层

把自演进能力从本地字典升级为 openJiuwen SDK 的 LongTermMemory 变量记忆：

  - 变量键位于 user_var/<user_id>/<scope_id>/experience；
  - 首次写入前先用 add_memories() 预置空数组，避免 SDK 的 update_user_variable()
    在变量不存在时静默丢弃；
  - 只回写本次真实判定里出现的「需确认」政策与缺失字段，不预置主观结论；
  - 同一画像两次请求能读到上次经验，不同画像不串；
  - SDK 不可用时返回 None，由 server 回退原有本地经验层。
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import hashlib
import json
import os
import pathlib
import time
from typing import Any

NAME = "openjiuwen.LongTermMemory"
SCOPE = "huicetong_experience_v1"
VAR = "experience"
MAX_RECORDS = 50


class _NoopIndex:
    """变量记忆不依赖语义索引，但 SDK 要求先注册一个 BaseMemoryIndex。"""

    async def add_memories(self, *a, **kw): return None
    async def update_memories(self, *a, **kw): return None
    async def delete_memories(self, *a, **kw): return None
    async def delete_by_user(self, *a, **kw): return None
    async def delete_by_scope(self, *a, **kw): return None
    async def delete_by_user_and_scope(self, *a, **kw): return None
    async def search(self, *a, **kw): return []
    async def get_by_id(self, *a, **kw): return None
    async def list_user_scopes(self, *a, **kw): return []
    async def cleanup_backup(self, *a, **kw): return None
    def set_storage_codec(self, *a, **kw): return None


class OfficialExperienceMemory:
    def __init__(self) -> None:
        self.available = False
        self.error = ""
        self._ready = False
        self._mem = None
        self._kv = None
        self._persistent = False
        self._VariableUnit = None
        self._init_lock = asyncio.Lock()
        self._rw_lock = asyncio.Lock()
        try:
            from openjiuwen.core.foundation.store import InMemoryKVStore
            from openjiuwen.core.memory import LongTermMemory
            from openjiuwen.core.memory.manage.index.variable_manager import VariableUnit

            self._VariableUnit = VariableUnit
            try:
                # 官方自带的本地文件持久化 KV：默认就持久化，服务重启后经验仍在。
                # 评审/自检可用 HUICETONG_MEMORY_DB 指到临时目录；不设置时落在 demo/.memory。
                from openjiuwen.core.foundation.store.kv.shelve_store import ShelveStore
                db_path = os.getenv("HUICETONG_MEMORY_DB") or str(
                    pathlib.Path(__file__).parent / ".memory" / "experience")
                self._kv = ShelveStore(db_path)
                self._persistent = True
            except Exception:
                self._kv = None
            if self._kv is None:
                self._kv = InMemoryKVStore()
            self._mem = LongTermMemory()
            self.available = True
        except Exception as exc:  # pragma: no cover - 离线兜底
            self.error = type(exc).__name__

    async def _ensure(self) -> bool:
        if not self.available:
            return False
        async with self._init_lock:
            if self._ready:
                return True
            try:
                await self._mem.register_plugin(
                    name="semantic_index", cls=_NoopIndex, params={})
                await self._mem.register_store(kv_store=self._kv)
                self._ready = True
                return True
            except Exception as exc:  # pragma: no cover - 离线兜底
                self.available = False
                self.error = type(exc).__name__
                return False

    @staticmethod
    def _profile_key(profile: dict[str, Any]) -> str:
        raw = json.dumps(profile, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

    async def _ensure_variable(self, user_id: str) -> None:
        current = await self._mem.variable_manager.query_variable(
            user_id, SCOPE, VAR)
        if current.get(VAR) in (None, ""):
            await self._mem.variable_manager.add_memories(
                user_id, SCOPE,
                {"variable": [self._VariableUnit(VAR, "[]")]})

    async def _read(self, user_id: str) -> list[dict[str, Any]]:
        await self._ensure_variable(user_id)
        got = await self._mem.get_variables(VAR, user_id=user_id, scope_id=SCOPE)
        text = got.get(VAR) or "[]"
        try:
            value = json.loads(text)
        except (TypeError, ValueError):
            return []
        return value if isinstance(value, list) else []

    async def _write(self, user_id: str, records: list[dict[str, Any]]) -> None:
        await self._ensure_variable(user_id)
        await self._mem.update_variables(
            {VAR: json.dumps(records, ensure_ascii=False)},
            user_id=user_id, scope_id=SCOPE)

    @staticmethod
    def _hints(records: list[dict[str, Any]], profile: dict[str, Any]) -> list[str]:
        missing = sorted({m for r in records for m in r.get("missing_fields", [])
                          if profile.get(m) in (None, "")})
        return [f"【经验】字段 {m} 上次判定缺失，本次仍未填，先补录再核对。"
                for m in missing]

    @staticmethod
    def _new_record(profile: dict[str, Any],
                    verdicts: list[dict[str, Any]]) -> dict[str, Any]:
        uncertain = [v.get("policy_key", "") for v in verdicts
                     if v.get("level") == "需确认"
                     or v.get("reason", "").startswith("CHECK")]
        missing = sorted({m for v in verdicts for m in v.get("missing", [])})
        return {
            "at": _dt.datetime.now().isoformat(timespec="seconds"),
            "profile": OfficialExperienceMemory._profile_key(profile),
            "uncertain": uncertain,
            "missing_fields": missing,
            "verdict_count": len(verdicts),
        }

    async def build(self, profile: dict[str, Any],
                    verdicts: list[dict[str, Any]]) -> dict[str, Any] | None:
        """先读历史提示，再写本轮真实经验，最后读回确认，返回可展示结构。"""
        if not await self._ensure():
            return None
        user_id = self._profile_key(profile)
        t0 = time.perf_counter()
        async with self._rw_lock:
            before = await self._read(user_id)
            hints = self._hints(before, profile)
            record = self._new_record(profile, verdicts)
            after = before + [record]
            if len(after) > MAX_RECORDS:
                after = after[-MAX_RECORDS:]
            await self._write(user_id, after)
            confirmed = await self._read(user_id)
        ms = int((time.perf_counter() - t0) * 1000)
        return {
            "backend": NAME,
            "available": True,
            "user_scope": f"{user_id[:8]}/{SCOPE}",
            "experience": {
                "records": len(confirmed),
                "hints": hints,
                "this_time": {
                    "uncertain": record["uncertain"],
                    "missing_fields": record["missing_fields"],
                },
            },
            "trace": [
                {
                    "agent": "ExperienceMemory",
                    "action": "官方记忆检索",
                    "detail": (f"从 {NAME} 读取 {len(before)} 条历史经验，"
                               f"命中提示 {len(hints)} 条"),
                    "ms": ms,
                },
                {
                    "agent": "ExperienceMemory",
                    "action": "官方记忆回写",
                    "detail": (f"仅从本次真实判定回写：需确认 "
                               f"{len(record['uncertain'])} 条 / 缺失字段 "
                               f"{len(record['missing_fields'])} 个，现存 "
                               f"{len(confirmed)} 条"),
                    "ms": 0,
                },
            ],
        }

    def status(self) -> dict[str, Any]:
        # available 表示官方记忆后端已挂载、SDK 导入成功，开箱 `/api/runtime` 即可核验；
        # ready 单独表示插件与 store 是否已在首次 build() 中注册完成。两者分开报，
        # 避免“开箱可用”被惰性初始化状态误报为 false。
        return {
            "backend": NAME if self.available else "offline.ExperienceLayer",
            "available": bool(self.available and not self.error),
            "ready": bool(self._ready),
            "persistent": bool(self._persistent),
            "error": self.error,
        }
