"""M01 标量 Value 的独立验收测试。

所有期望值来自解析计算或手算局部导数，不从被测 backward 生成。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engine.value import Value  # noqa: E402


class ValueTestCase(unittest.TestCase):
    def test_forward_expression_is_12_and_gradient_is_7(self) -> None:
        # y = x*x + x，x = 3：前向 9 + 3 = 12，dy/dx = 2x + 1 = 7。
        x = Value(3.0)
        y = x * x + x
        self.assertEqual(y.data, 12.0)
        self.assertEqual(x.grad, 0.0)
        y.backward()
        self.assertEqual(y.grad, 1.0)
        self.assertEqual(x.grad, 7.0)

    def test_shared_node_u_plus_u_keeps_both_paths(self) -> None:
        # u = x*x = 9，y = u+u = 18；dy/du = 2，du/dx = 6，dy/dx = 12。
        x = Value(3.0)
        u = x * x
        y = u + u
        self.assertEqual(u.data, 9.0)
        self.assertEqual(y.data, 18.0)
        y.backward()
        self.assertEqual(y.grad, 1.0)
        self.assertEqual(u.grad, 2.0)
        self.assertEqual(x.grad, 12.0)

    def test_constant_operands_and_reflected_operators(self) -> None:
        x = Value(2.0)
        y = 3 * x + 2
        self.assertEqual(y.data, 8.0)
        y.backward()
        self.assertEqual(x.grad, 3.0)

        x = Value(2.0)
        y = 4 + x * 2
        self.assertEqual(y.data, 8.0)
        y.backward()
        self.assertEqual(x.grad, 2.0)

    def test_negation(self) -> None:
        # y = -x + x*x，x = 2：前向 2，梯度 -1 + 2x = 3。
        x = Value(2.0)
        y = -x + x * x
        self.assertEqual(y.data, 2.0)
        y.backward()
        self.assertEqual(x.grad, 3.0)

    def test_repeated_backward_resets_output_and_accumulates_others(self) -> None:
        # y=(x*x)+x 含中间节点 t=x*x。第二次调用把 y.grad 置 1，
        # t.grad 从 1 累加到 2，x.grad 从 7 再加直接项 1 与 t 的 6*2，
        # 得到 7+1+12=20。这固定 micrograd 的重复 backward 语义。
        x = Value(3.0)
        y = x * x + x
        y.backward()
        self.assertEqual(x.grad, 7.0)
        y.backward()
        self.assertEqual(y.grad, 1.0)
        self.assertEqual(x.grad, 20.0)

    def test_repeated_backward_propagates_accumulated_intermediate_grad(self) -> None:
        # u=x*x, y=u+u：第一次 x.grad=12, u.grad=2；第二次 u.grad=2+2=4，
        # x.grad 再加 6*4，得到 12+24=36。这里固定 micrograd 的累加语义，
        # 防止把重复 backward 误实现为每次清零。
        x = Value(3.0)
        u = x * x
        y = u + u
        y.backward()
        self.assertEqual((x.grad, u.grad), (12.0, 2.0))
        y.backward()
        self.assertEqual(u.grad, 4.0)
        self.assertEqual(x.grad, 36.0)

    def test_diamond_with_distinct_equal_leaves(self) -> None:
        x, z = Value(3), Value(3)
        u = x * z
        y = (u + x) + 2 * u
        y.backward()
        self.assertEqual((u.grad, x.grad, z.grad), (3, 10, 9))

    def test_zero_scopes(self) -> None:
        x = Value(3)
        u = x * x
        y = u + u
        y.backward()
        x.zero_grad()
        self.assertEqual((x.grad, u.grad, y.grad), (0, 2, 1))
        y.zero_grad_graph()
        self.assertEqual((x.grad, u.grad, y.grad), (0, 0, 0))
        y.backward()
        self.assertEqual(x.grad, 12)

    def test_leaf_as_output(self) -> None:
        x = Value(1)
        (3 * x).backward()
        x.backward()
        self.assertEqual(x.grad, 1)

    def test_deep_chain(self) -> None:
        x = y = Value(2)
        for _ in range(3001):
            y = -y
        y.backward()
        self.assertEqual((y.data, x.grad), (-2, -1))

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(TypeError):
            Value("3")
        with self.assertRaises(TypeError):
            Value(True)
        with self.assertRaises(TypeError):
            _ = Value(1.0) + "2"
        with self.assertRaises(TypeError):
            _ = "2" + Value(1.0)
        with self.assertRaises(TypeError):
            _ = Value(1.0) * None


if __name__ == "__main__":
    unittest.main()
