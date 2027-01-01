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
| `02_enterprise-agent-rag` | `main` | `p02/main`（首个干净提交后建立） |
| `03_distributed-backend` | `main` | `p03/main` |
| `03_distributed-backend` | `feat/m01-rpc` | `p03/feat/m01-rpc` |
| `04_fullstack-db` | `main` | `p04/main` |
| `04_fullstack-db` | `feat/m01-contract` | `p04/feat/m01-contract` |
| `gradu_repo`（P05） | `main` | `p05/main` |
| `gradu_repo`（P05） | `refactor/architecture-v2-v4` | `p05/refactor/architecture-v2-v4` |
| `gradu_repo`（P05） | `feature/m02-xlerobot` | `p05/feature/m02-xlerobot` |
| `gradu_repo`（P05） | `feature/v2-runtime` | `p05/feature/v2-runtime` |
| `gradu_repo`（P05） | `feature/m02-9-rust-executor` | `p05/feature/m02-9-rust-executor` |

P02 尚无提交与远端分支；P02 的当前未跟踪文件不得加入 P02 的首次提交，也不得混入其他仓。

## 每日流程

1. **总控发起**：总控先按 `relay.md` claim CTRL，核对 `00_control/handoff.md`、`dashboard.md`、当前 Sprint、各项目交接与 `relay.ps1 show`；运行 `./manage.ps1 validate`、`./parallel.ps1 status` 和 `./manage.ps1 git`。
2. **先取远端**：总控对六个仓库执行本仓命名空间的 `git fetch origin`，比较本地分支与 `origin/<ns>/*`。无分叉且本地无未提交改动时才快进；有分叉、冲突或场景不明时先读提交、diff 与证据，不自动覆盖、不自动 stash/reset/clean，必要时交用户裁决。
3. **分派任务**：总控把经过核对的任务写入项目交接或任务包，写明任务号、允许路径、验收命令与证据、停止条件。项目会话在获准后 claim 自己仓库；同仓不并发写入，子代理不操作 Git。
4. **项目本地开发**：项目主代理只在自己的仓库和本地分支工作，按路径暂存和本地提交，保留他人改动，不把未提交 WIP 带入提交；更新项目 `docs/handoff.md` 与证据位置，逐步 `save`，完成或交出前 `release`。
5. **总控审核**：总控核对项目分支的 `git status -sb`、`git diff`、`git diff --cached`、提交记录、测试日志和交接证据；必要时重跑相关测试。未验证项标为待验，不凭聊天或计划认定完成。
6. **提交/合并到 GitHub**：审核通过后，总控把该任务分支推送到 `<ns>/<branch>`；里程碑验收通过且决定合入项目主线时，才将已验证提交合并到 `<ns>/main`。合并与推送由总控执行；不使用 `git add .`，不夹带未审核改动，不强推。
7. **推送后核对**：用 `gh api repos/EloimEssaim-74/ai-engineering-workspace/branches --paginate --jq '.[].name'` 或 `git ls-remote origin` 核对远端分支；在总控 handoff 和看板记录提交摘要、远端分支与未推送在途内容。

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
