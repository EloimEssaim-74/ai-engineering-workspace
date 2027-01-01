# 2027-01-01 总控首次交接
四仓按编号迁入，原 micrograd、Enterprise-Agent-RAG、engine/distributed-backend、engine/fullstack-db 旧路径失效。P05 留原址。四仓均无首次提交，P04 已暂存，禁止混入。RAG 使用 backend/.venv/Scripts/python.exe -m pytest，旧启动器可能指向旧目录。
接续先运行 manage.ps1 git 和 validate，按首周表从 P01 失败用例与 P05 Reach 判定开始。未执行项目功能开发。

2027-01-01 · [跨端开发交接](file:///D:/Workspace/01_Engineering/Projects/engine/00_control/relay.md) 已接入总控与五仓。切换先查 show、history，领取后再开发。四项临时仓测试通过，桌面端实际接续待验。P01 共享节点与 P05 Reach 仍待做。

## 2027-01-01 · 总控续做：P01 M01 与 P05 M03 助手落地

- [P01 micrograd](../01_micrograd/docs/handoff.md)：`feat/m01-autodiff` 提交 `8052951`（M00 基线 `7a5f71c`）。`Value` 支持 `+`、`*`、反向常量运算与取负，按父节点合并局部导数，迭代逆拓扑反传；解析/手算测试 7/7 通过，`trace.py` 与变异检查已留证，首轮失败与期望修正记录在项目交接。**助手示范**；用户独立实现、解释重复 `backward` 与个人掌握待验。下一步由用户按 `src/engine/AGENTS.md` 独立实现，之后再开 M02 中心差分。
- [P05 RoboEval](../../../../05_Graduation/gradu_repo/docs/handoff.md)：`refactor/architecture-v2-v4` 提交 `08d431c`。新增纯标准库 [Reach/Push 判定与指标](../../../../05_Graduation/gradu_repo/project/RoboEval/docs/m03.md)，24 项边界/指标测试通过；现有 `xl_scene` CPU 固定脚本实跑 Reach `success@30`、Push `success@43`，既有 `tests/m029.py` 五项检查退出 0（61 帧与 5 帧录像、worker/执行器强杀与早停符合预期），日志与 JSON 在本机 `project/RoboEval/artifacts/`（仓库忽略）。动作变化量按已批准技术定向取相邻归一化动作差的 L2 范数均值，不取研究笔记中的 RMS，差异已写入 M03 文档。
- 边界与下一步：P05 只完成离线判定器/指标与 CPU 取帧验证，未接入 `xl_worker`、Rust 执行器、SDK 或前端，未训练/跑 PPO，也未复测 CUDA；下一步以兼容 M02.9 的方式接入 worker 与逐回合记录。本轮只做本地提交，未推送；P02–P04 与 P04 原有暂存保持不动。周看板仍是本周计划，阶段与个人掌握不由本轮自行认定。

2027-01-01 · [工程并行入口](file:///D:/Workspace/01_Engineering/Workspaces/README.md) 已分离总控与五仓窗口。先运行工程根 ./parallel.ps1 status，再按仓核查交接。P01 M01 为助手示范，下一步独立实现与解释重复反传。P05 M03 已有离线判定，下一步接 worker。P03 先核实 Go 工具链。
