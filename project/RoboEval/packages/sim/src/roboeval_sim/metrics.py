"""M03：逐回合记录与四项指标的纯 Python 聚合。

指标口径采用已批准的技术定向：动作变化量为相邻归一化动作差的 L2 范数
均值（不是均方根）。缺失回合只通过 ``missing_ids`` 显式列出，不补零，
也不混入有效回合的分母；聚合结果带覆盖率与完整性标志，避免误读。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

_STATUSES = frozenset({"success", "timeout", "failed"})


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} 必须是有限数值")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 必须是有限数值") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} 必须是有限数值")
    return number


def normalized_action_change(
    actions: Sequence[Sequence[float]],
    low: Sequence[float],
    high: Sequence[float],
) -> float | None:
    """计算一个回合的归一化动作变化量。

    ``actions`` 按时间排列，每个动作的维度与 ``low``/``high`` 相同；
    先按 ``2*(a-low)/(high-low)-1`` 归一化到 [-1, 1]，再取相邻动作差
    的 L2 范数并求算术平均。少于 2 个动作时没有动作差，返回 None
    （单步回合记为空，不当作 0）。
    """
    try:
        lo = tuple(_finite(value, "low") for value in low)
        hi = tuple(_finite(value, "high") for value in high)
    except TypeError as exc:
        raise ValueError("low/high 必须是有限数值序列") from exc
    if not lo or len(lo) != len(hi):
        raise ValueError("low 与 high 必须非空且等长")
    for lower, upper in zip(lo, hi):
        if upper <= lower:
            raise ValueError("每一个 high 都必须大于对应的 low")
    dimension = len(lo)

    normalized: list[tuple[float, ...]] = []
    for index, action in enumerate(actions):
        try:
            values = tuple(action)
        except TypeError as exc:
            raise ValueError(f"actions[{index}] 必须是数值序列") from exc
        if len(values) != dimension:
            raise ValueError(f"actions[{index}] 维度与 low/high 不一致")
        row: list[float] = []
        for j, raw in enumerate(values):
            value = _finite(raw, f"actions[{index}][{j}]")
            row.append(2.0 * (value - lo[j]) / (hi[j] - lo[j]) - 1.0)
        normalized.append(tuple(row))

    if len(normalized) < 2:
        return None
    norms = [
        math.dist(previous, current)
        for previous, current in zip(normalized, normalized[1:])
    ]
    return math.fsum(norms) / len(norms)


@dataclass(frozen=True)
class EpisodeRecord:
    """一个已记录回合的最小指标输入。

    ``return_value`` 为该回合未折扣奖励和；``final_error_m`` 与
    ``action_change`` 允许为 None（例如被平台标为待核实或单步无动作差），
    对应指标会报告有效回合数，绝不填零。
    """

    status: str
    return_value: float
    final_error_m: float | None
    action_change: float | None = None

    def __post_init__(self) -> None:
        if self.status not in _STATUSES:
            raise ValueError(f"未知回合状态：{self.status!r}")
        _finite(self.return_value, "return_value")
        if self.final_error_m is not None:
            error = _finite(self.final_error_m, "final_error_m")
            if error < 0.0:
                raise ValueError("final_error_m 不得为负")
        if self.action_change is not None:
            change = _finite(self.action_change, "action_change")
            if change < 0.0:
                raise ValueError("action_change 不得为负")


def aggregate_episodes(
    records: Iterable[EpisodeRecord], *, missing_ids: Sequence[str] = ()
) -> dict[str, Any]:
    """聚合四项指标并显式报告缺失回合。

    返回字典字段：
        recorded_episodes / missing_episode_ids / planned_episodes / complete
        successes / success_rate（已记录回合中成功占比）
        mean_return（已记录回合的未折扣奖励和均值）
        final_error_valid_episodes / mean_final_error_m
        action_change_valid_episodes / mean_action_change
    已记录回合数为 0 时，均值与成功率返回 None。
    """
    items = tuple(records)
    for record in items:
        if not isinstance(record, EpisodeRecord):
            raise TypeError("records 必须全部是 EpisodeRecord")
    missing = tuple(missing_ids)
    if any(not isinstance(item, str) or not item for item in missing):
        raise ValueError("missing_ids 必须全部是非空字符串")
    if len(set(missing)) != len(missing):
        raise ValueError("missing_ids 不得重复")

    count = len(items)
    successes = sum(record.status == "success" for record in items)
    errors = [
        float(record.final_error_m)
        for record in items
        if record.final_error_m is not None
    ]
    changes = [
        float(record.action_change)
        for record in items
        if record.action_change is not None
    ]
    planned = count + len(missing)
    return {
        "recorded_episodes": count,
        "missing_episode_ids": list(missing),
        "planned_episodes": planned,
        "complete": not missing,
        "successes": successes,
        "success_rate": successes / count if count else None,
        "mean_return": (
            math.fsum(float(record.return_value) for record in items) / count
            if count
            else None
        ),
        "final_error_valid_episodes": len(errors),
        "mean_final_error_m": (
            math.fsum(errors) / len(errors) if errors else None
        ),
        "action_change_valid_episodes": len(changes),
        "mean_action_change": (
            math.fsum(changes) / len(changes) if changes else None
        ),
    }
