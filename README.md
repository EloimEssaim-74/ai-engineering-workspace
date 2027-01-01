# AI 系统工程总控

[周看板](00_control/dashboard.md) · [首周](00_control/sprints/2027-01-01.md) · [路线](00_control/roadmap.md) · [交接](00_control/handoff.md) · [GitHub 远端工作流](00_control/git-workflow.md) · [开发文档规范](00_control/development-docs/README.md) · [研究](07_research/README.md) · [成果](08_portfolio/README.md)

在本目录运行 `./manage.ps1 today --date 2027-01-01`。其余命令为 status、sprint、git、dashboard、validate、report。也可用 Python 3.10+ 运行 manage.py。report 输出计划与实时 Git 摘要，按需保存到 00_control/reports。

周切换先按起始日期新增 00_control/sprints/YYYY-MM-DD.md 并存档，再更新 00_control/tasks.yaml（YAML 1.2 的 JSON 子集，日期起点、七天项目编号组合、项目阶段和预算），运行 dashboard 后 validate。阶段只按交接证据更新。

## 跨端协作
[Codex 与 DeepSeek Harness 接续协议](00_control/relay.md)。先运行 ./relay.ps1 show CTRL 和 ./relay.ps1 history CTRL。

## 工程分区
在工程根运行 ./parallel.ps1 status 或 check，详见 [独立窗口](../../Workspaces/README.md)。项目仅更新自己的交接，由 CTRL 汇总跨仓记录。
