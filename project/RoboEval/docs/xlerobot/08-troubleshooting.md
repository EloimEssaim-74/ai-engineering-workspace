# 故障与设计取舍

1. 默认缓存没有 XLeRobot。先运行 xl_assets；下载异常时检查本机网络和指定 tag。手动准备要保留 zip。摘要不符时停止并核对上游，不能直接改摘要绕过检查。
2. 内置第二臂指尖字段为 None，访问 pose 报 AttributeError。v0.2.1 实际名称为 Fixed_Jaw_tip_2 与 Moving_Jaw_tip_2。适配层按运行时连杆名读取，两侧统一用指尖中点，保持第三方源码原样。
3. 内置双臂位置控制器的动作向量为 16 维，qpos 为 17 维。底盘速度、头部增量和夹爪缩放不能直接按 qpos 写入。诊断采用 17 维 SI 目标，任务收窄为第一臂六维。仅该任务接口保证其他关节回到保持目标。
4. 第一臂 Rotation 取正时，TCP 朝负 Y 远离方块。根据实测选负向推动。若仅有方块位移但读不到接触，检查初始重叠、地面与方块高度，不判推动通过。
5. Windows 历史中文路径下网格加载失败，默认 CUDA 取帧曾发生访问异常。沿用英文路径与 cpu 取帧。Pinocchio 缺失警告仍存在，当前控制不依赖逆运动学。
6. 按键无响应先确认终端焦点和暂停状态。原生窗口由主线程刷新，终端使用 Windows msvcrt；非交互式进程用 --smoke。视频只在仿真推进时写帧，空录像没有可回放内容。
7. 2027-01-01 点击机器人触发 TransformWindow 创建不可用的 PinocchioModel，即使关闭 IK 复选框也会触发。Bench 在首次绘制前仅对缺少 Pinocchio 的窗口移除 Transform 与依赖它的 Path 面板，保留实体选择。项目 .venv 运行 python -m roboeval_sim.xl_viewer --smoke，选中两臂夹爪、底盘并取消选择后完成 61 帧录像，退出 0。[本机终态](../../artifacts/viewer-20270101-163510-607898/smoke.json)。真实鼠标操作待用户复核。
