# 单环境仿真与录像

## 选型与边界

2026-12-29 通过 Context7 查阅 [ManiSkill](https://github.com/mani-skill/ManiSkill#system-support)、[uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/)、[create-vue](https://github.com/vuejs/create-vue)、[pnpm Docker](https://pnpm.io/docker) 和 [Flask 工厂](https://flask.palletsprojects.com/en/stable/patterns/appfactories/)。

ManiSkill 有 Windows 支持限制，先用内置任务隔离外部模型、策略和驱动问题。uv 共用锁文件，按包安装。Vue 3 + Vite + TypeScript + Router + Pinia 与官方脚手架一致，保留懒加载和现有测试。pnpm 固定 11.25.0，镜像构建计划使用冻结锁文件安装。后续 Flask 用应用工厂组装蓝图，SQLite 仅存索引，执行进程独立于请求线程。

## 接口

包 roboeval-sim 的 [入口](../packages/sim/src/roboeval_sim/__main__.py) 为 main() -> None。命令行仅接收可选 --manual。当前无网络监听。成功退出 0，中止退出 2，异常或原生崩溃按失败处理。调用方必须同时检查退出码和本轮 result.json。

|内部调用|输入和输出|检查|
|---|---|---|
|gym.make / reset|PickCube-v1，单环境，CPU 物理，state，种子 42 → 初始状态和信息|复制初态，防止缓冲区复用|
|action_space.sample / step|种子 42 的动作 → 状态、奖励、终止、截断和信息|状态与奖励须有限，终止或截断即停，最多 30 步|
|render / close|rgb_array → 单环境 RGB uint8，退出释放环境|检查通道、类型、首尾变化和末态变化|
|write_frames / read_frames|原始 RGB → 20 fps MP4 → 解码帧|核对尺寸与帧数后才写成功摘要|

每次在工作目录 artifacts/时间戳 下输出。steps.jsonl 每行含 step、action、reward、delta（相对初始状态最大绝对差）、done、timeout。NN.png 是对应步截图。run.mp4 是录像。result.json 记录任务、策略、种子、物理和渲染参数、解释器与 Torch 版本、帧数、尺寸、帧率。

计划由执行器按 Attempt 分配独立目录，向控制层回传状态、退出码和产物引用。外部提交、进度与停止沿用[已有映射](../../design/10-api-mapping.md)。当前 CLI 未实现平台停止协议，不能作为 Live 服务使用。

## 手动验收

按 [README](../README.md) 同步环境，在 RoboEval 目录运行下面命令。

~~~powershell
.\.venv\Scripts\python.exe -m roboeval_sim --manual
~~~

1. 打开终端打印的目录。检查 01.png 中桌面、机械臂、夹爪和红块是否完整，无黑屏、花屏或缺失网格。
2. 按 Enter 前进一步，对照终端动作和 steps.jsonl。连续观察几帧，检查关节变化、物体是否无故穿透或跳变、奖励是否有限。delta 包含速度等状态分量，不能当成末端位移。
3. 输入 r 回车连续运行。播放 run.mp4，核对截图、运动连续性与末帧。正常 30 帧应为 1.5 秒。随机动作无需抓取成功。
4. 重启后输入 q 回车。检查 $LASTEXITCODE 为 2，本轮没有 result.json。保留现场，记录目录、异常步、期望和实际现象。

## 本机问题和证据

- 项目内 .venv 下 link0.stl 存在但 SAPIEN 报找不到。改用 D:/Workspace/.roboeval-v2 后可加载，疑似中文路径兼容问题。部分提权进程创建 artifacts 遇到 WinError 5，普通工作区运行成功。
- 默认取帧在 get_picture_cuda 原生访问异常，PCI 地址参数解析也失败。显式 render_backend=cpu 后通过。此参数不证明底层 Vulkan 使用哪张卡。Pinocchio 缺失警告仍在，未验证逆运动学。
- 2026-12-29 在 Windows 用原外置解释器 D:/Workspace/.roboeval-v2/Scripts/python.exe运行 -m roboeval_sim，退出 0，见 [摘要](../artifacts/20261229-180133-132872/result.json)。向 --manual 输入回车和 r，第二轮 [摘要](../artifacts/20261229-180140-967590/result.json) 同为 30 帧、512×512、20 fps。人工交互验收待用户确认。仅为物理与录像检查，未训练。

### 2026-12-29 英文路径复测

在 project/RoboEval 执行 uv sync --offline --locked --package roboeval-sim --reinstall-package roboeval-sim --link-mode copy 刷新原 .venv 可编辑引用。执行 `.\.venv\Scripts\python.exe -m roboeval_sim` 退出 0。Python 3.12.14，Torch 2.8.0+cu128，CPU 物理和 cpu 取帧，种子 42。原网格加载错误未再出现。[新摘要](../artifacts/20261229-181450-173775/result.json)、[录像](../artifacts/20261229-181450-173775/run.mp4)。录像、逐步日志、首尾 PNG 与外置环境首轮 SHA-256 相同。向 --manual 输入回车与 r 后也生成[成功摘要](../artifacts/20261229-181819-187913/result.json)。未重新验证 CUDA 取帧。
