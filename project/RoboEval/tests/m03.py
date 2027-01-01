"""M03：Reach / Push 判定与指标聚合的边界测试。

运行（项目根，项目 .venv 的 Python 3.12）：
    .venv\\Scripts\\python.exe -u tests\\m03.py
    .venv\\Scripts\\python.exe -u tests\\m03.py --sim

纯定义测试只用标准库；``--sim`` 另启 CPU 仿真，用同一 seed=42 脚本轨迹
验证两个 judge，并把逐控制步事件与摘要写到 artifacts/m03-*。
"""

from __future__ import annotations

import json
import math
import sys
import time
import unittest
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "sim" / "src"))

from roboeval_sim.metrics import (  # noqa: E402
    EpisodeRecord,
    aggregate_episodes,
    normalized_action_change,
)
from roboeval_sim.tasks import (  # noqa: E402
    CONTROL_HZ,
    FAILED,
    HOLD_STEPS,
    MAX_CONTROL_STEPS,
    PUSH_CONTACT_MIN_N,
    PUSH_NAME,
    PUSH_NOMINAL_DISPLACEMENT_M,
    PUSH_SPEC,
    PUSH_SUCCESS_DISPLACEMENT_M,
    REACH_NAME,
    REACH_SPEC,
    REACH_TARGET,
    REACH_TOLERANCE_M,
    RUNNING,
    SEED,
    SUCCESS,
    TIMEOUT,
    PushJudge,
    PushSpec,
    ReachJudge,
    ReachSpec,
)

BOUNDARY_TARGET = (0.0, 0.0, 0.0)


def reach_state(distance: float, axis: int = 0) -> dict[str, tuple[float, ...]]:
    tcp = [0.0, 0.0, 0.0]
    tcp[axis] = distance
    return {"tcp1": tuple(tcp)}


def boundary_reach_spec(**overrides: object) -> ReachSpec:
    values: dict[str, object] = {
        "target": BOUNDARY_TARGET,
        "tolerance_m": 0.5,
        "hold_steps": 3,
        "max_steps": 5,
    }
    values.update(overrides)
    return ReachSpec(**values)  # type: ignore[arg-type]


INITIAL_BLOCK = (0.241, -0.055, 0.815)


def push_state(
    dy: float = 0.0,
    *,
    dz: float = 0.0,
    dx: float = 0.0,
    contact: float = 0.02,
) -> dict[str, object]:
    x0, y0, z0 = INITIAL_BLOCK
    return {
        "block": (x0 + dx, y0 + dy, z0 + dz),
        "contact_N": contact,
    }


