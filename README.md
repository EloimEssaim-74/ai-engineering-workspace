# micrograd · 从导数到字符生成

核心问题是同一组参数经过不同路径参与计算时，反传能否收齐所有梯度，并让一个小模型学会预测下一个字符？

[阶段与验收](docs/plan.md) · [当前交接](docs/handoff.md) · [协作约定](AGENTS.md)

当前进度：M01 工程 C 已通过（助手修复用户版本，见[验收记录](docs/m01.md)），含加、乘（含反向常量运算）与取负、重复操作数合并、共享节点逆拓扑反传和示例轨迹；用户独立实现与个人掌握尚未验收。B06 的 repo/micrograd_repo、src/micrograd_study 和 repo/NANOGPT 仍只读对照。迁入任何代码前先核实版本、许可证与署名。标量路径用于解释和验证，张量路径用于扩展训练，两者通过相同微型样例衔接。

## 复现（项目根，PowerShell 7）

```powershell
$py = "$env:APPDATA/uv/python/cpython-3.12.14-windows-x86_64-none/python.exe"
& $py -B -m unittest discover -s tests -v
& $py -B examples/trace.py
& $py -B tests/mutation_check.py
```

本机 `python` 当前是应用商店别名（退出码 9009）；2027-01-01 实测使用 uv 管理的 Python 3.12.14，只依赖标准库。`mutation_check.py` 退出码 0 表示测试抓住“每次反传全部清零”的错误实现，日志会显示预期失败。
