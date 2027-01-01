# 当前交接

2027-01-01 · M01 标量自动微分（**助手示范**，不是用户独立实现）。

- 代码：`src/engine/value.py`、`src/engine/__init__.py`。`Value` 支持 `+`、`*`（含 `2+x`、`3*x` 反向运算）与一元负号；`_prev` 按父节点去重并在构造时合并局部导数。`backward()` 迭代 DFS 逆拓扑，每次把输出 `grad` 重置为 1.0，其余节点梯度保留累加，对齐 micrograd 的重复反传语义。
- 手算不变量：`x=3` 时 `x*x+x` 前向 12、`x.grad=7`；`u=x*x; u+u` 前向 18、`u.grad=2, x.grad=12`。重复 `backward()`：前者 `x.grad` 7 → 20（中间节点 `(x*x).grad` 1 → 2），后者 `u.grad` 2 → 4、`x.grad` 12 → 36；反传不是幂等的，应使用新图或先显式清理梯度。
- 测试：`tests/test_value.py` 共 7 项，只用解析值/手算局部导数，不引用被测反传生成期望；覆盖重复操作数、共享节点、常量反向运算、取负、非法输入与重复反传语义。`tests/mutation_check.py` 临时把 `backward` 替换为“整图清零”错误实现，确认 2 个重复反传用例失败（脚本退出码 0 表示变异体被抓）。
- 实测证据：首轮 `results/m01-20270101-173913/unittest.log` 失败 1 项——期望曾误写为 14，发现中间节点梯度也按 micrograd 累加后修正为 20；最终 `results/m01-20270101-174011/unittest.log` 7/7 通过（退出码 0），`trace.log` 与 `mutation_check.log` 已留；trace 退出码 0。解释器为 uv 管理的 Python 3.12.14（`%APPDATA%\uv\python\cpython-3.12.14-windows-x86_64-none\python.exe`），仅标准库；本机 `python` 是应用商店别名（退出码 9009），本机沙箱拒绝写入项目 `results/` 与 Git index，已用受控提权执行并在交接留证。
- 验证命令（项目根）：`python -m unittest discover -s tests -v`；`python examples/trace.py`；`python tests/mutation_check.py`。
- 阻塞与未知：助手示范与测试已通过；用户独立实现、讲解验收和个人掌握均未验证，不得记为已完成。M01 计划的解析值/有限差分等后续阶段尚未开始。分支 `feat/m01-autodiff`，基线提交 `7a5f71c`（M00 既有目录与规则），本阶段实现与证据另行本地提交。
- 下一步：请用户按 `src/engine/AGENTS.md` 独立重写或改写共享图与重复操作数处理并解释重复 `backward`；随后 M02 独立中心差分 gradcheck，阈值与计划一致，待开始。B06 旧仓库仍只读对照。
