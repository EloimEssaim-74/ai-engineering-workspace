# Platform · 工程公共基础设施控制平面

本目录是五项目共用的**本机**开发基础设施与协作工具，独立 Git 仓库、独立维护，不把项目仓库或运行产物加入自身索引。目标是在不改变各项目代码与验收标准的前提下，提供统一入口、环境诊断、可核查的资源租约、每任务隔离的 Docker/数据库栈，以及跨项目并行测试运行器。

## 快速开始

要求 Windows + PowerShell 7；控制面脚本自行定位 `uv` 管理的 Python 3.10，不依赖系统 `python`。所有命令在 `D:\Workspace\01_Engineering\Platform` 下执行：

```powershell
.\scripts\platform.ps1 --version
.\scripts\platform.ps1 doctor --json
.\scripts\platform.ps1 doctor --project P01 --json
.\scripts\platform.ps1 test --profile smoke --jobs 2 --json
.\scripts\platform.ps1 test --profile integration --jobs 2 --json
```

`doctor` 只读检查工具链、解释器、锁文件和已知里程碑前置；全部就绪退出 0，有必需项缺失退出 1，配置/命令错误退出 2。可选工具（如 `nvidia-smi`）失败只标 WARN，不影响整体退出码。旧入口 `scripts/bootstrap_env.py --json` 仍可用，仅把参数转发给 `doctor`，不再维护另一套检查清单。

## 命令一览

| 命令 | 作用 |
|---|---|
| `doctor [--project P01 ...] [--json]` | 检查工具与项目就绪度（只读） |
| `test [--profile smoke\|integration] [--projects P01,P05] [--jobs N] [--out-root DIR] [--lease ID ...] [--json]` | 跨项目并行测试，逐项目留日志与元数据 |
| `port acquire --project P04 --task m01 --owner alice --count 2 [--port 18010] [--ttl 秒] [--json]` | 原子分配端口（账本 + 127.0.0.1 实测占用） |
| `port release <lease-id> --owner alice --json` | 释放端口租约（校验所有者） |
| `gpu status --json` | 实查 `nvidia-smi` 并列出 GPU 租约 |
| `gpu acquire --project P05 --task train --owner alice [--gpu 0] [--memory-mb 4096] [--shared] [--ttl 秒] [--json]` | 申请独占（默认）或共享显存预算租约 |
| `leases list [--kind port\|gpu\|stack] [--all] [--json]`、`leases release <id> --owner ... --json` | 查看 / 释放租约 |
| `stack up --project P04 --task db --run-id <本次运行号> --owner alice [--purpose ...] [--ttl 秒] [--json]` | 申请 4 个端口并启动每任务独立 Docker/数据库栈 |
| `stack down <stack-lease-id> --owner alice --json`、`stack list --json` | 只停止指定栈并释放关联租约，或列出活动栈 |

跨项目测试的 `--profile` 兼容别名 `--suite`。显式 `--projects` 选中尚未接入的项目（`pending`）时计入失败并保持非零退出；未显式指定时只跑 profile 内 `active` 项目，其余进入 `deferred`。失败、超时和异常都保留日志与 `result.json`。

## 配置

| 文件 | 内容 |
|---|---|
| `config/projects.json` | 工具检查项、各项目根目录/解释器/关键文件/里程碑备注；路径相对 `01_Engineering` |
| `config/resources.json` | 端口池 `18000–18999`、默认租约 14400 秒、GPU 默认索引与预算、缓存前缀模板 |
| `config/test-profiles.json` | `smoke`（P01 Value 单测 + P05 M03 纯逻辑）与 `integration`（P01 + P05 `--sim` CPU SAPIEN）；P02–P04 暂标 `pending` 并注明原因 |
| `infra/parallel.compose.yml` | 每任务参数化 Compose 定义（见下） |

新增项目或工具时只改配置与项目自身脚本，不在控制面里硬编码项目逻辑。

## 结构

```text
Platform/
├─ platformctl/
│  ├─ cli.py        # 参数解析与人类/JSON 输出
│  ├─ toolchain.py  # 命令探测、解释器定位、doctor
│  ├─ state.py      # SQLite(WAL) 租约账本与事务
│  ├─ leases.py     # 端口池原子分配与 127.0.0.1 实测
│  ├─ gpu.py        # nvidia-smi 查询与显存租约
│  ├─ docker.py     # 每任务栈 up/down、Compose 参数与环境文件
│  └─ runner.py     # 跨项目并行测试、环境注入、日志/元数据
├─ config/          # 项目、资源、测试 profile
├─ infra/           # 旧公共 Compose（保留）与 parallel.compose.yml（新）
├─ scripts/         # platform.ps1 / platform.py / bootstrap_env.py
├─ tests/           # 标准库 unittest，无第三方依赖
└─ .runtime/        # 本机运行状态：SQLite 账本、env 文件、测试输出；git 忽略
```

运行状态目录默认 `Platform/.runtime/`，可用环境变量 `PLATFORM_STATE_DIR` 覆盖。其中包含租约数据库、生成的随机口令环境文件和测试证据，禁止提交或外传。

## 隔离与租约语义

