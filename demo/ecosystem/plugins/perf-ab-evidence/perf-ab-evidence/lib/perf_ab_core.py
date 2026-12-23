# coding: utf-8
"""性能 A/B 证据闭环 —— 共享纯逻辑核心（不依赖 openjiuwen / 无网络 / 确定性）。

提供：
- ``build_protocol(inputs)``            协议构建（Tool 1 共享逻辑）
- ``canonical_json(obj)``               canonical JSON（sort_keys / ensure_ascii=False / 紧凑分隔符）
- ``canonical_hash(obj)``               sha256 hex（对 canonical JSON）
- ``compute_protocol_hash(protocol)``   协议哈希（排除 protocol_hash 自身）
- ``audit_bundle(bundle)``             从自包含证据 bundle 重算完整审计结果（Rail 与 claim_audit 共用）
- ``extract_perf_claims(text)``        从文本提取量化性能改善声明（Rail 与 claim_audit 共用）
- ``extract_evidence_comments(text)``  提取 ``<!-- perf-evidence {...} -->`` 注释块
- ``make_evidence_comment(bundle)``    生成单行 HTML 证据注释（``--`` 转义防提前闭合）

设计原则：离线、确定性（固定 seed 同输入逐次一致）、不编造数据、不执行 benchmark。
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from typing import Any

PROTOCOL_SCHEMA = "perf-ab-protocol/v1"
EVIDENCE_SCHEMA = "perf-evidence/v1"

DEFAULT_CONFIDENCE = 0.95
DEFAULT_BOOTSTRAP_ITERATIONS = 1000
MAX_BOOTSTRAP_ITERATIONS = 10000
DEFAULT_MIN_RELATIVE_GAIN = 0.05
DEFAULT_WARMUP = 1
DEFAULT_SEED = 0
DEFAULT_ENVIRONMENT_ID = "unspecified"

VALID_DIRECTIONS = ("lower_better", "higher_better")

# ---------------------------------------------------------------------------
# 基础工具：canonical JSON / 哈希
# ---------------------------------------------------------------------------


def canonical_json(obj: Any) -> str:
    """canonical JSON：键排序、不转义非 ASCII、紧凑分隔符。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_hash(obj: Any) -> str:
    """sha256 hex（对 canonical JSON 字符串）。"""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _sanitize_json(value: Any) -> Any:
    """把不可 JSON 序列化/非有限值安全降级，保证坏 bundle 的证据 ID 计算不抛异常。"""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        try:
            s = str(value)
        except ValueError:
            return "<bigint>"
        return value if len(s) <= 100 else f"<bigint:{s[:60]}...>"
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(x) for x in value]
    if isinstance(value, dict):
        return {str(k): _sanitize_json(v) for k, v in value.items()}
    return repr(value)[:200]


def compute_protocol_hash(protocol: dict[str, Any]) -> str:
    """协议哈希：protocol 排除 ``protocol_hash`` 自身后 canonical 哈希。"""
    body = {k: v for k, v in protocol.items() if k != "protocol_hash"}
    return canonical_hash(body)


def derive_bootstrap_seed(seed: int) -> int:
    """由用户 seed 派生确定性 bootstrap 种子。"""
    return (int(seed) ^ 0x9E3779B9) & 0x7FFFFFFF


def _round_report(value: Any, digits: int = 4) -> Any:
    """报告用四舍五入（仅展示，不参与判定）。"""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return round(float(value), digits)
    return value


# ---------------------------------------------------------------------------
# Tool 1：perf_protocol_build
# ---------------------------------------------------------------------------


def build_protocol(inputs: Any) -> dict[str, Any]:
    """校验入参并构建协议；非法返回 {"success": False, "error": ...}。"""
    if not isinstance(inputs, dict):
        return {"success": False, "error": "inputs 必须是 dict"}

    def _get(key: str, default: Any = None) -> Any:
        if key in inputs:
            return inputs[key]
        return default

    errors: list[str] = []

    workload_id = _get("workload_id")
    if not isinstance(workload_id, str) or not workload_id.strip():
        errors.append("workload_id 必须是非空字符串")

    metric = _get("metric")
    if not isinstance(metric, str) or not metric.strip():
        errors.append("metric 必须是非空字符串（如 p95_latency）")

    unit = _get("unit")
    if not isinstance(unit, str) or not unit.strip():
        errors.append("unit 必须是非空字符串（如 ms）")

    direction = _get("direction")
    if direction not in VALID_DIRECTIONS:
        errors.append("direction 必须是 'lower_better' 或 'higher_better'")

    samples = _get("samples")
    if isinstance(samples, bool) or not isinstance(samples, int) or not (5 <= samples <= 500):
        errors.append("samples 必须是 5..500 的整数（不接受 bool/float/字符串）")

    input_hash = _get("input_hash")
    if not isinstance(input_hash, str) or not input_hash.strip():
        errors.append("input_hash 必须是非空字符串")

    warmup = _get("warmup", DEFAULT_WARMUP)
    if isinstance(warmup, bool) or not isinstance(warmup, int) or not (0 <= warmup <= 100):
        errors.append("warmup 必须是 0..100 的整数")

    seed = _get("seed", DEFAULT_SEED)
    if isinstance(seed, bool) or not isinstance(seed, int) or not (0 <= seed <= 2_147_483_647):
        errors.append("seed 必须是 0..2147483647 的整数")

    command_before = _get("command_before", "")
    if not isinstance(command_before, str):
        errors.append("command_before 必须是字符串")
        command_before = ""

    command_after = _get("command_after", "")
    if not isinstance(command_after, str):
        errors.append("command_after 必须是字符串")
        command_after = ""

    environment_id = _get("environment_id", DEFAULT_ENVIRONMENT_ID)
    if not isinstance(environment_id, str) or not environment_id.strip():
        errors.append("environment_id 必须是非空字符串")
        environment_id = DEFAULT_ENVIRONMENT_ID

    min_relative_gain = _get("min_relative_gain", DEFAULT_MIN_RELATIVE_GAIN)
    if isinstance(min_relative_gain, bool) or not isinstance(min_relative_gain, (int, float)):
        errors.append("min_relative_gain 必须是数值（0..10，比例表示，5%=0.05；bool 拒绝）")
        min_relative_gain = DEFAULT_MIN_RELATIVE_GAIN
    else:
        try:
            min_relative_gain = float(min_relative_gain)
        except (OverflowError, ValueError, TypeError):
            errors.append("min_relative_gain 数值过大或非法")
            min_relative_gain = DEFAULT_MIN_RELATIVE_GAIN
        else:
            if not (math.isfinite(min_relative_gain) and 0.0 <= min_relative_gain <= 10.0):
                errors.append("min_relative_gain 必须在 0..10 之间（比例表示，5%=0.05）")

    if errors:
        return {"success": False, "error": "；".join(errors)}

    warnings: list[str] = []
    if samples < 10:
        warnings.append("样本数少于 10 对，置信区间可能不稳定")
    if warmup == 0:
        warnings.append("未设置预热轮次，冷启动可能污染结果")

    bootstrap_seed = derive_bootstrap_seed(seed)
    rng = random.Random(seed)
    # 合同要求：sequence 长度 2*samples（展平的执行步骤序列），每对先决定 AB/BA 再依次拼接
    sequence: list[str] = []
    for _ in range(samples):
        pair = ["before", "after"] if rng.random() < 0.5 else ["after", "before"]
        sequence.extend(pair)

    protocol: dict[str, Any] = {
        "schema": PROTOCOL_SCHEMA,
        "workload_id": workload_id.strip(),
        "metric": metric.strip(),
        "unit": unit.strip(),
        "direction": direction,
        "samples": samples,
        "warmup": warmup,
        "seed": seed,
        "input_hash": input_hash.strip(),
        "environment_id": environment_id.strip(),
        "command_before": command_before,
        "command_after": command_after,
        "confidence": DEFAULT_CONFIDENCE,
        "bootstrap_iterations": DEFAULT_BOOTSTRAP_ITERATIONS,
        "bootstrap_seed": bootstrap_seed,
        "run_plan": {
            "paired": True,
            "pairs": samples,
            "sequence": sequence,
            "order_method": "seeded_per_pair_ab_ba",
        },
        "pass_criteria": {
            "correctness_required": True,
            "min_relative_gain": min_relative_gain,
            "confidence": DEFAULT_CONFIDENCE,
            "bootstrap_iterations": DEFAULT_BOOTSTRAP_ITERATIONS,
            "direction": direction,
            "ci_lower_must_exceed": 0.0,
        },
    }
    protocol["protocol_hash"] = compute_protocol_hash(protocol)

    collection_template = {
        "before": [{"metric": None, "correctness_output_hash": None} for _ in range(samples)],
        "after": [{"metric": None, "correctness_output_hash": None} for _ in range(samples)],
        "metadata": {
            "environment_id": environment_id.strip(),
            "input_hash": input_hash.strip(),
            "warmup_completed": warmup > 0,
            "units": {"before": unit.strip(), "after": unit.strip()},
        },
    }

    return {
        "success": True,
        "protocol": protocol,
        "protocol_hash": protocol["protocol_hash"],
        "markdown_brief": _protocol_markdown_brief(protocol),
        "warnings": warnings,
        "collection_template": collection_template,
    }


