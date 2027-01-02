# 五项目周看板 · 2027-01-01

|项目|阶段|目标|小时|本周验收|
|---|---|---|---:|---|
|[P01 · 自动微分](../01_micrograd/docs/handoff.md)|M02-A 已交出，暂停|S4|10|保留 7d071b0 脚手架及个人待验，不安排开发，等用户恢复|
|[P02 · 企业知识库](../02_enterprise-agent-rag/docs/handoff.md)|M03 C通过，M04 分支就绪|S4|14|自主完成 M04/v0.5 问答、引用定位、拒答与历史重鉴权；从 feat/m04-qa 领取|
|[P03 · 分布式服务](../03_distributed-backend/docs/handoff.md)|M03 C通过，M04 分支就绪|S3|8|自主完成 M04 独立三节点选举实验与 term/vote/leader 故障轨迹验证；从 feat/m04-election 领取|
|[P04 · 全栈账本](../04_fullstack-db/docs/handoff.md)|M03 C通过，M04 分支就绪|S3|6|自主完成 M04 React+TypeScript 前端表单/列表、失败语义与 E2E；从 feat/m04-frontend 领取|
|[P05 · RoboEval M03.1：判定器接入 worker](../../../../05_Graduation/gradu_repo/docs/handoff.md)|M02.9|S4|16|M03.1 判定器兼容接入 xl_worker 与逐回合记录，保持离线 CPU 范围|

## 2027-01-02 M03 合并与 M04 分支准备

- 用户确认 P02–P04 M03 验收完成。三仓 M03 功能分支已普通推送并仅快进主线（无强推）：`p02/feat/m03-ingestion` → `cbb76fc`（`p02/main` `e783607`→`cbb76fc`）、`p03/feat/m03-scheduler` → `9eec3a7`（`p03/main` `fa5aba5`→`9eec3a7`）、`p04/feat/m03-backend` → `ad0bfb0`（`p04/main` `f0cc64b`→`ad0bfb0`）。
- 合并前均核对主线为功能分支祖先、`git diff --check` 退出 0；合并后重拉并核对本地 `main` 与 `origin/<ns>/main` 相等；P02 未跟踪 WIP 保留，P03/P04 clean。M03 工程 C 通过依据见 [M03 复核](reports/20270102-m03.md) 与三仓各自交接/结果；个人 D 均待验。
- M04 分支已从合并后主线创建、推送并切到工作树，起点与主线相同、尚无新提交：P02 `feat/m04-qa`、P03 `feat/m04-election`、P04 `feat/m04-frontend`。P02–P04 已释放（rev207/rev209/rev211），后续项目会话自行 claim M04；CTRL 于 rev202 释放后由本会话 claim rev212 同步记录。

## 2027-01-02 M02 提交、合并与重拉取完成

- P02：`p02/feat/m02-identity` 与 `p02/main` 已推送至 `e783607`，本地 `main` 快进并设置 upstream；双轮 PostgreSQL 16.16、每轮 4/4 身份测试及 FastAPI 合同（SQLite）已按 [M02 复核](reports/20270102-m02.md) 验收，个人 D 待验。未跟踪 WIP 与 pytest 临时目录保留，未纳入提交。
- P04：`p04/feat/m02-postgres` 与 `p04/main` 已推送至 `f0cc64b`，本地 `main` 快进并设置 upstream；PostgreSQL 16.16 双轮独立重建、约束与回滚通过，个人 D 待验。
- P03：M02 `fa5aba5` 已在 `p03/main`，`feat/m02-recovery` 与其一致；待评审的 `docs/m03-a-review` `b5ff12d` 保留为本地设计分支，未推送、未合并。
- 三仓均已重新 `fetch`，本地 `main` 与对应远端引用一致；CTRL/P02/P04 本轮写租约已释放，P03 保持释放。下一步继续按 [M03 派工](sprints/2027-01-02-m03-dispatch.md) 推进。

## 2027-01-02 里程碑合并已落地

- 用户确认合并 Platform 与 P01–P04 可合并里程碑；P05 暂缓。已普通快进推送并重新 `fetch` 对齐：
  - `platform/main` → `e764f6c`（公共基础设施）；
  - `p01/main` → `ca84e67`（M01 C 通过，D 待验）；
  - `p02/main` → `1707f15`（M01，首次建立；M02 `cc6a1a2` 未合）；
  - `p03/main` → `fa5aba5`（M01 `2836332` → M02 `fa5aba5`，C 通过）；
  - `p04/main` → `41293c4`（M01；M02 `13aa79e` 实库阻塞未合）。
