"""隔离验证测试能抓住「每次 backward 全部清零」的错误实现。

本脚本不是正常实现的一部分：它在当前进程内临时替换 Value.backward，
跑 tests/test_value.py，期望测试套件失败。退出码 0 表示变异体被抓住。
"""

from __future__ import annotations

import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from engine.value import Value  # noqa: E402
import test_value  # noqa: E402


def overwrite_all_backward(self: Value) -> None:
    """错误实现：每次反传把整张图的梯度全部清零再算。"""
    order = self._topological_order()
    for node in order:
        node.grad = 0.0
    self.grad = 1.0
    for node in reversed(order):
        for parent, coefficient in node._prev:
            parent.grad += coefficient * node.grad


def run_suite() -> unittest.TestResult:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_value.ValueTestCase)
    return unittest.TextTestRunner(verbosity=2).run(suite)


def main() -> int:
    if not run_suite().wasSuccessful():
        print("BASELINE_FAILED")
        return 1
    with patch.object(Value, "backward", overwrite_all_backward):
        result = run_suite()
    failed = {test.id().split(".")[-1] for test, _ in result.failures}
    required = {
        "test_repeated_backward_resets_output_and_accumulates_others",
        "test_repeated_backward_propagates_accumulated_intermediate_grad",
    }
    if result.errors or failed != required:
        print("UNEXPECTED_MUTATION_RESULT", failed)
        return 1
    print("MUTANT_CAUGHT", sorted(failed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
