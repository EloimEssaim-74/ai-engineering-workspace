# 工程公共环境
在 Platform 下运行 python scripts/bootstrap_env.py --json 检查工具链和 Projects/f01_labs 环境。它不代表五仓测试状态。
[旧实验共用服务](infra/README.md) 保留原 Compose 服务名与端口。启动前核对容器和卷。基础设施由 CTRL 协调，项目不得自行重启公共服务。并行实验使用独立数据库、缓存前缀与输出目录，不能复用同一写入卷。
