# 模型缓存与校验

从 project/RoboEval 运行。Windows PowerShell 7，项目源码可编辑安装。无须 GitHub 账号或远端仓库。首次联网下载约 1.75 MiB。

~~~powershell
uv sync --locked --package roboeval-sim --python 3.12 --link-mode copy
.\.venv\Scripts\python.exe -m roboeval_sim.xl_assets
~~~

[prepare_assets](../../packages/sim/src/roboeval_sim/xl_assets.py) 使用 ManiSkill 3.0.1 指定的 [v0.2.1](https://github.com/Vector-Wangel/ManiSkill-XLeRobot/tree/v0.2.1)。压缩包落在 assets/xlerobot-0.2.1.zip。首次实测 SHA-256 为 80c0e2f7fdfc305de41f71dd48558fcba533948f2eda4a9cac97a15cc10fd579，作为后续一致性基线。

解包到 assets/data/robots/xlerobot，校验路径边界、文件字节和 URDF mesh 引用。仅准备命令允许补齐缺失文件，不覆盖改动文件。普通启动离线检查，缺失或损坏立即失败。进程内设置 MS_ASSET_DIR，须先于 ManiSkill 导入。外部 wheel 部署尚未验证。缓存和实验产物由 Git 忽略。

[本机 51 个文件与关节树](../../artifacts/m02-20261229-184504-082779/assets.json)。移机时可复制整个 assets 后执行相同校验。
