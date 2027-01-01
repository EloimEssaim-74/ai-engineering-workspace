from __future__ import annotations

from numbers import Real
from typing import Any


class Value:
    __slots__ = ("data", "grad", "_prev")

    def __init__(self, data: float) -> None:
        self.data = self._check_data(data)
        self.grad = 0.0
        self._prev: list[tuple[Value, float]] = []

    @staticmethod
    def _check_data(data: Any) -> float:
        """检查输入是否合法，并统一转换为浮点数。"""
        if isinstance(data, bool) or not isinstance(data, Real):
            raise TypeError("Value 的 data 必须是实数（整数或浮点数）")
        return float(data)

    @classmethod
    def _make(
        cls,
        data: float,
        parents: list[tuple[Value, float]],
    ) -> Value:
        """创建运算结果节点，记录父节点及对应的局部导数。"""
        out = object.__new__(cls)
        out.data = data
        out.grad = 0.0
        out._prev = parents
        return out

    @staticmethod
    def _coerce(other: Any) -> Value | None:
        """将合法的数值操作数转换为 Value。"""
        if isinstance(other, Value):
            return other

        if isinstance(other, bool) or not isinstance(other, Real):
            return None

        return Value(other)

    @staticmethod
    def _merge(
        parts: list[tuple[Value, float]],
    ) -> list[tuple[Value, float]]:
        """合并重复父节点，并累加对应的局部导数。"""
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
            Value._merge(
                [
                    (self, 1.0),
                    (operand, 1.0),
                ]
            ),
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
        return Value._make(
            -self.data,
            [(self, -1.0)],
        )

    @property
    def is_leaf(self) -> bool:
        """判断当前节点是否为叶子节点。"""
        return not self._prev

    def _topological_order(self) -> list[Value]:
        """使用迭代式 DFS 构建拓扑序列，避免递归深度限制。"""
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

            # 父节点处理完成后，再将当前节点加入拓扑序列
            stack.append((node, True))

            for parent, _ in reversed(node._prev):
                if id(parent) not in visited:
                    stack.append((parent, False))

        return order

    def backward(self) -> None:
        """仅重置输出。其他节点累积梯度，并把累积后的值传给父节点。"""
        self.grad = 1.0
        for node in reversed(self._topological_order()):
            for parent, coefficient in node._prev:
                parent.grad += coefficient * node.grad

    def zero_grad(self) -> None:
        """清空当前节点的梯度。"""
        self.grad = 0.0

    def zero_grad_graph(self) -> None:
        """清空当前节点及其所有上游节点的梯度。"""
        for node in self._topological_order():
            node.grad = 0.0

    def __repr__(self) -> str:
        return f"Value(data={self.data!r}, grad={self.grad!r})"
