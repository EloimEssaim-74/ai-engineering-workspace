"""打印共享计算图的手算轨迹与两次 backward 的梯度。

运行：``python examples/trace.py``（在项目根目录执行）。
本输出是助手示范，不代表用户独立实现或已掌握。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engine.value import Value  # noqa: E402


def show(title: str, nodes: list[tuple[str, Value]]) -> None:
    print(title)
    for name, node in nodes:
        print(f"  {name}: data={node.data:.1f}, grad={node.grad:.1f}")


def main() -> None:
    print("一、重复操作数：y = x*x + x")
    print("手算 x=3：x*x=9，y=9+3=12；dy/dx = 2x + 1 = 7。")
    x = Value(3.0)
    u = x * x
    y = u + x
    show("前向（尚未反传）：", [("x", x), ("u", u), ("y", y)])
    y.backward()
    show("第一次 backward：", [("x", x), ("u", u), ("y", y)])
    print("第二次 backward（输出梯度重置，中间节点与叶节点梯度继续累加）：")
    y.backward()
    show("第二次 backward 后：", [("x", x), ("u", u), ("y", y)])
    print("说明：中间节点 (x*x).grad 也从 1 累加到 2，所以 x.grad = 7+1+6*2 = 20。")
    print()

    print("二、共享节点：u = x*x，y = u + u")
    print("手算 x=3：u=9，y=18；dy/du=2，du/dx=2x=6，dy/dx=2*6=12。")
    x = Value(3.0)
    u = x * x
    y = u + u
    show("前向（尚未反传）：", [("x", x), ("u", u), ("y", y)])
    y.backward()
    show("第一次 backward：", [("x", x), ("u", u), ("y", y)])
    print("第二次 backward：u.grad 2 -> 4；x.grad 从 12 增至 12+6*4=36。")
    y.backward()
    show("第二次 backward 后：", [("x", x), ("u", u), ("y", y)])


if __name__ == "__main__":
    main()