class ReachJudgeBoundaryTests(unittest.TestCase):
    def test_frozen_default_spec(self) -> None:
        self.assertEqual(REACH_SPEC.name, REACH_NAME)
        self.assertEqual(REACH_SPEC.seed, SEED)
        self.assertEqual(REACH_SPEC.control_hz, CONTROL_HZ)
        self.assertEqual(REACH_SPEC.control_hz, 20)
        self.assertEqual(REACH_SPEC.max_steps, MAX_CONTROL_STEPS)
        self.assertEqual(REACH_SPEC.max_steps, 61)
        self.assertEqual(REACH_SPEC.hold_steps, HOLD_STEPS)
        self.assertEqual(REACH_SPEC.hold_steps, 3)
        self.assertEqual(REACH_SPEC.target, REACH_TARGET)
        self.assertEqual(REACH_TARGET, (0.241, -0.080, 0.831))
        self.assertEqual(REACH_SPEC.tolerance_m, REACH_TOLERANCE_M)
        self.assertEqual(REACH_TOLERANCE_M, 0.010)

    def test_exact_tolerance_succeeds_only_after_three_steps(self) -> None:
        judge = ReachJudge(boundary_reach_spec())
        outcomes = [judge.step(reach_state(0.5)) for _ in range(3)]
        self.assertEqual(
            [item.status for item in outcomes], [RUNNING, RUNNING, SUCCESS]
        )
        self.assertEqual([item.hold for item in outcomes], [1, 2, 3])
        self.assertEqual([item.reward for item in outcomes], [0.0, 0.0, 1.0])
        self.assertEqual(outcomes[-1].reason, "reach_hold")
        self.assertAlmostEqual(outcomes[-1].error_m or -1.0, 0.5)
        self.assertEqual(judge.steps, 3)
        self.assertTrue(judge.done)
        with self.assertRaises(RuntimeError):
            judge.step(reach_state(0.0))

    def test_just_outside_tolerance_resets_hold_and_times_out(self) -> None:
        judge = ReachJudge(boundary_reach_spec())
        outside = math.nextafter(0.5, math.inf)
        sequence = [0.5, 0.5, outside, 0.5, 0.5]
        outcomes = [judge.step(reach_state(value)) for value in sequence]
        self.assertEqual(
            [item.hold for item in outcomes], [1, 2, 0, 1, 2]
        )
        self.assertEqual([item.status for item in outcomes][:-1], [RUNNING] * 4)
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertEqual(outcomes[-1].reason, "timeout")
        self.assertEqual(outcomes[-1].reward, 0.0)
        self.assertEqual(judge.steps, 5)

    def test_success_on_last_allowed_step_takes_precedence(self) -> None:
        judge = ReachJudge(boundary_reach_spec(max_steps=3))
        outcomes = [judge.step(reach_state(0.0)) for _ in range(3)]
        self.assertEqual(outcomes[-1].status, SUCCESS)
        self.assertEqual(outcomes[-1].reason, "reach_hold")
        self.assertEqual(outcomes[-1].reward, 1.0)

    def test_default_spec_times_out_at_control_step_61(self) -> None:
        judge = ReachJudge()
        outside = (
            REACH_TARGET[0] + 0.2,
            REACH_TARGET[1],
            REACH_TARGET[2],
        )
        outcomes = [
            judge.step({"tcp1": outside}) for _ in range(61)
        ]
        self.assertTrue(all(item.status == RUNNING for item in outcomes[:-1]))
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertEqual(outcomes[-1].reason, "timeout")
        self.assertEqual(judge.steps, 61)
        self.assertEqual(judge.hold, 0)
        self.assertAlmostEqual(judge.final_error or -1.0, 0.2, places=7)

    def test_invalid_states_fail_without_finite_error(self) -> None:
        bad_states = [
            {},
            {"tcp1": (0.0, 0.0)},
            {"tcp1": (float("nan"), 0.0, 0.0)},
            {"tcp1": ("x", 0.0, 0.0)},
        ]
        for state in bad_states:
            with self.subTest(state=state):
                judge = ReachJudge()
                outcome = judge.step(state)
                self.assertEqual(outcome.status, FAILED)
                self.assertEqual(outcome.reason, "invalid_state")
                self.assertIsNone(outcome.error_m)
                self.assertIsNone(judge.final_error)
                self.assertEqual(outcome.reward, 0.0)
                with self.assertRaises(RuntimeError):
                    judge.step(reach_state(0.0))