def _protocol_markdown_brief(protocol: dict[str, Any]) -> str:
    criteria = protocol["pass_criteria"]
    return (
        f"## A/B 测试协议摘要\n\n"
        f"- 工作负载（workload_id）：`{protocol['workload_id']}`\n"
        f"- 指标（metric）：`{protocol['metric']}`（单位：{protocol['unit']}）\n"
        f"- 方向（direction）：`{protocol['direction']}`（lower_better=越小越好，higher_better=越大越好）\n"
        f"- 样本量（samples）：{protocol['samples']} 对（配对执行，每对顺序按 seed={protocol['seed']} 随机化 AB/BA）\n"
        f"- 预热（warmup）：{protocol['warmup']} 轮\n"
        f"- 环境（environment_id）：`{protocol['environment_id']}`\n"
        f"- 输入哈希（input_hash）：`{protocol['input_hash']}`\n"
        f"- 判定阈值（min_relative_gain）：{criteria['min_relative_gain'] * 100:.1f}%（中位数相对改善须达到该比例）\n"
        f"- 置信水平：{criteria['confidence']}（bootstrap {criteria['bootstrap_iterations']} 次，seed={protocol['bootstrap_seed']}）\n\n"
        f"执行提示：修复前后使用**同一负载/同一输入/同一环境**，保持相同样本数；"
        f"每对按 run_plan.sequence 的顺序执行；保留两侧输出的正确性证据（输出哈希或显式声明）。"
        f"本工具只定义协议，不执行任何压测，也不虚构数据。"
    )


# ---------------------------------------------------------------------------
# 统计工具
# ---------------------------------------------------------------------------


def _summarize(arr: list[float]) -> dict[str, Any]:
    """n / mean / median / p95 / stdev / min / max。p95 用 nearest-rank。"""
    n = len(arr)
    mean = sum(arr) / n
    ordered = sorted(arr)
    # median：奇数取中，偶数取中间两数均值
    mid = n // 2
    median = ordered[mid] if n % 2 == 1 else (ordered[mid - 1] + ordered[mid]) / 2.0
    # p95 nearest-rank：index = max(0, ceil(0.95*n)-1)
    p95_idx = max(0, math.ceil(0.95 * n) - 1)
    p95 = ordered[p95_idx]
    if n >= 2:
        var = sum((x - mean) ** 2 for x in arr) / (n - 1)
        stdev = math.sqrt(var)
    else:
        stdev = 0.0
    return {
        "n": n,
        "mean": float(mean),
        "median": float(median),
        "p95": float(p95),
        "stdev": float(stdev),
        "min": float(min(arr)),
        "max": float(max(arr)),
    }


def _relative_gain(before_median: float, after_median: float, direction: str) -> float:
    """改善比例（正=更好）。"""
    if direction == "lower_better":
        return (before_median - after_median) / before_median
    return (after_median - before_median) / before_median


