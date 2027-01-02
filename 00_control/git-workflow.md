# GitHub 总远端库工作流

## 定位与权限

- 总远端库：[EloimEssaim-74/ai-engineering-workspace](https://github.com/EloimEssaim-74/ai-engineering-workspace)。用户于 2027-01-01 明确确认可直接提交到公开仓库；它是公开库，禁止放入密钥、私有文档、模型、数据集、PDF、虚拟环境、运行日志正文或未脱敏产物。
- 默认分支为 `control/main`。GitHub 远端仅由总控主代理管理：拉取、审核后合并、推送、建立/删除远端分支、修改仓库设置和其他远端操作均由总控执行；项目主代理与会话只维护各自本地仓库和交接，不执行 `git fetch`、`git pull`、`git push` 或 GitHub 合并。
- 用户已授权总控在完成审核与验证后，将已验收进度提交并推送到总远端库。强推、重写历史、删除远端分支、发布、改可见性和破坏性回退仍需另行确认。
- 总远端库存放已提交的跨日进度；本机 relay 仅作单机租约，`.relay/events.sqlite`、未跟踪文件、未提交改动和本机大产物不在 GitHub 中。

## 分支映射

`origin` 指向同一总远端库；每个本地仓库通过 fetch refspec 只取自己的命名空间。远端分支映射：

| 本地仓库 | 本地分支 | 远端分支 |
|---|---|---|
| `engine`（总控） | `main` | `control/main` |
| `Platform` | `main` | `platform/main` |
| `Platform` | `feat/platform-common-infra` | `platform/feat/platform-common-infra` |
| `01_micrograd` | `main` | `p01/main` |
| `01_micrograd` | `feat/m01-autodiff` | `p01/feat/m01-autodiff` |
| `02_enterprise-agent-rag` | `main` | `p02/main`（M03 `cbb76fc` 已合并） |
| `02_enterprise-agent-rag` | `feat/m01-dense` | `p02/feat/m01-dense` |
| `02_enterprise-agent-rag` | `feat/m02-identity` | `p02/feat/m02-identity` |
| `02_enterprise-agent-rag` | `feat/m03-ingestion` | `p02/feat/m03-ingestion` |
| `02_enterprise-agent-rag` | `feat/m04-qa` | `p02/feat/m04-qa` |
| `03_distributed-backend` | `main` | `p03/main` |
| `03_distributed-backend` | `feat/m01-rpc` | `p03/feat/m01-rpc` |
| `03_distributed-backend` | `feat/m02-recovery` | `p03/feat/m02-recovery` |
| `03_distributed-backend` | `feat/m03-scheduler` | `p03/feat/m03-scheduler` |
| `03_distributed-backend` | `feat/m04-election` | `p03/feat/m04-election` |
| `04_fullstack-db` | `main` | `p04/main` |
| `04_fullstack-db` | `feat/m01-contract` | `p04/feat/m01-contract` |
| `04_fullstack-db` | `feat/m02-postgres` | `p04/feat/m02-postgres` |
| `04_fullstack-db` | `feat/m03-backend` | `p04/feat/m03-backend` |
| `04_fullstack-db` | `feat/m04-frontend` | `p04/feat/m04-frontend` |
| `gradu_repo`（P05） | `main` | `p05/main` |
| `gradu_repo`（P05） | `refactor/architecture-v2-v4` | `p05/refactor/architecture-v2-v4` |
| `gradu_repo`（P05） | `feature/m02-xlerobot` | `p05/feature/m02-xlerobot` |
| `gradu_repo`（P05） | `feature/v2-runtime` | `p05/feature/v2-runtime` |
| `gradu_repo`（P05） | `feature/m02-9-rust-executor` | `p05/feature/m02-9-rust-executor` |

P02 的 `p02/main` 已于 2027-01-02 从 M02 `e783607` 快进到 M03 `cbb76fc`；本地 `feat/m03-ingestion` 同为 `cbb76fc`。P02 的未提交/未跟踪骨架、规则、演示及 pytest 临时目录不得混入任何合并或其他仓。P03 `docs/m03-a-review`（`b5ff12d`）已作为 M03 设计提交纳入 `feat/m03-scheduler`；`p03/main` 已到 M03 `9eec3a7`。`p04/main` 已到 M03 `ad0bfb0`。三仓 M04 分支 `feat/m04-qa`、`feat/m04-election`、`feat/m04-frontend` 均从各自合并后的 main 创建并推送，起点分别为 `cbb76fc`、`9eec3a7`、`ad0bfb0`，尚无 M04 新提交。

## 每日流程

1. **总控发起**：总控先按 `relay.md` claim CTRL，核对 `00_control/handoff.md`、`dashboard.md`、当前 Sprint、各项目交接与 `relay.ps1 show`；运行 `./manage.ps1 validate`、`./parallel.ps1 status` 和 `./manage.ps1 git`。
2. **先取远端**：总控对六个仓库执行本仓命名空间的 `git fetch origin`，比较本地分支与 `origin/<ns>/*`。无分叉且本地无未提交改动时才快进；有分叉、冲突或场景不明时先读提交、diff 与证据，不自动覆盖、不自动 stash/reset/clean，必要时交用户裁决。
3. **分派任务**：总控把经过核对的任务写入项目交接或任务包，写明任务号、允许路径、验收命令与证据、停止条件。项目会话在获准后 claim 自己仓库；同仓不并发写入，子代理不操作 Git。
4. **项目本地开发**：项目主代理只在自己的仓库和本地分支工作，按路径暂存和本地提交，保留他人改动，不把未提交 WIP 带入提交；更新项目 `docs/handoff.md` 与证据位置，逐步 `save`，完成或交出前 `release`。
5. **总控审核**：总控核对项目分支的 `git status -sb`、`git diff`、`git diff --cached`、提交记录、测试日志和交接证据；必要时重跑相关测试。未验证项标为待验，不凭聊天或计划认定完成。
6. **每个 M 的收尾（验收→合并→重拉取）**：项目子会话完成一个 M，提交、更新证据并 `save`/`release` 后，总控执行：
   1. 独立验收工程 C（差异、测试证据、公开库安全、未跟踪文件不打包）；个人 D 单独记录，不因合并变为通过。
   2. `git fetch origin`，确认 `origin/<ns>/main` 是**已验收里程碑提交 SHA** 的祖先；不要合并带未验收后续提交的分支尖端。部分通过、阻塞或未验的 M 留在功能分支。
   3. 仅对已验收提交做快进：`git push origin <verified-sha>:refs/heads/<ns>/main`；同一里程碑链可分次快进（如 P03 M01→M02），禁止强推。首次无主线时由该提交建立主线（P02 M01）。
   4. 推送后对所有仓 `git fetch origin`，把本地 `main` 指到 `origin/<ns>/main` 并设置 upstream；不切换、不重写子会话的 feature 工作树，不碰未跟踪文件。
   5. 在总控 `handoff.md`、`dashboard.md` 与本文件“里程碑合并记录”登记提交、前后主线、证据与待验项；提交并推送 `control/main`。项目 handoff 由项目会话下一轮维护，总控不代替其认领。
7. **推送后核对**：用 `git ls-remote origin` 核对远端分支与主线指向，核对各仓本地 `main` 与 `origin/<ns>/main` 相等；在总控 handoff 和看板记录提交摘要、远端分支与未推送在途内容。

## 里程碑合并记录

| 日期 | 仓库/里程碑 | 已验证提交 | 合并前主线 | 合并后主线 | 证据/边界 |
|---|---|---|---|---|---|
| 2027-01-02 | Platform 公共基础设施 | `e764f6c` | `91fb8ad` | `e764f6c` | 22 项单测、真实 Docker 栈；用户确认合并；新项目前不开发 |
| 2027-01-02 | P01 M01 | `ca84e67` | `7a5f71c` | `ca84e67` | 工程 C 通过；个人 D 待验 |
| 2027-01-02 | P02 M01 | `1707f15` | 无主线 | `1707f15` | 新建 `p02/main`；M02 `cc6a1a2` 部分通过不合入 |
| 2027-01-02 | P03 M01 | `2836332` | `7b6186b` | `2836332` | 先快进 M01 |
| 2027-01-02 | P03 M02 | `fa5aba5` | `2836332` | `fa5aba5` | M01→M02；C 通过；24 项/race/vet/t04 |
| 2027-01-02 | P04 M01 | `41293c4` | `255b92d` | `41293c4` | 契约校验器 exit 0；用户确认纳入；M02 `13aa79e` 实库阻塞不合入 |
| 2027-01-02 | P02 M02 | `e783607` | `1707f15` | `e783607` | C 通过；双轮 PostgreSQL 16.16 重建+RLS、每轮 4/4 身份测试；FastAPI 合同用 SQLite；个人 D 待验；M03 未合 |
| 2027-01-02 | P04 M02 | `f0cc64b` | `41293c4` | `f0cc64b` | C 通过；PostgreSQL 16.16 双轮独立重建、约束与回滚；个人 D 待验；M03 未合 |
| 2027-01-02 | P02 M03 | `cbb76fc` | `e783607` | `cbb76fc` | C 通过；租户入库/租约 worker/版本回滚；双轮 PostgreSQL 16.16 验收（提交 `a9f7602`）及收尾 `cbb76fc`；个人 D 待验 |
| 2027-01-02 | P03 M03 | `9eec3a7` | `fa5aba5` | `9eec3a7` | C 通过；46 函数含 24 基线、test/race/vet 退出 0、双 worker 强杀恢复 6 窗口；个人 D 待验 |
| 2027-01-02 | P04 M03 | `ad0bfb0` | `f0cc64b` | `ad0bfb0` | C 通过；用户桌面实库验收绑定 `4bbf389`，PostgreSQL 16.16/M02 回归与 HTTP/E2E 通过，收尾 `ad0bfb0`；个人 D 待验 |

2027-01-02：用户明确 P05 暂缓，本周末聚焦 P01–P04；Platform 合并后在新项目出现前没有开发动作。`p02/main`、`p01/main`、`p03/main`、`p04/main` 已在合并后重新 `fetch`，本地 `main` 与远端逐个核对一致并设置 upstream；P02 未跟踪 WIP 保持原样。后段用户确认 P02–P04 M02 验收完成后，已把 `p02/main` 从 `1707f15` 快进到 `e783607`、`p04/main` 从 `41293c4` 快进到 `f0cc64b`，并同时推送两条 M02 功能分支；`p03/main` 保持 `fa5aba5`，其 M03-A 设计分支未推送、未合并。

2027-01-02：用户确认 P02–P04 M03 验收完成后，三仓 M03 分支已推送到 `p02/feat/m03-ingestion`、`p03/feat/m03-scheduler`、`p04/feat/m03-backend`，并仅快进主线到 `cbb76fc`、`9eec3a7`、`ad0bfb0`；合并后重新 `fetch`，本地 main 与远端一致。随后从新 main 建立 M04 分支 `feat/m04-qa`、`feat/m04-election`、`feat/m04-frontend`，推送并切到工作树；M04 尚无新提交，个人 D 待验。

## 审核清单

- [ ] 变更只涉及任务允许路径，项目本地提交与交接一致。
- [ ] `git diff --check` 无空白错误；没有夹带他人暂存、P02 未跟踪文件或本机产物。
- [ ] 公开库不含密钥、token、私有文档、PDF、模型、数据集、虚拟环境和敏感日志。
- [ ] 测试/证据与文档声明一致；未执行的验证和未掌握的验收明确标注。
- [ ] 推送后本地与远端分支对应关系正确；未新增未授权远端分支。

## 首次推送记录（2027-01-01）

- 用户确认使用公开总远端库；总控在细粒度 PAT 补充权限后首次推送成功。
- 首次推送包含 14 个远端分支：`control/main`；`platform/main`、`platform/feat/platform-common-infra`；`p01/main`、`p01/feat/m01-autodiff`；`p03/main`、`p03/feat/m01-rpc`；`p04/main`、`p04/feat/m01-contract`；`p05/main`、`p05/refactor/architecture-v2-v4`、`p05/feature/m02-xlerobot`、`p05/feature/v2-runtime`、`p05/feature/m02-9-rust-executor`。
- 默认分支：`control/main`。P02 无远端分支。P01 未提交的 `src/engine/value.py` 改动与未跟踪 `src/engine/re_value.py`、P05 未跟踪文件和本地证据均未推送。

## 常用命令示例

以下命令由总控在对应仓库根执行；分支名按上表替换：

```powershell
# 读取自己命名空间的远端状态
git -C D:/Workspace/01_Engineering/Projects/engine fetch origin
git -C D:/Workspace/01_Engineering/Projects/engine status -sb
git -C D:/Workspace/01_Engineering/Projects/engine log --oneline --decorate -5

# 总控审核通过后推送已验收分支（禁止强推）
git -C D:/Workspace/01_Engineering/Projects/engine push origin main:control/main
```

子会话不要运行上述 `fetch`、`push` 或 GitHub 合并命令；把本地提交、验证结果和待汇总事项写入项目交接并通过 relay 交出即可。
