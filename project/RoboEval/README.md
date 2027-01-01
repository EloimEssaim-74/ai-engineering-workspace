# RoboEval · V2 本地开发

[V2–V4 技术迁移](../design/architecture/README.md) · [M02.9 运行、接口与实测](docs/m029.md) · [M03 Reach/Push 判定与指标](docs/m03.md)。完整双臂模型、固定底盘单臂任务入口已完成 M02.1–7。参阅 [开发索引](docs/xlerobot/01-requirements.md)、[准备资产](docs/xlerobot/02-asset-management.md)、[窗口手测](docs/xlerobot/06-manual-testing.md)和[自动化报告](docs/xlerobot/07-validation-report.md)。

在 Windows PowerShell 7 中以本目录为工作目录。使用本地 Git，不依赖 GitHub。main 的 3832e8a 是前端定型基线，后续运行时开发在 feature/v2-runtime。

## 仿真

Python 3.12，uv 0.12.11。每个 Python 模块在 packages 下有独立的 pyproject.toml，共享根锁文件。仅同步需要运行的模块。PyTorch 使用 CUDA 12.8 源。请预留显卡驱动与 Vulkan 运行环境。

~~~powershell
$env:UV_PROJECT_ENVIRONMENT = "$PWD/.venv"
uv sync --locked --package roboeval-sim --python 3.12 --link-mode copy
& "$env:UV_PROJECT_ENVIRONMENT/Scripts/python.exe" -m roboeval_sim
~~~

内置 PickCube-v1，单环境 CPU 物理，随机动作，种子 42，最多 30 步。离屏渲染依赖本机图形驱动。每次在 artifacts 下新建目录，校验状态、奖励、画面变化和 MP4 解码帧数及尺寸，成功后写 result.json。该检查不衡量策略性能。

请使用全英文环境路径。详见[模块接口、故障记录与逐帧手测](docs/simulation.md)。

M03 已定义并独立验证 Reach/Push 的成败、超时、奖励与评测指标（24 项纯逻辑测试通过，CPU 脚本轨迹 `success@30` / `success@43`）；尚未接入 worker、Rust 执行器或训练。复现与边界见 [M03 文档](docs/m03.md)。

## 前端

Node 26.15.1，pnpm 11.25.0。默认 Demo。端到端测试需要 Edge 和空闲端口 5187。

~~~powershell
pnpm.cmd --dir frontend install --frozen-lockfile
pnpm.cmd --dir frontend lint
pnpm.cmd --dir frontend test
pnpm.cmd --dir frontend build
pnpm.cmd --dir frontend e2e
~~~

## 部署计划

V2 先在 Windows 贯通 Rust API、SQLite 与本地执行进程，再为静态前端和控制服务提供 Docker 部署。仿真执行端先保留在 Windows 主机，容器化前单独验证渲染与资产路径。V3 用 Compose 编排，多机调度或高可用需求明确后再评估 Kubernetes。
