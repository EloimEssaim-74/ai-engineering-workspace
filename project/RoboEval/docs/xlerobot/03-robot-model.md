# 机体与坐标

保留 URDF 的 32 个连杆、31 个关节，其中 17 个活动。每轮按名字重新索引。下表索引为本机读回的 qpos 零基下标，禁止把底层 qpos 直接当成动作。

|分组|目标顺序|原始索引|
|---|---|---|
|第一臂|Rotation、Pitch、Elbow、Wrist_Pitch、Wrist_Roll、Jaw|3 6 9 11 13 15|
|第二臂|同名加 _2|4 7 10 12 14 16|
|头|head_pan_joint、head_tilt_joint|5 8|
|底盘|root_x_axis_joint、root_y_axis_joint、root_z_rotation_joint|0 1 2|

世界坐标米制，Z 向上。初始第一臂位于负 Y，第二臂位于正 Y。TCP 为 Fixed_Jaw_tip 与 Moving_Jaw_tip 的世界位置中点，第二臂在 tip 后加 _2。朝向取固定指尖的 wxyz 四元数，开度为两指尖欧氏距离。机器人完整关节树见[资产清单](../../artifacts/m02-20261229-184504-082779/assets.json)。

桌面高 0.79 m，长宽 0.44 × 0.90 m。动态红方块边长 0.05 m，初始中心 (0.241, -0.055, 0.815) m。桌面与四腿为静态碰撞体。场景几何配置在 [xl_scene.py](../../packages/sim/src/roboeval_sim/xl_scene.py)，暂不接受 Web 参数。