- 六个仓本地 `main` 与远端逐个相等并设置 upstream；功能分支与未跟踪 WIP 原样保留。
- [git-workflow.md](git-workflow.md) 已写入逐 M 收尾流程：独立验收 C → 只对已验收 SHA 核祖先并快进 → 全仓重拉 → 更新总控记录并推送；未验收/部分通过/阻塞的 M 不合并。

## GitHub 总远端库

2027-01-01 · [GitHub 总远端库](git-workflow.md) 已推送当前验收成果：`control/main` `d62a7fe`、`p01/feat/m01-autodiff` `ca84e67`，新增 `p02/feat/m01-dense` `1707f15`、`p02/feat/m02-identity` `cc6a1a2`、`p03/feat/m02-recovery` `fa5aba5`、`p04/feat/m02-postgres` `13aa79e`；P02 已补 `origin` 与 fetch refspec。远端现有 18 个分支，默认 `control/main`；推送后重拉远端跟踪引用与本地一致。后续每日由总控先拉取远端，项目本地开发和验证后经总控审核再合并/推送；未提交 WIP 与未跟踪产物未推送。

## 2027-01-02 计划

1. **P04 M02（最高优先，解除唯一验收阻塞）**：在可访问 Docker 的环境准备 `postgres:16-bookworm` 镜像，按 `db/README.md` 运行两轮 `infra/pg.py test` 并留日志。总控主会话已能连接 Docker 29.5.3，但本机缺该镜像且脚本不自动下载；static 13 例通过不等于实库通过。通过后更新 P04 交接并将 M02 标为 C 通过，再讨论 M03。
2. **P02 M02 补验**：独立环境验证 PostgreSQL 强制 RLS、重建与会话，锁定 `psycopg`/FastAPI 并复验 HTTP 合同；保留 21 通过、11 项未实现基线，不用 SQLite/WSGI 代替 PG，通过前暂缓 M03。
3. **P01 M02 梯度检查**：独立中心差分 `tests/gradcheck.py`，覆盖幂/ tanh/ReLU，扫描双精度步长，误差目标 ≤ `1e-6 + 1e-4×|参考梯度|`，单列 ReLU 零点约定与错符号反例；核心机制保留用户独立实现，助手只做脚手架/审查/证据核对。
4. **P03 M03 契约前置**：先提交任务状态、执行轮次、租约/超时、协调器代次与旧结果拒绝的接口/状态机草案供确认；确认后再实现双 worker 失联重派与迟到结果拒绝，未确认前不写实现。
5. **P05 M03.1 并行项**：判定器兼容接入 `xl_worker` 与逐回合记录，沿用已批准 mean 动作稳定性口径；仅离线 CPU 范围，训练/PPO/CUDA 另行验证。

次日开工先由总控 `fetch` 全部仓库、运行 `manage.ps1 validate` 与 `relay.ps1 show`；个人 D 掌握、P04 实库结论和各检查点均待证据，不提前标通过。

## 公共基础设施（CTRL）

2027-01-01 · [Platform](../../../Platform/README.md) 独立提交 `e764f6c`：统一入口/`doctor`、22 项测试、端口与 GPU 租约、每任务 Docker/数据库隔离栈、跨项目测试 runner。真实 Docker 栈已起停验证；旧公共服务与五项目仓库未动。下一步按需使用，P02–P04 就绪后再接 profile。

## 放行记录 · 2027-01-01

- P03 工具链已就绪：Go 1.27.5 + MSYS2 MinGW-w64 GCC 16.2.0，`CGO_ENABLED=1`，goroutine/channel 的 `go test -race` 冒烟退出 0。放行 [M01 RPC 契约](../03_distributed-backend/docs/api.md) 后续实现与并发/取消测试；不开 M02/M03。
- P04 采用默认口径：单用户单账本幂等键永久唯一不复用、同键同载荷返回原支出、异载荷 409；`spent_on` 仅今天及以前（Asia/Shanghai）；金额正整数分。放行 [M01 契约](../04_fullstack-db/docs/api.md) 的 `docs/api.md`、`docs/schema.md`、`examples/**` 与交接；M02 未开。
- P01/P02 放行范围保持不变：P01 仅用户独立实现 M01；P02 仅 M01 第 01 关 BGE。P05 不改。放行不等于验收完成。