- **端口**：申请在单个 SQLite 事务内检查活动租约并实际 `bind(127.0.0.1:port)` 排除已被其他进程占用的端口；数量不足或指定端口被占用会整体回滚。释放需要所有者匹配。TTL 过期后记录仍显示 expired 且继续阻塞复用，直到显式释放——不做静默回收，避免两个运行同时认为端口归自己。
- **GPU**：`gpu acquire` 实时调用 `nvidia-smi`，按 `memory.total - memory.used` 检查空闲显存与 GPU 索引是否存在。默认独占（同一 GPU 同时只能有一个活动独占租约），`--shared` 只做显存预算账本检查。租约是**协作式**约定，平台不限制进程真实显存；过期租约同样保留到显式释放。
- **Docker/数据库栈**：每个栈使用独立 Compose 项目名 `plat-<stack-lease-id>`、独立默认网络、独立命名卷、4 个回环端口（Postgres、Redis、Qdrant HTTP/gRPC）和随机生成的 Postgres 口令。Postgres/Redis 配置了健康检查，`stack up` 使用 `docker compose up -d --wait` 等待就绪。启动失败或环境文件写入失败都会尝试 `down -v`、释放本次端口租约并清理临时环境文件；`stack down` 只操作该栈。旧 `infra/docker-compose.yml` 公共开发服务保持原样，不被本工具修改或停止。
- **跨项目测试**：每个项目独立子进程、独立工作目录和 `PLATFORM_OUT_DIR`；通过 `--lease` 注入活动租约的环境变量（`DATABASE_URL`、`REDIS_URL`、`QDRANT_URL`、`QDRANT_GRPC_ADDRESS`、`CACHE_PREFIX`、`CUDA_VISIBLE_DEVICES` 等）。`meta.json` 只记录注入键名和租约 id，不写口令值。真实运行输出在 `.runtime/test-runs/<UTC时间戳>-<6位hex>/<项目>/<任务>/`（或 `--out-root` 指定位置），含 `stdout.log`、`stderr.log`、`meta.json` 和根 `result.json`。
- `python -m unittest` 的进度和汇总走 stderr、测试自身的 print 走 stdout；两者都要看。例如本轮 P01 的 7 项 unittest 结果在 `stderr.log`，P05 模拟的 `M03_SIM_DIR` / `REACH` / `PUSH` 摘要在 `stdout.log`。

## 当前验证（2027-01-01，本机实测）

- **单元/组件测试**：22 项全部通过（`unittest exit=0`），覆盖端口并发/回滚/过期、GPU 独占/共享/预算/过期、doctor、Compose 参数化、Docker 生命周期与失败清理、环境注入、并行测试失败保留、pending 语义等。
- **smoke**：`test --profile smoke --jobs 2` 退出 0；P01 `7 tests OK`，P05 M03 纯逻辑 `24 tests OK`；P02–P04 按配置 deferred。
- **integration**：`test --profile integration --jobs 2` 退出 0；P01 通过，P05 SAPIEN CPU 模拟输出 `REACH success@30`、`PUSH success@43`（`steps=30/43`，`final_error_m` 见日志）。SAPIEN 提示未安装 `pinocchio`，仅影响未使用的机器人学功能，不影响本脚本结论。
- **doctor**：`--project P01`、`--project P05` 退出 0。全项目退出 1，必需缺失项为 `tool:go`、`tool:gcc`、`project:P03:file:go.mod`、`project:P04:milestone`，与当前 P03/P04 事实一致；其余工具（含 Docker daemon、nvidia-smi）就绪。
- **端口/GPU CLI**：真实申请 2 个端口并释放；真实 GPU 状态查询 1 张卡（RTX 5070 Ti Laptop，12227 MiB 总量），独占租约申请成功，第二方独占申请被拒绝（退出 2，错误包含占有人），所有者释放成功，无残留活动租约。
- **真实 Docker 栈**：创建 `plat-stack-866d02892e`（Postgres 16 + pgvector、Redis 7、Qdrant v1.12.4），三个容器就绪；`pg_isready` 接受连接、`redis-cli ping` 返回 `PONG`、`qdrant /readyz` 返回 HTTP 200；端口仅绑定 `127.0.0.1:18000–18003`，卷独立。随后 `stack down --owner` 退出 0，释放 4 个端口，容器/卷/环境目录均清零；既有 `portfolio_*` 容器保持原状（Exited，未被触碰）。
- 证据日志、运行产物与 `result.json` 在 `Platform/.runtime/evidence/`（git 忽略）；本轮临时 Docker 栈已拆除，证据仅保留日志与脱敏后的输出。

## 边界与待办（未冒充实测）

1. 当前只把 P01/P05 的已有测试接入 profile；P02–P04 需要等各项目具备依赖锁/最小可运行路径后再切换 `active`。运行器当前面向有 Python 解释器的项目，P03 的 Go/race 与 P04 的数据库迁移验收需在各自就绪后补 profile。
2. 租约过期只标记不回收，尚无后台 reaper 或跨机/多用户强制并发控制；GPU 显存预算是协作式，不是硬件隔离。需要更强保证时再迭代。
3. `stack up` 本次真实验证依赖本机 Docker Desktop 已运行；已覆盖正常就绪与失败清理路径，但未做容器性能/长时间稳定性测试。没有 Docker Desktop 时控制面会明确报错且不分配端口。
4. M5 之后继续按五项目路线推进；Platform 只提供公共基础设施，不替代各项目自己的功能、评测或用户独立实现验收。