def _bootstrap_ci(
    before: list[float],
    after: list[float],
    direction: str,
    bootstrap_seed: int,
    iterations: int,
) -> tuple[list[float] | None, str | None]:
    """配对 bootstrap：每次按配对索引重采样（保留同一对 before/after 的配对信息）。"""
    rng = random.Random(bootstrap_seed)
    n = len(before)
    gains: list[float] = []
    for _ in range(iterations):
        idxs = [rng.randrange(n) for _ in range(n)]
        b_sample = [before[i] for i in idxs]
        a_sample = [after[i] for i in idxs]
        b_median = sorted(b_sample)[n // 2] if n % 2 == 1 else (
            sorted(b_sample)[n // 2 - 1] + sorted(b_sample)[n // 2]) / 2.0
        a_ordered = sorted(a_sample)
        a_median = a_ordered[n // 2] if n % 2 == 1 else (a_ordered[n // 2 - 1] + a_ordered[n // 2]) / 2.0
        if b_median <= 0:
            continue
        gains.append(_relative_gain(b_median, a_median, direction))
    if not gains:
        return None, "BOOTSTRAP_NO_VALID_SAMPLE"
    gains.sort()
    m = len(gains)
    lo_idx = min(m - 1, max(0, math.ceil(0.025 * m) - 1))
    hi_idx = min(m - 1, max(0, math.ceil(0.975 * m) - 1))
    return [gains[lo_idx], gains[hi_idx]], None


# ---------------------------------------------------------------------------
# Tool 2 核心：audit_bundle（Rail 与 claim_audit 共用，必须确定性）
# ---------------------------------------------------------------------------


def audit_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    """从自包含证据 bundle 重算审计结果。

    返回字段与 Tool ``perf_ab_audit`` 一致；坏 bundle 不抛异常，返回 success:false。
    注意：不信任 bundle 内自带的 verdict/stats —— 全部重算。
    """
    if not isinstance(bundle, dict):
        return {"success": False, "error": "bundle 必须是 dict"}
    protocol = bundle.get("protocol")
    if not isinstance(protocol, dict):
        return {"success": False, "error": "bundle 缺少 protocol（必须为 dict）"}

    samples = protocol.get("samples")
    before = bundle.get("before")
    after = bundle.get("after")
    direction = protocol.get("direction")

    # ---- 结构错误 -> success:false ----
    if (
        not isinstance(samples, int)
        or isinstance(samples, bool)
        or not (5 <= samples <= 500)
        or direction not in VALID_DIRECTIONS
    ):
        return {"success": False, "error": "bundle.protocol 关键字段缺失或非法（samples/direction）"}
    if not isinstance(before, list) or not isinstance(after, list):
        return {"success": False, "error": "bundle.before/after 必须是 list"}

    # ---- 不可信 protocol 字段预校验（避免畸形 protocol 抛异常/绕过阈值/长时间阻塞）----
    try:
        canonical_json(protocol)
    except (TypeError, ValueError, OverflowError):
        return {"success": False, "error": "bundle.protocol 包含不可 JSON 序列化的字段"}
    pass_criteria = protocol.get("pass_criteria")
    if not isinstance(pass_criteria, dict):
        return {"success": False, "error": "bundle.protocol.pass_criteria 必须是 dict"}
    min_gain_v = pass_criteria.get("min_relative_gain", DEFAULT_MIN_RELATIVE_GAIN)
    if isinstance(min_gain_v, bool) or not isinstance(min_gain_v, (int, float)):
        return {"success": False, "error": "bundle.protocol.pass_criteria.min_relative_gain 必须是 0..10 的有限数值"}
    try:
        mgf = float(min_gain_v)
    except (OverflowError, ValueError, TypeError):
        return {"success": False, "error": "bundle.protocol.pass_criteria.min_relative_gain 必须是 0..10 的有限数值"}
    if not (math.isfinite(mgf) and 0.0 <= mgf <= 10.0):
        return {"success": False, "error": "bundle.protocol.pass_criteria.min_relative_gain 必须是 0..10 的有限数值"}
    bootstrap_iterations = protocol.get("bootstrap_iterations", DEFAULT_BOOTSTRAP_ITERATIONS)
    if (
        isinstance(bootstrap_iterations, bool)
        or not isinstance(bootstrap_iterations, int)
        or not (1 <= bootstrap_iterations <= MAX_BOOTSTRAP_ITERATIONS)
    ):
        return {"success": False, "error": f"bundle.protocol.bootstrap_iterations 必须是 1..{MAX_BOOTSTRAP_ITERATIONS} 的整数"}
    bootstrap_seed = protocol.get("bootstrap_seed")
    if bootstrap_seed is None:
        seed0 = protocol.get("seed", DEFAULT_SEED)
        if (
            isinstance(seed0, bool)
            or not isinstance(seed0, int)
            or not (0 <= seed0 <= 2_147_483_647)
        ):
            return {"success": False, "error": "bundle.protocol.bootstrap_seed/seed 非法"}
        bootstrap_seed = derive_bootstrap_seed(seed0)
    elif (
        isinstance(bootstrap_seed, bool)
        or not isinstance(bootstrap_seed, int)
        or not (0 <= bootstrap_seed <= 2_147_483_647)
    ):
        return {"success": False, "error": "bundle.protocol.bootstrap_seed 必须是 0..2147483647 的整数"}

    # ---- 步骤 1：protocol_hash 校验 ----
    recomputed = compute_protocol_hash(protocol)
    declared_hash = protocol.get("protocol_hash")
    if declared_hash is not None and declared_hash != recomputed:
        return _finish_invalid(bundle, protocol, "PROTOCOL_HASH_MISMATCH",
                               "protocol 携带的 protocol_hash 与重算值不一致，协议可能被篡改")

    # ---- 步骤 2：样本数校验 ----
    if len(before) != samples or len(after) != samples or len(before) != len(after):
        return _finish_invalid(
            bundle, protocol, "SAMPLE_COUNT_MISMATCH",
            f"样本数不匹配：before={len(before)}，after={len(after)}，protocol.samples={samples}")

    # ---- 步骤 3：样本值校验 ----
    for label, arr in (("before", before), ("after", after)):
        for i, v in enumerate(arr):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return _finish_invalid(
                    bundle, protocol, "INVALID_SAMPLE_VALUE",
                    f"{label}[{i}] 不是数值（{type(v).__name__}），样本必须是 int/float（非 bool）")
            try:
                fv = float(v)
            except (OverflowError, ValueError, TypeError):
                return _finish_invalid(
                    bundle, protocol, "INVALID_SAMPLE_VALUE",
                    f"{label}[{i}] 数值过大/无法转换为有限浮点数")
            if math.isnan(fv) or math.isinf(fv):
                return _finish_invalid(
                    bundle, protocol, "INVALID_SAMPLE_VALUE",
                    f"{label}[{i}] 非有限数值（NaN/Inf）")
            if fv < 0:
                return _finish_invalid(
                    bundle, protocol, "INVALID_SAMPLE_VALUE",
                    f"{label}[{i}] 为负值（{fv}），性能样本必须 >= 0")

    # ---- 步骤 4：元数据一致性 ----
    env_id = bundle.get("environment_id")
    if env_id is not None and (
        not isinstance(env_id, str) or env_id != protocol.get("environment_id")
    ):
        return _finish_invalid(
            bundle, protocol, "ENVIRONMENT_MISMATCH",
            f"environment_id 不一致：bundle={env_id!r}，protocol={protocol.get('environment_id')!r}")
    input_hash = bundle.get("input_hash")
    if input_hash is not None and (
        not isinstance(input_hash, str) or input_hash != protocol.get("input_hash")
    ):
        return _finish_invalid(
            bundle, protocol, "INPUT_HASH_MISMATCH",
            f"input_hash 不一致：bundle={input_hash!r}，protocol={protocol.get('input_hash')!r}")
    warmup_completed = bundle.get("warmup_completed")
    if warmup_completed is not None and not isinstance(warmup_completed, bool):
        return _finish_invalid(
            bundle, protocol, "WARMUP_NOT_COMPLETED",
            "warmup_completed 必须为 bool（true/false）或省略")
    if warmup_completed is None:
        warmup_completed = True  # 省略视为 True
    if warmup_completed is False:
        return _finish_invalid(
            bundle, protocol, "WARMUP_NOT_COMPLETED",
            "warmup_completed=false：未确认预热完成，冷启动可能污染结果，证据不可用")

    correctness_warnings: list[str] = []

    # ---- 步骤 5：正确性证据 ----
    oh_b = bundle.get("output_hash_before")
    oh_a = bundle.get("output_hash_after")
    preserved = bundle.get("correctness_preserved")
    oh_b_s = oh_b.strip() if isinstance(oh_b, str) else None
    oh_a_s = oh_a.strip() if isinstance(oh_a, str) else None
    oh_b_ok = bool(oh_b_s)
    oh_a_ok = bool(oh_a_s)

    correctness_ok = False
    basis: str | None = None
    invalid_reason: tuple[str, str] | None = None
    correctness_changed = False

    if preserved is False:
        # 明确声明未保持正确性：一律视为正确性已改变（即使哈希相等也不放行）
        correctness_changed = True
    elif oh_b_ok and oh_a_ok and oh_b_s == oh_a_s:
        correctness_ok = True
        basis = "output_hash"
    elif oh_b_ok and oh_a_ok:
        # 两个哈希都存在但不等
        if preserved is True:
            correctness_ok = True
            basis = "declared_preserved"
            correctness_warnings.append(
                "输出哈希不一致，但显式声明 correctness_preserved=true；建议补充正确性复核说明")
        else:
            correctness_changed = True
    else:
        # 只有一个哈希或都缺
        if preserved is True:
            correctness_ok = True
            basis = "declared_preserved"
            correctness_warnings.append("未提供完整输出哈希，正确性仅基于显式声明 correctness_preserved=true")
        else:
            invalid_reason = (
                "INCOMPLETE_OUTPUT_HASH" if (oh_b_ok or oh_a_ok) else "MISSING_CORRECTNESS_EVIDENCE",
                "缺少完整正确性证据：两侧输出哈希必须都存在且相等，或显式声明 correctness_preserved=true",
            )

    if correctness_changed:
        reason_code = "CORRECTNESS_DECLARED_FALSE" if preserved is False else "OUTPUT_CHANGED_WITHOUT_CORRECTNESS_PROOF"
        return _finish_invalid(
            bundle, protocol, reason_code,
            "输出正确性未保持：修复前后输出哈希不一致且无 correctness_preserved 声明"
            if reason_code == "OUTPUT_CHANGED_WITHOUT_CORRECTNESS_PROOF"
            else "显式声明 correctness_preserved=false，输出正确性未证明，不得进行性能比较",
            correctness_changed=True,
            correctness_ok=False,
            basis=None,
        )

    if invalid_reason is not None:
        return _finish_invalid(bundle, protocol, invalid_reason[0], invalid_reason[1])

    # ---- 步骤 6：统计与判定 ----
    before_stats = _summarize([float(x) for x in before])
    after_stats = _summarize([float(x) for x in after])
    median_before = before_stats["median"]
    median_after = after_stats["median"]

    if median_before <= 0:
        return _finish_invalid(
            bundle, protocol, "NON_POSITIVE_BASELINE",
            f"基线中位数非正（{median_before}），无法计算相对改善",
            correctness_ok=correctness_ok, basis=basis)

    relative_gain = _relative_gain(median_before, median_after, direction)

    ci95, boot_err = _bootstrap_ci(
        [float(x) for x in before], [float(x) for x in after],
        direction, bootstrap_seed, bootstrap_iterations)
    if boot_err is not None:
        return _finish_invalid(
            bundle, protocol, boot_err, "bootstrap 未产生有效样本，无法计算置信区间",
            correctness_ok=correctness_ok, basis=basis)

    min_gain = float(min_gain_v)

    if ci95[1] < 0:
        verdict, reason_code = "REGRESSION", "CI_BELOW_ZERO"
        reason = (
            f"95% CI [{ci95[0]*100:.2f}%, {ci95[1]*100:.2f}%] 完全低于 0："
            f"实测相对变化为负，修复后性能变差（回归）")
    elif ci95[0] > 0 and relative_gain >= min_gain:
        verdict, reason_code = "PROVEN", "CI_ABOVE_ZERO_AND_MIN_GAIN_MET"
        reason = (
            f"95% CI [{ci95[0]*100:.2f}%, {ci95[1]*100:.2f}%] 完全高于 0，"
            f"且实测改善 {relative_gain*100:.2f}% >= 阈值 {min_gain*100:.2f}%：提升被证据支持")
    elif ci95[0] > 0:
        verdict, reason_code = "INCONCLUSIVE", "BELOW_MIN_GAIN"
        reason = (
            f"95% CI [{ci95[0]*100:.2f}%, {ci95[1]*100:.2f}%] 高于 0，"
            f"但实测改善 {relative_gain*100:.2f}% 低于阈值 {min_gain*100:.2f}%：证据不足")
    else:
        verdict, reason_code = "INCONCLUSIVE", "CI_CROSSES_ZERO"
        reason = (
            f"95% CI [{ci95[0]*100:.2f}%, {ci95[1]*100:.2f}%] 跨越 0："
            f"无法排除无改善或回归的可能，证据不足")

    max_claimable = max(0.0, ci95[0] * 100) if verdict == "PROVEN" else 0.0

    # effect_size：按改善方向的均值差 / 合并样本标准差
    if direction == "lower_better":
        mean_diff = before_stats["mean"] - after_stats["mean"]
    else:
        mean_diff = after_stats["mean"] - before_stats["mean"]
    sd1, sd2 = before_stats["stdev"], after_stats["stdev"]
    pooled_sd = math.sqrt((sd1 * sd1 + sd2 * sd2) / 2.0)
    if pooled_sd == 0:
        effect_size: float | None = 0.0 if mean_diff == 0 else None
    else:
        effect_size = mean_diff / pooled_sd

    evidence_id = _bundle_evidence_id(bundle)
    evidence_bundle = _normalized_bundle(bundle)
    evidence_comment = make_evidence_comment(evidence_bundle)

    result = {
        "success": True,
        "verdict": verdict,
        "direction": protocol.get("direction"),
        "metric": protocol.get("metric"),
        "reason": reason,
        "reason_code": reason_code,
        "stats": {"before": before_stats, "after": after_stats},
        "relative_gain": float(relative_gain),
        "relative_gain_pct": float(relative_gain * 100),
        "ci95": [float(ci95[0]), float(ci95[1])],
        "ci95_pct": [float(ci95[0] * 100), float(ci95[1] * 100)],
        "effect_size": effect_size,
        "max_claimable_gain_pct": float(max_claimable),
        "correctness": {"ok": bool(correctness_ok), "basis": basis},
        "evidence_id": evidence_id,
        "evidence_bundle": evidence_bundle,
        "evidence_comment": evidence_comment,
        "warnings": correctness_warnings,
        "summary": {
            "verdict": verdict,
            "reason_code": reason_code,
            "samples": samples,
            "median_before": _round_report(median_before),
            "median_after": _round_report(median_after),
            "relative_gain_pct": _round_report(relative_gain * 100),
            "ci95_pct": [_round_report(ci95[0] * 100), _round_report(ci95[1] * 100)],
            "max_claimable_gain_pct": _round_report(max_claimable),
            "correctness_ok": bool(correctness_ok),
            "unit": protocol.get("unit"),
            "metric": protocol.get("metric"),
        },
        "markdown_report": _audit_markdown_report(
            bundle, protocol, verdict, reason, reason_code, before_stats, after_stats,
            relative_gain, ci95, max_claimable, correctness_ok, basis,
            evidence_id, evidence_comment),
    }
    return result


def _finish_invalid(
    bundle: dict[str, Any],
    protocol: dict[str, Any],
    reason_code: str,
    reason: str,
    correctness_changed: bool = False,
    correctness_ok: bool = False,
    basis: str | None = None,
) -> dict[str, Any]:
    """INVALID / CORRECTNESS_CHANGED 的统一出口：success=True，字段齐全，不判 PROVEN。"""
    verdict = "CORRECTNESS_CHANGED" if correctness_changed else "INVALID"
    evidence_id = _bundle_evidence_id(bundle)
    evidence_bundle = _normalized_bundle(bundle)
    return {
        "success": True,
        "verdict": verdict,
        "direction": protocol.get("direction"),
        "metric": protocol.get("metric"),
        "reason": reason,
        "reason_code": reason_code,
        "stats": None,
        "relative_gain": None,
        "relative_gain_pct": None,
        "ci95": None,
        "ci95_pct": None,
        "effect_size": None,
        "max_claimable_gain_pct": 0.0,
        "correctness": {"ok": bool(correctness_ok), "basis": basis},
        "evidence_id": evidence_id,
        "evidence_bundle": evidence_bundle,
        "evidence_comment": make_evidence_comment(evidence_bundle),
        "warnings": [],
        "summary": {
            "verdict": verdict,
            "reason_code": reason_code,
            "samples": protocol.get("samples"),
            "median_before": None,
            "median_after": None,
            "relative_gain_pct": None,
            "ci95_pct": None,
            "max_claimable_gain_pct": 0.0,
            "correctness_ok": bool(correctness_ok),
            "unit": protocol.get("unit"),
            "metric": protocol.get("metric"),
        },
        "markdown_report": _invalid_markdown_report(protocol, verdict, reason, reason_code, evidence_id),
    }


def _normalized_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    """证据 bundle 的规范化取值（用于 evidence_id 与 evidence_comment）。"""
    def _opt_str(v: Any) -> str | None:
        return v.strip() if isinstance(v, str) and v.strip() else None

    def _opt_bool(v: Any) -> bool | None:
        return bool(v) if isinstance(v, bool) else None

    protocol = bundle.get("protocol")
    return {
        "schema": EVIDENCE_SCHEMA,
        "protocol": _sanitize_json(protocol) if isinstance(protocol, dict) else {},
        "before": _sanitize_json(bundle.get("before")) if isinstance(bundle.get("before"), list) else [],
        "after": _sanitize_json(bundle.get("after")) if isinstance(bundle.get("after"), list) else [],
        "output_hash_before": _opt_str(bundle.get("output_hash_before")),
        "output_hash_after": _opt_str(bundle.get("output_hash_after")),
        "correctness_preserved": _opt_bool(bundle.get("correctness_preserved")),
        "environment_id": bundle.get("environment_id") if isinstance(bundle.get("environment_id"), str) else "",
        "input_hash": bundle.get("input_hash") if isinstance(bundle.get("input_hash"), str) else "",
        "warmup_completed": bool(bundle.get("warmup_completed")) if isinstance(bundle.get("warmup_completed"), bool) else True,
    }


def _bundle_evidence_id(bundle: dict[str, Any]) -> str:
    """evidence_id：canonical JSON 哈希自包含证据（schema + 规范化 bundle）。"""
    return canonical_hash(_normalized_bundle(bundle))


# ---------------------------------------------------------------------------
# Tool 3 核心：extract_perf_claims（Rail 与 claim_audit 共用）
# ---------------------------------------------------------------------------

_PERF_METRICS = (
    "性能", "耗时", "延迟", "响应时间", "响应速度", "速度", "吞吐", "吞吐量",
    "qps", "rps", "请求每秒", "每秒请求", "内存", "内存占用", "cpu",
    "运行时间", "处理时间", "p95", "p99", "首屏", "加载时间", "执行时间",
    "提速", "加速",
)
# 纯"提升 30%"无性能名词不识别：排除这些非性能名词上下文（库存/成本/利润/销售额等）
_NON_PERF_CONTEXT = ("库存", "成本", "利润", "销售额", "营收", "收入", "转化率", "销量")

_HEDGE_WORDS = (
    "目标", "预计", "预期", "预估", "希望", "计划", "争取", "打算", "可能", "也许",
    "或许", "如果", "假如", "假设", "理论上", "待验证", "待确认", "不能", "不可",
    "不会", "不应", "不要", "并非", "不是", "不认为", "否认", "无实测", "未实测",
    "未经", "没有实测", "没有数据", "无数据", "未验证",
)
_POST_HEDGE_RE = re.compile(r"待验证|待确认|未经证|仅供参考")
# 匹配内部否定：hedge 词出现在匹配起点之后、数值之前（如"性能没有提升30%"、
# "延迟并未降低 20%"）时同样不算肯定式声明。限定"动词前"窗口，避免误伤
# "没有/未" 出现在数值与 % 之间等无关位置。
_NEGATION_IN_MATCH_RE = re.compile(
    r"(?:没|未|没有|并非|不是|并不|不应|不要|不能|不可|不会|无需|别)(?=[^，。；;\n%]{0,8}%)"
)

_VERB_LOWER_BETTER = ("降到", "降至", "减少到", "减少至", "减少", "缩短到", "缩短至", "缩短",
                      "降低到", "降低至", "降低", "下降到", "下降至", "下降")
_VERB_HIGHER_BETTER = ("提升到", "提升至", "提升", "增加到", "增加至", "增加", "提高到",
                       "提高至", "提高", "升到", "升至", "涨到", "涨至", "涨")

# 动词与数值之间允许的常见词尾（"提升了 30%"、"降低了20%"、"提速了2倍"、"降到了120ms"、
# "提升了约 30%"）。可叠用（了+约/达到/超过...）。不含否定词（"没/未/不"由
# _HEDGE_WORDS 在匹配前 25 字符扫描 + _NEGATION_IN_MATCH_RE 在匹配内部扫描排除）。
_FOLER = r"(?:\s*(?:了|约|达到|将近|超过|接近|大约|差不多)){0,2}\s*"

# 指标固有方向：用于识别"动词与指标方向矛盾"的声明（如"延迟提升 30%"）
_LOWER_PREFERRED_METRICS = (
    "耗时", "延迟", "响应时间", "内存", "内存占用", "cpu", "运行时间",
    "处理时间", "p95", "p99", "首屏", "加载时间", "执行时间",
)
_HIGHER_PREFERRED_METRICS = ("吞吐", "吞吐量", "qps", "rps", "请求每秒", "每秒请求",
                             "响应速度", "速度")
_FULLWIDTH_TRANS = str.maketrans("０１２３４５６７８９％．～－", "0123456789%.~-")
_MD_MARK_RE = r"[*_`]*"

_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_EVIDENCE_COMMENT_RE = re.compile(r"<!--\s*perf-evidence\s+(\{.*?\})\s*-->", re.DOTALL)
# 宽松检测：凡含 perf-evidence 的 HTML 注释都算证据候选（JSON 损坏则记为无效证据）
_EVIDENCE_COMMENT_LOOSE_RE = re.compile(r"<!--[^>]*\bperf-evidence\b", re.DOTALL)
_SENTENCE_SPLIT_RE = re.compile(r"[。；;\n！!？?]+")

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def strip_hidden_blocks(text: str) -> str:
    """剥离 HTML 注释（含 perf-evidence 证据块），防止把证据 JSON 里的数字误识别为声明。"""
    return _COMMENT_RE.sub(" ", text or "")


def extract_evidence_comments(text: str) -> list[str]:
    """提取所有 ``<!-- perf-evidence {json} -->`` 注释中的 JSON 字符串（可能多个）。"""
    if not isinstance(text, str):
        return []
    return [m.group(1) for m in _EVIDENCE_COMMENT_RE.finditer(text)]


def has_perf_evidence_comment_marker(text: str) -> bool:
    """是否存在以 perf-evidence 开头的 HTML 注释（宽松检测，含损坏的注释）。"""
    if not isinstance(text, str):
        return False
    return bool(_EVIDENCE_COMMENT_LOOSE_RE.search(text))


def make_evidence_comment(bundle: dict[str, Any]) -> str:
    """生成单行 HTML 证据注释；JSON 内 ``--`` 转义为 ``\\u002d\\u002d`` 防提前闭合。"""
    payload = canonical_json(bundle)
    payload = payload.replace("--", "\\u002d\\u002d")
    return f"<!-- perf-evidence {payload} -->"


def _contains_perf_metric(segment: str) -> bool:
    low = segment.lower()
    for w in _PERF_METRICS:
        if w.lower() in low:
            return True
    return False


def _has_non_perf_context(segment: str) -> bool:
    return any(w in segment for w in _NON_PERF_CONTEXT)


def _is_hedged(segment: str, match_start: int, match_end: int | None = None) -> bool:
    """仅以当前分句为 hedge 上下文（不跨逗号/句号），并扫描匹配尾部之后的待验证词。"""
    pre = segment[max(0, match_start - 25):match_start]
    clause_prefix = re.split(r"[，。；;,\n]", pre)[-1]
    for w in _HEDGE_WORDS:
        if w in clause_prefix:
            return True
    if re.search(r"(?:没有|没|并未|未曾|不曾|未能?)\s*$", clause_prefix):
        return True
    tail_start = match_end if match_end is not None else match_start
    post = segment[tail_start:tail_start + 24]
    if _POST_HEDGE_RE.search(post):
        return True
    if match_end is not None and _NEGATION_IN_MATCH_RE.search(segment[match_start:match_end]):
        return True
    return False


def _verb_direction(verb: str) -> str | None:
    if verb in _VERB_LOWER_BETTER or verb in ("少", "少了"):
        return "lower"
    if verb in _VERB_HIGHER_BETTER or verb.startswith("快"):
        return "higher"
    return None


def _metric_direction(metric: str) -> str | None:
    low = (metric or "").lower()
    if any(w in low for w in _LOWER_PREFERRED_METRICS):
        return "lower"
    if any(w in low for w in ("吞吐", "qps", "rps", "请求每秒", "每秒请求", "响应速度", "速度")):
        return "higher"
    return None


def _infer_direction(segment: str) -> str | None:
    """按动词推断方向；矛盾或无法推断返回 None。"""
    has_lower = any(w in segment for w in _VERB_LOWER_BETTER)
    has_higher = any(w in segment for w in _VERB_HIGHER_BETTER)
    if has_lower and not has_higher:
        return "lower_better"
    if has_higher and not has_lower:
        return "higher_better"
    return None


def _fmt_num(v: float) -> str:
    if v == int(v):
        return str(int(v))
    return f"{v:g}"


def extract_perf_claims(text: str) -> list[dict[str, Any]]:
    """从文本提取肯定式、量化的性能改善声明。

    返回 [{"text", "kind": percent|fold|from_to, "claimed_gain_pct": float|None, "raw", "start", "end"}]。
    """
    if not isinstance(text, str) or not text.strip():
        return []
    # 先剥离 HTML 注释与隐藏证据块；把“降低了\n30%”这类折行数字接回同一句，再切句
    visible = strip_hidden_blocks(text)
    visible = re.sub(r"\n+(?=[ \t]*\d)", " ", visible)
    claims: list[dict[str, Any]] = []
    for segment in _SENTENCE_SPLIT_RE.split(visible):
        if not segment or not segment.strip():
            continue
        if not _contains_perf_metric(segment):
            continue
        seg_claims = _extract_claims_in_segment(segment)
        claims.extend(seg_claims)
    return claims


def _canonical_unit_value(value: float, unit: str) -> tuple[str, float] | None:
    """把 from_to 声明的单位换算到同量纲基准，避免 1.2s→800ms 被当 1.2→800 算出荒谬值。

    返回 (dimension, canonical_value)；未知单位/无量纲不参与换算返回 None。
    """
    u = unit.lower()
    if u in ("ms", "毫秒"):
        return ("time", value * 0.001)
    if u in ("s", "秒"):
        return ("time", value)
    if u == "%":
        return ("percent", value)
    if u == "kb":
        return ("bytes", value * 1024.0)
    if u == "mb":
        return ("bytes", value * 1024.0 ** 2)
    if u == "gb":
        return ("bytes", value * 1024.0 ** 3)
    if u in ("qps", "rps"):
        return ("rate", value)
    return None


def _extract_claims_in_segment(segment: str) -> list[dict[str, Any]]:
    segment = segment.translate(_FULLWIDTH_TRANS)
    out: list[dict[str, Any]] = []
    consumed: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in consumed)

    # --- 1) from_to："p95 从 200ms 降到 120ms" / "吞吐从 1000 提升到 1500 qps" ---
    # 数值与单位、数值与动词之间不允许跨空白/跨词（\s* 会误匹配 "降到 120" 中
    # 动词后仅隔空格的下一段数字，导致 "从 200 降到 120ms" 这类表述漏检）
    from_to_re = re.compile(
        r"(性能|耗时|延迟|响应时间|响应速度|速度|吞吐(?:量)?|qps|rps|请求每秒|每秒请求|"
        r"内存(?:占用)?|cpu|运行时间|处理时间|p95|p99|首屏|加载时间|执行时间)"
        r"\s*(?:从|由)?\s*" + _MD_MARK_RE + r"\s*(\d+(?:\.\d+)?)\s*" + _MD_MARK_RE
        + r"\s*(%|ms|秒|s|qps|rps|mb|kb|GB)?"
        r"\s*(降到|降至|减少到|减少至|减少|缩短到|缩短至|缩短|降低到|降低至|降低|"
        r"下降到|下降至|下降|提升到|提升至|提升|增加到|增加至|增加|提高到|提高至|提高|"
        r"升到|升至|涨到|涨至|涨)" + _FOLER + r"(?:到|至)?" + _FOLER + r"\s*"
        + _MD_MARK_RE + r"\s*(\d+(?:\.\d+)?)\s*" + _MD_MARK_RE
        + r"\s*(%|ms|秒|s|qps|rps|mb|kb|GB)?",
        re.IGNORECASE,
    )
    for m in from_to_re.finditer(segment):
        start, end = m.span()
        if _overlaps(start, end) or _is_hedged(segment, start, end):
            continue
        consumed.append((start, end))
        try:
            # 分组：1=metric 2=v1 3=v1单位 4=verb 5=v2 6=v2单位
            v1 = float(m.group(2))
            v2 = float(m.group(5))
            verb = m.group(4)
            u1 = (m.group(3) or "").lower()
            u2 = (m.group(6) or "").lower()
        except (TypeError, ValueError):
            continue
        gain_value: float | None
        if v1 <= 0:
            continue
        metric_word = (m.group(1) or "").lower()
        if bool(u1) != bool(u2):
            # 单边带单位：速率类指标（吞吐/qps/rps）的尾部单位可省略前侧同单位；
            # 其余（如“延迟从 2 降到 120ms”）单位歧义，不猜比例。
            if metric_word in ("吞吐", "吞吐量", "qps", "rps") and (u1 or u2) in ("qps", "rps"):
                pass
            else:
                gain_value = None
                v1 = 0.0  # 标记跳过下面的方向计算
        elif u1 and u2:
            c1 = _canonical_unit_value(v1, u1)
            c2 = _canonical_unit_value(v2, u2)
            if c1 is not None and c2 is not None and c1[0] == c2[0]:
                v1, v2 = c1[1], c2[1]
            else:
                # 单位量纲不同/无法换算：不猜，不给出可比较的改善幅度
                gain_value = None
                v1 = 0.0  # 标记跳过下面的方向计算
        if v1 > 0:
            metric_word = (m.group(1) or "").lower()
            verb_lower = verb in _VERB_LOWER_BETTER
            verb_higher = verb in _VERB_HIGHER_BETTER
            # 方向矛盾：如“延迟从 100ms 涨到 110ms”/“吞吐从 1000 降到 800”
            if (verb_lower and metric_word in _HIGHER_PREFERRED_METRICS) or \
               (verb_higher and metric_word in _LOWER_PREFERRED_METRICS):
                gain_value = None
            elif verb_lower:
                gain_value = (v1 - v2) / v1 * 100.0
            else:
                gain_value = (v2 - v1) / v1 * 100.0
        out.append({
            "text": segment.strip(),
            "kind": "from_to",
            "claimed_gain_pct": None if gain_value is None else float(gain_value),
            "metric_direction": _metric_direction(m.group(1)),
            "raw": m.group(0),
            "start": start,
            "end": end,
        })

    # --- 2) fold："提速 2 倍" / "性能提升 2 倍"（倍率 N 解释为改善 (N-1)*100%） ---
    fold_re = re.compile(
        r"(提速|加速|性能(?:\s*(?:提升|提高|增加))?|速度(?:\s*(?:提升|加快|提高))?"
        r"|吞吐(?:量)?(?:\s*(?:提升|提高))?|(?:qps|rps)(?:\s*(?:提升|提高))?)"
        + _FOLER + r"\s*"
        r"(\d+(?:\.\d+)?)\s*倍",
        re.IGNORECASE,
    )
    for m in fold_re.finditer(segment):
        start, end = m.span()
        if _overlaps(start, end) or _is_hedged(segment, start, end):
            continue
        consumed.append((start, end))
        try:
            n = float(m.group(2))
        except (TypeError, ValueError):
            continue
        if n <= 1:
            # "提速 1 倍" 语义歧义，不给出改善数值
            out.append({
                "text": segment.strip(),
                "kind": "fold",
                "claimed_gain_pct": None,
                "metric_direction": _metric_direction(m.group(1)),
                "raw": m.group(0),
                "start": start,
                "end": end,
            })
            continue
        out.append({
            "text": segment.strip(),
            "kind": "fold",
            "claimed_gain_pct": float((n - 1.0) * 100.0),
            "metric_direction": _metric_direction(m.group(1)),
            "raw": m.group(0),
            "start": start,
            "end": end,
        })

    # --- 3a) "提速 30%"（无第二个动词） ---
    speedup_pct_re = re.compile(
        r"(提速|加速)" + _FOLER + r"\s*" + _MD_MARK_RE + r"\s*"
        r"(\d+(?:\.\d+)?)(?:\s*[-~～–—]\s*(\d+(?:\.\d+)?))?\s*" + _MD_MARK_RE + r"\s*%",
        re.IGNORECASE,
    )
    for m in speedup_pct_re.finditer(segment):
        start, end = m.span()
        if _overlaps(start, end) or _is_hedged(segment, start, end):
            continue
        consumed.append((start, end))
        try:
            lo = float(m.group(2))
            hi = float(m.group(3)) if m.group(3) else lo
        except (TypeError, ValueError):
            continue
        out.append({
            "text": segment.strip(),
            "kind": "percent",
            "claimed_gain_pct": max(lo, hi),
            "metric_direction": None,
            "raw": m.group(0),
            "start": start,
            "end": end,
        })

    # --- 3b) percent："性能提升 30%" / "延迟降低 20%" / Markdown 加粗/行内代码/区间 ---
    percent_re = re.compile(
        r"(?P<metric>提速|加速|性能|耗时|延迟|响应时间|响应速度|速度|吞吐(?:量)?|qps|rps|"
        r"请求每秒|每秒请求|内存(?:占用)?|cpu|运行时间|处理时间|p95|p99|首屏|加载时间|执行时间)"
        r"(?!\s*(?:测试|覆盖|评分|得分|排名|通过率|数量|个数|次数))"
        r"(?:\s*(?:大幅|显著|明显|略微|稍微|进一步|有效|整体|约|可|能|已|了|将|有|"
        r"使用率|占用率|利用率|持续|继续))*\s*"
        r"(?P<verb>提升|增加|提高|降低|下降|减少|缩短|降到|降至|升到|升至|涨|快了?|少)"
        + _FOLER + r"\s*" + _MD_MARK_RE + r"\s*"
        r"(?P<v1>\d+(?:\.\d+)?)(?:\s*[-~～–—]\s*(?P<v2>\d+(?:\.\d+)?))?\s*"
        + _MD_MARK_RE + r"\s*%",
        re.IGNORECASE,
    )
    for m in percent_re.finditer(segment):
        start, end = m.span()
        if _overlaps(start, end) or _is_hedged(segment, start, end):
            continue
        consumed.append((start, end))
        try:
            lo = float(m.group("v1"))
            hi = float(m.group("v2")) if m.group("v2") else lo
            pct = max(lo, hi)
        except (TypeError, ValueError):
            continue
        verb = m.group("verb")
        vdir = _verb_direction(verb)
        # 方向矛盾：动词与指标固有方向相反（如"延迟提升 30%"——延迟应下降却用提升）
        # -> 无法解释为改善 -> claimed_gain_pct=None（仍识别为量化声明，判 UNVERIFIABLE）
        metric_word = m.group("metric").lower()
        metric_prefers_lower = metric_word in _LOWER_PREFERRED_METRICS
        metric_prefers_higher = metric_word in _HIGHER_PREFERRED_METRICS
        if (vdir == "lower" and metric_prefers_higher) or (vdir == "higher" and metric_prefers_lower):
            gain: float | None = None
        elif metric_word == "性能" and vdir == "lower":
            # 泛化“性能下降/降低”是退化方向，不能当正向改善
            gain = None
        elif vdir in ("lower", "higher"):
            gain = pct
        else:
            gain = None
        out.append({
            "text": segment.strip(),
            "kind": "percent",
            "claimed_gain_pct": gain,
            "metric_direction": _metric_direction(metric_word),
            "raw": m.group(0),
            "start": start,
            "end": end,
        })

    out.sort(key=lambda c: c.get("start", 0))
    return out


# ---------------------------------------------------------------------------
# Markdown 报告
# ---------------------------------------------------------------------------


def _audit_markdown_report(
    bundle: dict[str, Any],
    protocol: dict[str, Any],
    verdict: str,
    reason: str,
    reason_code: str,
    before_stats: dict[str, Any],
    after_stats: dict[str, Any],
    relative_gain: float,
    ci95: list[float],
    max_claimable: float,
    correctness_ok: bool,
    basis: str | None,
    evidence_id: str,
    evidence_comment: str,
) -> str:
    unit = protocol.get("unit", "")
    metric = protocol.get("metric", "")
    verdict_label = {
        "PROVEN": "PROVEN（提升被证据支持）",
        "INCONCLUSIVE": "INCONCLUSIVE（证据不足/未证明）",
        "REGRESSION": "REGRESSION（实测变慢/回归）",
    }.get(verdict, verdict)
    basis_label = {"output_hash": "输出哈希一致", "declared_preserved": "显式声明保持"}.get(basis, "无")
    return (
        f"## 性能 A/B 实测证据审计\n\n"
        f"**判定：{verdict_label}**（`{reason_code}`）\n\n"
        f"{reason}\n\n"
        f"| 项目 | 修复前 (before) | 修复后 (after) |\n"
        f"| --- | --- | --- |\n"
        f"| 中位数 ({metric}) | {_round_report(before_stats['median'])} {unit} | {_round_report(after_stats['median'])} {unit} |\n"
        f"| 均值 | {_round_report(before_stats['mean'])} {unit} | {_round_report(after_stats['mean'])} {unit} |\n"
        f"| p95 | {_round_report(before_stats['p95'])} {unit} | {_round_report(after_stats['p95'])} {unit} |\n"
        f"| 样本标准差 | {_round_report(before_stats['stdev'])} | {_round_report(after_stats['stdev'])} |\n"
        f"| 样本量 | {before_stats['n']} | {after_stats['n']} |\n\n"
        f"- 相对改善（中位数，正=更好）：{_round_report(relative_gain * 100)}%\n"
        f"- 95% CI（bootstrap，确定性 seed）：[{_round_report(ci95[0] * 100)}%, {_round_report(ci95[1] * 100)}%]\n"
        f"- **可宣称上限（max_claimable_gain_pct，95% CI 下界）：{_round_report(max_claimable)}%**\n"
        f"- 正确性证据：{'通过' if correctness_ok else '未通过'}（依据：{basis_label}）\n"
        f"- 协议哈希：`{protocol.get('protocol_hash', compute_protocol_hash(protocol) if isinstance(protocol.get('protocol_hash'), str) else 'n/a')}`\n"
        f"- 证据 ID：`{evidence_id}`\n\n"
        f"> 声明约束：仅核验本实测证据；不预测未来、不修代码、不外推到未测负载。"
        f"只有 verdict 为 PROVEN 时才可在 95% CI 下界（{_round_report(max_claimable)}%）以内宣称提升。"
        f"回复中请原样附带 audit 输出中的 evidence_comment 证据注释块。"
    )


def _invalid_markdown_report(
    protocol: dict[str, Any],
    verdict: str,
    reason: str,
    reason_code: str,
    evidence_id: str,
) -> str:
    verdict_label = "CORRECTNESS_CHANGED（输出正确性未证明，不可比较）" if verdict == "CORRECTNESS_CHANGED" else "INVALID（证据无效）"
    return (
        f"## 性能 A/B 实测证据审计\n\n"
        f"**判定：{verdict_label}**（`{reason_code}`）\n\n"
        f"{reason}\n\n"
        f"- 负载（workload_id）：`{protocol.get('workload_id', 'n/a')}`\n"
        f"- 指标：`{protocol.get('metric', 'n/a')}`（单位：{protocol.get('unit', 'n/a')}）\n"
        f"- 证据 ID：`{evidence_id}`\n\n"
        f"> 本判定基于实测数据校验失败或正确性证据缺失：不得据此宣称任何性能提升，"
        f"也不得宣称优化完成。请补齐证据后重新审计。"
    )


__all__ = [
    "PROTOCOL_SCHEMA",
    "EVIDENCE_SCHEMA",
    "canonical_json",
    "canonical_hash",
    "compute_protocol_hash",
    "derive_bootstrap_seed",
    "build_protocol",
    "audit_bundle",
    "extract_perf_claims",
    "extract_evidence_comments",
    "make_evidence_comment",
    "strip_hidden_blocks",
]