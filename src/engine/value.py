"""标量值、局部导数与逆拓扑反向传播。

本模块只依赖 Python 标准库。图在构造时按父节点去重合并局部导数，
因此 x * x 与 u + u 这类重复操作数不会丢失贡献。

``backward`` 对齐 micrograd 的重复反向语义：每次调用先把输出节点
的梯度重置为 1.0，其余节点的梯度保留并继续累加。反向传播不是幂等的；
需要独立的一次求导时，请使用新的计算图，或在调用前显式清理梯度。
"""

from __future__ import annotations

from numbers import Real
from typing import Any


class Value:
    """一个标量计算图节点。

    属性：
        data: 前向标量值，以 float 保存。
        grad: 累积的标量梯度，初始为 0.0。

    内部属性 ``_prev`` 保存 ``(父节点, 局部偏导系数)`` 列表。同一父节点
    在一个节点中只出现一次，重复操作数的贡献已经合并。
    """

    __slots__ = ("data", "grad", "_prev")

    def __init__(self, data: float) -> None:
        self.data = self._check_data(data)
        self.grad = 0.0
        self._prev: list[tuple[Value, float]] = []

    @staticmethod
    def _check_data(data: Any) -> float:
        if isinstance(data, bool) or not isinstance(data, Real):
            raise TypeError("Value 的 data 必须是实数（整数或浮点数）")
        return float(data)

    @classmethod
    def _make(
        cls, data: float, parents: list[tuple[Value, float]]
    ) -> Value:
        out = object.__new__(cls)
        out.data = data
        out.grad = 0.0
        out._prev = parents
        return out

    @staticmethod
    def _coerce(other: Any) -> Value | None:
        if isinstance(other, Value):
            return other
        if isinstance(other, bool) or not isinstance(other, Real):
            return None
        return Value(other)

    @staticmethod
    def _merge(
        parts: list[tuple[Value, float]],
    ) -> list[tuple[Value, float]]:
        """按父节点合并局部导数，保留首次出现的顺序。"""
        order: list[int] = []
        merged: dict[int, tuple[Value, float]] = {}
        for parent, coefficient in parts:
            key = id(parent)
            if key in merged:
                node, previous = merged[key]
                merged[key] = (node, previous + coefficient)
            else:
                order.append(key)
                merged[key] = (parent, coefficient)
        return [merged[key] for key in order]

    def __add__(self, other: Any) -> Value:
        operand = self._coerce(other)
        if operand is None:
            return NotImplemented
        return Value._make(
            self.data + operand.data,
            Value._merge([(self, 1.0), (operand, 1.0)]),
        )

    def __radd__(self, other: Any) -> Value:
        return self.__add__(other)

    def __mul__(self, other: Any) -> Value:
        operand = self._coerce(other)
        if operand is None:
            return NotImplemented
        return Value._make(
            self.data * operand.data,
            Value._merge(
                [
                    (self, operand.data),
                    (operand, self.data),
                ]
            ),
        )

    def __rmul__(self, other: Any) -> Value:
        return self.__mul__(other)

    def __neg__(self) -> Value:
        return Value._make(-self.data, [(self, -1.0)])

    def _topological_order(self) -> list[Value]:
        """返回父节点在前、本节点在后的后序遍历结果，不递归。"""
        order: list[Value] = []
        visited: set[int] = set()
        stack: list[tuple[Value, bool]] = [(self, False)]
        while stack:
            node, expanded = stack.pop()
            if expanded:
                order.append(node)
                continue
            key = id(node)
            if key in visited:
                continue
            visited.add(key)
            stack.append((node, True))
            for parent, _ in reversed(node._prev):
                if id(parent) not in visited:
                    stack.append((parent, False))
        return order

    def backward(self) -> None:
        """对当前输出做一次反向传播，重复调用会在非输出节点继续累加。"""
        order = self._topological_order()
        self.grad = 1.0
        for node in reversed(order):
            for parent, coefficient in node._prev:
                parent.grad += coefficient * node.grad

    def __repr__(self) -> str:
        return f"Value(data={self.data!r}, grad={self.grad!r})"
