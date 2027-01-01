# micrograd · 从导数到字符生成

核心问题是同一组参数经过不同路径参与计算时，反传能否收齐所有梯度，并让一个小模型学会预测下一个字符？

[阶段与验收](docs/plan.md) · [当前交接](docs/handoff.md) · [协作约定](AGENTS.md)

当前是目录占位。B06 的 repo/micrograd_repo、src/micrograd_study 和 repo/NANOGPT 供只读对照。后续迁入任何代码前先核实版本、许可证与署名。标量路径用于解释和验证，张量路径用于扩展训练，两者通过相同微型样例衔接。