class PushJudgeBoundaryTests(unittest.TestCase):
    def test_frozen_default_spec(self) -> None:
        self.assertEqual(PUSH_SPEC.name, PUSH_NAME)
        self.assertEqual(PUSH_SPEC.seed, 42)
        self.assertEqual(PUSH_SPEC.control_hz, 20)
        self.assertEqual(PUSH_SPEC.max_steps, 61)
        self.assertEqual(PUSH_SPEC.hold_steps, 3)
        self.assertEqual(PUSH_NOMINAL_DISPLACEMENT_M, 0.060)
        self.assertEqual(PUSH_SUCCESS_DISPLACEMENT_M, 0.030)
        self.assertEqual(PUSH_SPEC.contact_min_n, PUSH_CONTACT_MIN_N)
        self.assertEqual(PUSH_CONTACT_MIN_N, 0.010)
        self.assertEqual(PUSH_SPEC.max_abs_z_deviation_m, 0.005)

    def test_30mm_with_contact_succeeds_after_three_steps(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        outcomes = [judge.step(push_state(0.030)) for _ in range(3)]
        self.assertEqual(
            [item.status for item in outcomes], [RUNNING, RUNNING, SUCCESS]
        )
        self.assertEqual([item.hold for item in outcomes], [1, 2, 3])
        self.assertEqual([item.reward for item in outcomes], [0.0, 0.0, 1.0])
        self.assertEqual(outcomes[-1].reason, "push_hold")
        # 名义目标 +0.060，末帧位移 0.030，所以欧氏误差为 0.030。
        self.assertAlmostEqual(outcomes[-1].error_m or -1.0, 0.030)
        self.assertTrue(judge.contact_seen)
        self.assertTrue(judge.done)
        with self.assertRaises(RuntimeError):
            judge.step(push_state(0.030))

    def test_below_30mm_times_out(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        outcomes = [judge.step(push_state(0.029999)) for _ in range(5)]
        self.assertTrue(all(item.status == RUNNING for item in outcomes[:-1]))
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertEqual(outcomes[-1].reason, "timeout")
        self.assertEqual(judge.hold, 0)
        self.assertTrue(judge.contact_seen)
        self.assertAlmostEqual(judge.final_error or -1.0, 0.030001)

    def test_displacement_without_contact_times_out(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        outcomes = [judge.step(push_state(0.060, contact=0.0)) for _ in range(5)]
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertFalse(judge.contact_seen)
        self.assertEqual(judge.hold, 0)

    def test_contact_without_displacement_times_out(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        outcomes = [judge.step(push_state(0.0, contact=0.05)) for _ in range(5)]
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertTrue(judge.contact_seen)
        self.assertEqual(judge.hold, 0)

    def test_contact_threshold_is_strict(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        outcomes = [judge.step(push_state(0.060, contact=0.010)) for _ in range(5)]
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertFalse(judge.contact_seen)

    def test_contact_is_latched_after_first_crossing(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        first = judge.step(
            push_state(0.0, contact=math.nextafter(0.010, math.inf))
        )
        self.assertEqual(first.status, RUNNING)
        self.assertEqual(first.hold, 0)
        self.assertTrue(judge.contact_seen)
        outcomes = [
            judge.step(push_state(0.030, contact=0.0)) for _ in range(3)
        ]
        self.assertEqual(
            [item.status for item in outcomes], [RUNNING, RUNNING, SUCCESS]
        )
        self.assertEqual([item.hold for item in outcomes], [1, 2, 3])
        self.assertEqual(judge.steps, 4)

    def test_lift_off_table_fails_in_either_z_direction(self) -> None:
        for dz in (0.006, -0.006):
            with self.subTest(dz=dz):
                judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
                outcome = judge.step(push_state(0.030, dz=dz, contact=0.05))
                self.assertEqual(outcome.status, FAILED)
                self.assertEqual(outcome.reason, "block_off_table")
                self.assertEqual(outcome.reward, 0.0)
                self.assertTrue(judge.done)
                with self.assertRaises(RuntimeError):
                    judge.step(push_state(0.030, contact=0.05))

    def test_exact_table_deviation_boundary_is_allowed(self) -> None:
        # 用 z0=0.0 使 0.005-0.0 精确等于阈值常量，验证比较符为 <=。
        judge = PushJudge((0.0, 0.0, 0.0), PushSpec(max_steps=5))
        outcomes = [
            judge.step(
                {"block": (0.0, 0.030, 0.005), "contact_N": 0.02}
            )
            for _ in range(3)
        ]
        self.assertEqual(outcomes[-1].status, SUCCESS)
        self.assertEqual(outcomes[-1].reason, "push_hold")

    def test_hold_resets_when_displacement_dips(self) -> None:
        judge = PushJudge(INITIAL_BLOCK, PushSpec(max_steps=5))
        displacements = [0.030, 0.030, 0.029999, 0.030, 0.030]
        outcomes = [judge.step(push_state(dy)) for dy in displacements]
        self.assertEqual(
            [item.hold for item in outcomes], [1, 2, 0, 1, 2]
        )
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertEqual(outcomes[-1].reason, "timeout")

    def test_default_spec_timeout_and_nominal_error(self) -> None:
        judge = PushJudge(INITIAL_BLOCK)
        outcomes = [judge.step(push_state(0.030)) for _ in range(3)]
        self.assertEqual(outcomes[-1].status, SUCCESS)
        self.assertAlmostEqual(judge.final_error or -1.0, 0.030)

        judge = PushJudge(INITIAL_BLOCK)
        outcomes = [judge.step(push_state(0.0, contact=0.02)) for _ in range(61)]
        self.assertTrue(all(item.status == RUNNING for item in outcomes[:-1]))
        self.assertEqual(outcomes[-1].status, TIMEOUT)
        self.assertEqual(judge.steps, 61)

    def test_invalid_initial_block_and_invalid_states(self) -> None:
        for bad in ((float("nan"), 0.0, 0.0), (0.0, 0.0), "abc"):
            with self.subTest(initial=bad):
                with self.assertRaises(ValueError):
                    PushJudge(bad)  # type: ignore[arg-type]

        bad_states: list[dict[str, object]] = [
            {"contact_N": 0.02},
            {"block": (0.0, 0.0, 0.0), "contact_N": -0.001},
            {"block": (0.0, 0.0, 0.0), "contact_N": float("nan")},
            {"block": (0.0, float("inf"), 0.0), "contact_N": 0.02},
        ]
        for state in bad_states:
            with self.subTest(state=state):
                judge = PushJudge(INITIAL_BLOCK)
                outcome = judge.step(state)
                self.assertEqual(outcome.status, FAILED)
                self.assertEqual(outcome.reason, "invalid_state")
                self.assertIsNone(outcome.error_m)
                self.assertEqual(outcome.reward, 0.0)
                with self.assertRaises(RuntimeError):
                    judge.step(push_state(0.030))


class MetricsTests(unittest.TestCase):
    def test_normalized_action_change_is_mean_of_adjacent_l2_norms(self) -> None:
        low = (0.0, 0.0)
        high = (10.0, 10.0)
        actions = [(0.0, 0.0), (5.0, 0.0), (10.0, 10.0)]
        # 归一化后为 (-1,-1) -> (0,-1) -> (1,1)；
        # 相邻差范数 1 与 sqrt(1^2+2^2)=sqrt(5)，取算术平均。
        result = normalized_action_change(actions, low, high)
        expected = (1.0 + math.sqrt(5.0)) / 2.0
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result or -1.0, expected, places=12)

    def test_single_step_action_change_is_none_not_zero(self) -> None:
        self.assertIsNone(
            normalized_action_change([(0.0, 0.5)], (0.0, 0.0), (1.0, 1.0))
        )
        self.assertIsNone(
            normalized_action_change([], (0.0, 0.0), (1.0, 1.0))
        )

    def test_action_change_rejects_bad_bounds_and_actions(self) -> None:
        with self.assertRaises(ValueError):
            normalized_action_change([(0.0,)], (0.0,), (0.0,))
        with self.assertRaises(ValueError):
            normalized_action_change([(0.0, 0.0)], (0.0,), (1.0, 1.0))
        with self.assertRaises(ValueError):
            normalized_action_change([(0.0,), (1.0, 2.0)], (0.0,), (1.0,))
        with self.assertRaises(ValueError):
            normalized_action_change([(0.0,), (float("nan"),)], (0.0,), (1.0,))

    def test_aggregate_reports_missing_and_valid_sample_counts(self) -> None:
        records = [
            EpisodeRecord("success", 1.0, 0.02, 0.5),
            EpisodeRecord("timeout", 0.0, 0.10, 1.0),
            EpisodeRecord("failed", 0.0, None, None),
        ]
        summary = aggregate_episodes(records, missing_ids=("ep-03", "ep-04"))
        self.assertEqual(summary["recorded_episodes"], 3)
        self.assertEqual(summary["missing_episode_ids"], ["ep-03", "ep-04"])
        self.assertEqual(summary["planned_episodes"], 5)
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["successes"], 1)
        self.assertAlmostEqual(summary["success_rate"], 1.0 / 3.0)
        self.assertAlmostEqual(summary["mean_return"], 1.0 / 3.0)
        self.assertEqual(summary["final_error_valid_episodes"], 2)
        self.assertAlmostEqual(summary["mean_final_error_m"], 0.06)
        self.assertEqual(summary["action_change_valid_episodes"], 2)
        self.assertAlmostEqual(summary["mean_action_change"], 0.75)

    def test_empty_records_return_none_metrics(self) -> None:
        summary = aggregate_episodes([], missing_ids=("ep-01",))
        self.assertEqual(summary["recorded_episodes"], 0)
        self.assertEqual(summary["planned_episodes"], 1)
        self.assertFalse(summary["complete"])
        self.assertIsNone(summary["success_rate"])
        self.assertIsNone(summary["mean_return"])
        self.assertIsNone(summary["mean_final_error_m"])
        self.assertIsNone(summary["mean_action_change"])
        self.assertEqual(summary["final_error_valid_episodes"], 0)
        self.assertEqual(summary["action_change_valid_episodes"], 0)
        self.assertEqual(summary["missing_episode_ids"], ["ep-01"])

    def test_complete_without_missing_and_rejects_invalid_inputs(self) -> None:
        summary = aggregate_episodes(
            [EpisodeRecord("success", 1.0, 0.01, 0.2)]
        )
        self.assertTrue(summary["complete"])
        self.assertEqual(summary["missing_episode_ids"], [])
        self.assertAlmostEqual(summary["success_rate"], 1.0)
        with self.assertRaises(ValueError):
            aggregate_episodes([], missing_ids=("dup", "dup"))
        with self.assertRaises(ValueError):
            EpisodeRecord("unknown", 0.0, None)
        with self.assertRaises(ValueError):
            EpisodeRecord("success", float("nan"), 0.0)
        with self.assertRaises(ValueError):
            EpisodeRecord("success", 0.0, -0.1)
        with self.assertRaises(TypeError):
            aggregate_episodes([("success", 1.0, 0.0, 0.0)])  # type: ignore[list-item]


def run_simulation() -> int:
    from roboeval_sim.xl_scene import HOME, create

    out = ROOT / "artifacts" / time.strftime("m03-%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=False)
    env = create()
    try:
        env.reset(seed=SEED)
        initial = tuple(float(value) for value in env.state()["block"])
        reach = ReachJudge()
        push = PushJudge(initial)
        rows: list[dict[str, object]] = []
        reach_rewards: list[float] = []
        push_rewards: list[float] = []
        for index in range(MAX_CONTROL_STEPS):
            target = HOME[:6].copy()
            target[0] = -0.005 * index
            state = env.single_arm_step(target)
            observation = {
                "tcp1": [float(value) for value in state["tcp1"]],
                "block": [float(value) for value in state["block"]],
                "contact_N": float(env.contact()),
            }
            reach_outcome = None if reach.done else reach.step(observation)
            push_outcome = None if push.done else push.step(observation)
            if reach_outcome is not None:
                reach_rewards.append(reach_outcome.reward)
            if push_outcome is not None:
                push_rewards.append(push_outcome.reward)
            rows.append(
                {
                    "control_step": index + 1,
                    "tcp1": observation["tcp1"],
                    "block": observation["block"],
                    "contact_N": observation["contact_N"],
                    "reach": (
                        asdict(reach_outcome)
                        if reach_outcome is not None
                        else None
                    ),
                    "push": (
                        asdict(push_outcome)
                        if push_outcome is not None
                        else None
                    ),
                }
            )
    finally:
        env.close()

    events_path = out / "events.jsonl"
    with events_path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = {
        "task": "M03 judge validation with frozen seed-42 scripted trajectory",
        "sim_backend": "cpu",
        "render_backend": "cpu",
        "seed": SEED,
        "control_hz": CONTROL_HZ,
        "max_control_steps": MAX_CONTROL_STEPS,
        "initial_block": list(initial),
        "reach": {
            "spec": asdict(REACH_SPEC),
            "status": reach.status,
            "reason": reach.reason,
            "steps": reach.steps,
            "hold": reach.hold,
            "reward_sum": math.fsum(reach_rewards),
            "final_error_m": reach.final_error,
        },
        "push": {
            "spec": asdict(PUSH_SPEC),
            "status": push.status,
            "reason": push.reason,
            "steps": push.steps,
            "hold": push.hold,
            "contact_seen": push.contact_seen,
            "reward_sum": math.fsum(push_rewards),
            "final_error_m": push.final_error,
        },
    }
    summary_path = out / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"M03_SIM_DIR={out}")
    print(
        f"REACH status={reach.status} steps={reach.steps} "
        f"reason={reach.reason} final_error_m={reach.final_error}"
    )
    print(
        f"PUSH status={push.status} steps={push.steps} "
        f"reason={push.reason} contact_seen={push.contact_seen} "
        f"final_error_m={push.final_error}"
    )
    ok = (
        reach.status == SUCCESS
        and push.status == SUCCESS
        and reach.steps == 30
        and push.steps == 43
    )
    if not ok:
        print("M03_SIM_UNEXPECTED: 期望 reach/success@30 与 push/success@43")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--sim" in sys.argv[1:]:
        raise SystemExit(run_simulation())
    unittest.main(verbosity=2)
