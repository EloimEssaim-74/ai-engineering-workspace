# M02 · 完整机体验证

目标是确认完整 XLeRobot 能在 Windows 本机复用，并向后续 Reach 和 Push 提供固定底盘的第一臂控制。该阶段不定义奖励、训练或评测成功率。完整双臂和移动关节只在诊断入口开放。

|阶段|交付|通过条件|
|---|---|---|
|M02.1|[资产](02-asset-management.md)|固定压缩包版本、文件内容、网格引用全部通过|
|M02.2–3|[模型](03-robot-model.md)|10 次创建，17 个活动关节一一对应，状态有限，两臂指尖可查|
|M02.4|[控制](04-motion-control.md)|逐关节正反向、越界和开合检查|
|M02.5|[接口](05-interfaces.md)与[窗口](06-manual-testing.md)|原生窗口能运行并回读录像|
|M02.6|[接触验证](07-validation-report.md)|无动作对照、桌面接触、真实夹爪推动和复跑|
|M02.7|[稳定性](07-validation-report.md)|100 次重置、1,000 步保持、10,000 步动态运行|
|M02.8|[人工检查](06-manual-testing.md)|2027-01-01 用户确认整体验收通过|

异常参考[问题记录](08-troubleshooting.md)。门槛为本项目工程判断，不能推断真机动力学或策略质量。

## 方案依据

经 Context7 对照 [ManiSkill 机器人稳定性测试](https://github.com/mani-skill/ManiSkill/blob/main/docs/source/user_guide/tutorials/custom_robots.md)、[任务初始化](https://github.com/mani-skill/ManiSkill/blob/main/docs/source/user_guide/tutorials/custom_tasks/intro.md)、[成对接触](https://github.com/mani-skill/ManiSkill/blob/main/docs/source/user_guide/tutorials/custom_tasks/advanced.md)、[RecordEpisode](https://github.com/mani-skill/ManiSkill/blob/main/examples/tutorials/1_quickstart.ipynb)、[SAPIEN 关节驱动](https://github.com/haosulab/SAPIEN/blob/master/docs/source/tutorial/basic/create_articulations.rst) 和 [XLeRobot 双臂遥操作](https://github.com/Vector-Wangel/XLeRobot/blob/main/docs/zh/source/simulation/getting_started/index.md)。沿用框架模型、场景生命周期和 PD 驱动。Windows 取帧沿用已有 RGB 与 FFmpeg 路径，以便只录实际步进并独立校验解码。
