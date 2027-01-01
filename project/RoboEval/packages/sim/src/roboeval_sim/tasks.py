"""M03：Reach 与 Push 的纯 Python 任务定义。

本模块不依赖仿真器、NumPy 或训练库，便于独立验证成功、超时与失败边界。
默认值与冻结的 ``xl_scene.py`` 几何（seed=42、固定底盘、第一臂）对应，
改动场景、种子、控制周期或物块尺寸时必须重新评估并更新版本文档。

状态机只有四个终态/运行态字符串：
    running / success / timeout / failed
每次 ``step`` 返回 ``StepOutcome``。进入终态后再调用 ``step`` 会抛出
``RuntimeError``；一个 judge 实例只对应一个回合。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

# 冻结的 v1 实验条件（与现有 xl_scene / xl_worker 的确定性脚本一致）。
SEED = 42
CONTROL_HZ = 20
MAX_CONTROL_STEPS = 61
HOLD_STEPS = 3

REACH_NAME = "roboeval-reach-v1"
PUSH_NAME = "roboeval-push-v1"

# Reach：seed=42 初始物块中心 (0.241, -0.055, 0.815) 的近侧面推动点。
# 目标 = 中心 + (0, -0.025, +0.016)，单位米。
REACH_TARGET = (0.241, -0.080, 0.831)
REACH_TOLERANCE_M = 0.010

# Push：至少沿 +Y 推动 30 mm；名义目标 60 mm 仅用于报告欧氏误差。
PUSH_NOMINAL_DISPLACEMENT_M = 0.060
PUSH_SUCCESS_DISPLACEMENT_M = 0.030
PUSH_CONTACT_MIN_N = 0.010
PUSH_MAX_ABS_Z_DEVIATION_M = 0.005

RUNNING = "running"
SUCCESS = "success"
TIMEOUT = "timeout"
FAILED = "failed"
_STATES = frozenset({RUNNING, SUCCESS, TIMEOUT, FAILED})


@dataclass(frozen=True)
class ReachSpec:
    """Reach v1 的冻结规格。"""

    name: str = REACH_NAME
    seed: int = SEED
    control_hz: int = CONTROL_HZ
    max_steps: int = MAX_CONTROL_STEPS
    hold_steps: int = HOLD_STEPS
    target: tuple[float, float, float] = REACH_TARGET
    tolerance_m: float = REACH_TOLERANCE_M

    def __post_init__(self) -> None:
        _validate_spec(
            self.name, self.seed, self.control_hz, self.max_steps, self.hold_steps
        )
        _vector3(self.target, "target")
        _positive_finite(self.tolerance_m, "tolerance_m")


@dataclass(frozen=True)
class PushSpec:
    """Push v1 的冻结规格。"""

    name: str = PUSH_NAME
    seed: int = SEED
    control_hz: int = CONTROL_HZ
    max_steps: int = MAX_CONTROL_STEPS
    hold_steps: int = HOLD_STEPS
    nominal_displacement_m: float = PUSH_NOMINAL_DISPLACEMENT_M
    success_displacement_m: float = PUSH_SUCCESS_DISPLACEMENT_M
    contact_min_n: float = PUSH_CONTACT_MIN_N
    max_abs_z_deviation_m: float = PUSH_MAX_ABS_Z_DEVIATION_M

    def __post_init__(self) -> None:
        _validate_spec(
            self.name, self.seed, self.control_hz, self.max_steps, self.hold_steps
        )
        for name in (
            "nominal_displacement_m",
            "success_displacement_m",
            "contact_min_n",
            "max_abs_z_deviation_m",
        ):
            _positive_finite(getattr(self, name), name)
        if self.success_displacement_m > self.nominal_displacement_m:
            raise ValueError("success_displacement_m 不得大于 nominal_displacement_m")


@dataclass(frozen=True)
class StepOutcome:
    """单步判定结果。"""

    status: str
    reason: str | None
    error_m: float | None
    hold: int
    reward: float

    @property
    def done(self) -> bool:
        return self.status != RUNNING


def _validate_spec(
    name: str, seed: int, control_hz: int, max_steps: int, hold_steps: int
) -> None:
    if not isinstance(name, str) or not name:
        raise ValueError("name 必须是非空字符串")
    for label, value in (
        ("seed", seed),
        ("control_hz", control_hz),
        ("max_steps", max_steps),
        ("hold_steps", hold_steps),
    ):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} 必须是整数")
    if seed < 0:
        raise ValueError("seed 必须非负")
    if control_hz <= 0 or max_steps <= 0 or hold_steps <= 0:
        raise ValueError("control_hz、max_steps 与 hold_steps 必须为正")
    if hold_steps > max_steps:
        raise ValueError("hold_steps 不得超过 max_steps")


def _positive_finite(value: Any, name: str) -> float:
    number = _finite_number(value, name)
    if number <= 0.0:
        raise ValueError(f"{name} 必须大于 0")
    return number


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} 必须是有限数值")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 必须是有限数值") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} 必须是有限数值")
    return number


def _vector3(value: Any, name: str) -> tuple[float, float, float]:
    if isinstance(value, (str, bytes)):
        raise ValueError(f"{name} 必须是长度为 3 的数值向量")
    try:
        items = tuple(value)
    except TypeError as exc:
        raise ValueError(f"{name} 必须是长度为 3 的数值向量") from exc
    if len(items) != 3:
        raise ValueError(f"{name} 必须是长度为 3 的数值向量")
    return (
        _finite_number(items[0], f"{name}[0]"),
        _finite_number(items[1], f"{name}[1]"),
        _finite_number(items[2], f"{name}[2]"),
    )


def _nonnegative_finite(value: Any, name: str) -> float:
    number = _finite_number(value, name)
    if number < 0.0:
        raise ValueError(f"{name} 必须是非负有限数值")
    return number


REACH_SPEC = ReachSpec()
PUSH_SPEC = PushSpec()


class ReachJudge:
    """Reach：末帧 TCP 三维欧氏距离连续 ``hold_steps`` 步不大于容差。"""

    def __init__(self, spec: ReachSpec = REACH_SPEC) -> None:
        if not isinstance(spec, ReachSpec):
            raise TypeError("spec 必须是 ReachSpec")
        self.spec = spec
        self.status = RUNNING
        self.reason: str | None = None
        self.steps = 0
        self.hold = 0
        self.final_error: float | None = None

    @property
    def done(self) -> bool:
        return self.status != RUNNING

    def _finish(
        self, status: str, reason: str, error_m: float | None, reward: float = 0.0
    ) -> StepOutcome:
        self.status = status
        self.reason = reason
        self.final_error = error_m
        return StepOutcome(status, reason, error_m, self.hold, reward)

    def step(self, state: Mapping[str, Any]) -> StepOutcome:
        """消费一个控制步后的状态；缺键、形状错误或非有限值记为 failed。"""
        if self.status != RUNNING:
            raise RuntimeError("Reach 回合已结束，不能继续 step")
        self.steps += 1
        try:
            tcp = _vector3(state["tcp1"], "tcp1")
        except (KeyError, TypeError, ValueError):
            self.hold = 0
            return self._finish(FAILED, "invalid_state", None)
        error = math.dist(tcp, self.spec.target)
        self.final_error = error
        if error <= self.spec.tolerance_m:
            self.hold += 1
        else:
            self.hold = 0
        if self.hold >= self.spec.hold_steps:
            return self._finish(SUCCESS, "reach_hold", error, 1.0)
        if self.steps >= self.spec.max_steps:
            return self._finish(TIMEOUT, "timeout", error)
        return StepOutcome(RUNNING, None, error, self.hold, 0.0)


class PushJudge:
    """Push：物块沿 +Y 位移、曾接触且未抬离，连续保持后成功。"""

    def __init__(
        self, initial_block: Sequence[float], spec: PushSpec = PUSH_SPEC
    ) -> None:
        if not isinstance(spec, PushSpec):
            raise TypeError("spec 必须是 PushSpec")
        self.spec = spec
        self.initial_block = _vector3(initial_block, "initial_block")
        self.goal = (
            self.initial_block[0],
            self.initial_block[1] + spec.nominal_displacement_m,
            self.initial_block[2],
        )
        self.status = RUNNING
        self.reason: str | None = None
        self.steps = 0
        self.hold = 0
        self.contact_seen = False
        self.final_error: float | None = None

    @property
    def done(self) -> bool:
        return self.status != RUNNING

    def _finish(
        self, status: str, reason: str, error_m: float | None, reward: float = 0.0
    ) -> StepOutcome:
        self.status = status
        self.reason = reason
        self.final_error = error_m
        return StepOutcome(status, reason, error_m, self.hold, reward)

    def step(self, state: Mapping[str, Any]) -> StepOutcome:
        """消费一个控制步后的状态；接触在超过阈值时锁存。"""
        if self.status != RUNNING:
            raise RuntimeError("Push 回合已结束，不能继续 step")
        self.steps += 1
        try:
            block = _vector3(state["block"], "block")
            contact = _nonnegative_finite(state["contact_N"], "contact_N")
        except (KeyError, TypeError, ValueError):
            self.hold = 0
            return self._finish(FAILED, "invalid_state", None)

        x0, y0, z0 = self.initial_block
        displacement_y = block[1] - y0
        deviation_z = block[2] - z0
        error = math.dist(block, self.goal)
        self.final_error = error

        if contact > self.spec.contact_min_n:
            self.contact_seen = True
        if abs(deviation_z) > self.spec.max_abs_z_deviation_m:
            self.hold = 0
            return self._finish(FAILED, "block_off_table", error)

        on_track = (
            displacement_y >= self.spec.success_displacement_m
            and self.contact_seen
        )
        if on_track:
            self.hold += 1
        else:
            self.hold = 0
        if self.hold >= self.spec.hold_steps:
            return self._finish(SUCCESS, "push_hold", error, 1.0)
        if self.steps >= self.spec.max_steps:
            return self._finish(TIMEOUT, "timeout", error)
        return StepOutcome(RUNNING, None, error, self.hold, 0.0)
