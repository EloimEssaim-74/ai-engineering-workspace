# 模块接口

所有入口从独立 Windows 进程运行。当前仅支持单环境。任务接入应走 single_arm_step，底层 Bench.step 可访问全部关节，仅供框架内部。没有对外 HTTP 端口。

|模块|函数与参数|输出与约束|
|---|---|---|
|[资产](../../packages/sim/src/roboeval_sim/xl_assets.py)|prepare_assets(download=False)|返回来源、摘要、文件哈希和关节树。缺失抛 FileNotFoundError，内容异常抛 ValueError|
|[仿真](../../packages/sim/src/roboeval_sim/xl_scene.py)|create()、reset(seed=42)、close()|创建 Bench，重置机器人及物体，最终必须释放。初始化不匹配立即报错|
|仿真|state()|q、v 按 ORDER 排列，单位 m 或 rad 及其每秒变化率。block、tcp1/2 为三维位置，quat1/2 为四元数，gap1/2 为米|
|仿真|command(name,value,delta=False,diagnostic=False)、tick()|前者只改目标，后者推进一步并返回状态。非法名称、非有限值和越界抛 ValueError|
|仿真|single_arm_step(action,delta=False)|六维绝对或增量输入，验证后推进，返回状态字典。后续 Gymnasium 任务需另行定义奖励与终止|
|仿真|contact(table=False)、frame(camera="bench")|返回接触力 N，或 640×640×3 uint8。相机可选 detail|
|[录像](../../packages/sim/src/roboeval_sim/xl_record.py)|run_dir(prefix)、encode(data)、Video(path,fps).append(frame)/close()|新目录、严格 JSON、流式编码，结束解码核对帧数尺寸，失败抛异常|
|[调试](../../packages/sim/src/roboeval_sim/xl_viewer.py)|read_key()、show(e,joint)、main()|读取终端、打印关节及 TCP、启动原生窗口|
|[测试](../../packages/sim/src/roboeval_sim/xl_validate.py)|motion(e,report)、push(e,out,report)、endurance(e,report)|原地填充报告。require 和 finite 检查阈值及有限性。gpu 读不到时返回 None|

自动化调用以退出 0 且本轮 passed.json 存在为准。失败检查 failed.json 或进程标准错误，导入阶段或原生崩溃可能没有报告。后续执行器应按 Attempt 保存目录和退出码，Web 仅传状态及文件引用。
