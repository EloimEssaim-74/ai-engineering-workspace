# RoboEval 接续摘要｜V2 运行时

2027-01-01 · M03 Reach/Push 判定与指标定义完成（助手实现，未接执行器/训练）。新增 `project/RoboEval/packages/sim/src/roboeval_sim/tasks.py`、`metrics.py` 与 `tests/m03.py`；24 项纯逻辑测试退出 0（`artifacts/m03-pure-20270101-1748.log`）。现有 `xl_scene` CPU 固定脚本实跑退出 0：Reach `success@30`（误差 0.005589734395329576 m），Push `success@43`（误差 0.025876747926525414 m），证据在 `artifacts/m03-20270101-174338/`。既有 `tests/m029.py` 本轮复跑退出 0，61 帧与 5 帧录像、强杀 worker/执行器与早停均符合预期，日志 `artifacts/m03-cpu-frames-20270101-174346.log`。口径与接口见 `project/RoboEval/docs/m03.md`；动作变化按技术定向取均值而非研究笔记的 RMS。下一步把判定器以兼容方式接入 worker/评测记录，再做训练；用户独立实现与掌握另记，本轮未训练、未复测 CUDA。

2027-01-01 · 用户确认 M02.8 人工验收通过。feature/m02-9-rust-executor 已实测 Rust 监督 Python XLeRobot，5 项跨进程检查通过。下一步 M03 Reach、Push 任务定义。M02.10 架构基线已更新，Rust 核心、独立 Python SDK、Vue 3 + TS。13 条契约路径，SSE 服务和训练未实现。

[开发与手测](../project/design/architecture/README.md)。使用 project/RoboEval/.venv。默认 CUDA 取帧崩溃，显式 cpu 取帧成功。输入 q 退出 2，仅留截图和步进记录。前端 lint、3 项单测、构建、Edge Demo 通过。无远端。后续非界面模块同步补齐文档。

## 以下为基线提交前记录

用户确认现有前端足以支撑 V2 开发测试。[本机运行环境预检](runtime-preflight.md) 已完成。首选 Windows Python 3.12 独立环境，CUDA 矩阵与 Vulkan 枚举通过，仿真依赖仅 dry-run。下一步创建独立仿真环境，先跑内置任务单环境步进与离屏录像，再接 XLeRobot。暂不继续扩展 UI。

- 目标：2027 年三月以 V2 达到毕业交付线，六月答辩。V3 优先 S4 仿真专家轨迹离线模仿学习，V4 尝试 S6 真机评测。暂缓论文和中期报告。
- 依据：[开题 v2.5.1](../proposal/README.md)、[任务书](../proposal/assignment/)、[技术定向](../project/RoboEval-technical-direction.md)、[软件设计](../project/RoboEval-software-design.md)。用户主导产品和架构。
- main 首次提交 dcef375 仅覆盖[设计基线](../project/design/README.md)的需求、架构、领域、包、SQLite、12 条 API 路径与进程协议。06–10 前端稿及两个 Demo 尚未提交。保留本机未跟踪文件。
- [Vue 正式工程](../project/RoboEval/frontend/README.md) 已进入 V1 第一阶段。欢迎页、工作空间、训练配置、示意场景、事件与曲线、刷新恢复、停止和资源预设可用。默认 Demo。旧静态库和场景归档到 project/design/prototype-v0，两个演示已更新引用。以上均未提交。
- 用户级独立 Node 26.15.1 + pnpm 11.25.0 已加入用户 PATH。新终端在 frontend 运行 pnpm.cmd dev。独立环境 lint、test（3 项）、build（严格类型检查）、e2e（Edge 1 项）通过，三维分包约 502 kB。WebGL 为示意，未接真实训练。
- 下一步：验证本机 ManiSkill、机器人资产与录像。按[接口缺口](../project/design/10-api-mapping.md)接入 Flask、SQLite 与假执行器，先核对 Live 的提交、状态、增量事件和停止。再做 Reach PPO 与 V2 评测。真实服务未联调，禁止把模拟数据写成实验结果。

## 历史记录（旧路径和旧待办仅供追溯）

# 交接文档：gradu_repo（2027 届本科毕设 · 具身智能/机器人方向）

## 当前开题版本 v2.5.1

[Word](../proposal/proposal-v2.5.1/proposal-Xin-Hao-2022211099.docx) 使用 18 个 SEQ 域与 19 个 REF 域，全选更新两次。7 页，第 3 页有一字换行差异。LaTeX 使用文献键与自动编号，已在内置编辑器编译。两版保留各自原文，Word 的 [5]、[6]、[7] 已拆开，LaTeX 保留合引。

## 旧开题版本 v2.5

[Word](../proposal/archive/versions/proposal-v2.5/BUPT-Proposal-v2.5.docx) 和 [LaTeX](../proposal/archive/versions/proposal-v2.5/proposal.tex) 已写入确认后的长版正文，保留 18 条参考文献与三张图，恢复甘特图。Word PDF 7 页，LaTeX 内置编译通过。旧目录中另有同名文件，使用独立 v2.5 目录。

## 旧开题版本 v2.4

[Word](../proposal/archive/versions/proposal-v2.4/BUPT-Proposal-v2.4.docx) 以 WPS 自动备份恢复的“一、研究背景和问题”“二、国内研究现状”版本为准，图 3 更新为工作台截图。[原始备份](../proposal/archive/versions/proposal-v2.4/original-backup/recovered-original.docx) 原样保留，勿覆盖。LaTeX 由恢复原文重建，已编译通过。Word 预览 6 页，签字栏独占末页。

## 旧开题版本 v2.3

[Word 排版定稿](../proposal/archive/versions/proposal-v2.3/BUPT-Proposal-v2.3-layout-final.docx) 与同名 PDF 共 5 页，采用已有 v2.3 草稿正文、RoboEval 原型截图和可编辑甘特图。v2.2 与原草稿保留，LaTeX 未同步。

## 工作台原型与目录整理

[项目说明](../project/README.md) 和 [开题入口](../proposal/README.md)。前端 v0.1 已在 Edge 验证，数据为示例，后续接入 Flask 与仿真服务。初稿至 v2.5 已归档，v2.2 仅保留实体目录，各稿见[v2.2 目录](../proposal/archive/versions/proposal-v2.2/)。

## 旧开题版本 v2.2

[LaTeX 表格稿](../proposal/archive/versions/proposal-v2.2/proposal.tex) 按 v2.1 目录中的 Word 提交稿排版，正文见同目录body.tex。运行 pwsh -NoProfile -File proposal/archive/versions/proposal-v2.2/build.ps1，PDF 6 页。姓名沿用原表“辛灏”，与任务书“辛灝”有差异，提交前确认。

## 开题版本 v2.1

[工程实践类修订稿](../proposal/archive/versions/proposal-v2.1/build/proposal.pdf) 共 12 页，正文五章，新增架构图与路线图，原型移至附录。按用户要求修改封面，原任务书勾选研究设计类，提交前需核对。旧版保留。仓库根目录运行 pwsh -NoProfile -File proposal/archive/versions/proposal-v2.1/build.ps1。

## 开题版本 v2.0

[新版报告](../proposal/archive/versions/proposal-v2/build/proposal.pdf) 共 15 页，PDF 第 7–8 页新增三幅预期界面。旧版 6 个文件哈希均未改变。后续按[版本记录](../proposal/archive/versions/proposal-v2/README.md)独立建目录。界面为原型，尚无真实训练结果。

## 重新开题初稿 v1.0

旧稿及补占位符计划失效。新稿见[开题报告](../proposal/archive/versions/proposal/proposal.tex)和[研究底稿](research-notes.md)。已选摩擦泛化主线与评测稳定性分析。Tectonic 离线编译 13 页，18 条引用。24 篇本地 PDF 已提取并抽查重点段落，另 4 篇核对摘要并重点检查动力学随机化实验。Zotero 本地接口拒绝连接，尚未完成逐篇精读。显卡实测 RTX 5070 Ti Laptop 12227 MiB。下一步核对学院模板、文献全文与模型资产。未启动训练或购置真机。

## 2026-12-19 · 域随机化复现 Phase 1

- [实验入口](../../../01_Engineering/Reproductions/06_Embodied_AI/Domain-Randomization/f-1_doman_rendomization/README.md) 现位于工程区。独立环境重建与复验为历史记录。
- 在实验目录执行 `.\.venv\Scripts\python.exe -m scripts.check_environment` 已通过。两张 224×224 图像及质心已核对，RTX 5070 Ti Laptop 完成一次小型卷积网络参数更新。结果在本地 results/20261219-180354-420921/，不入库。
- 下一步 Phase 2 配对生成固定外观和域随机化数据。尚未训练正式定位模型或做真实迁移测试。下方为原开题交接记录。

> 本文件由 DSH 会话迁移生成（2026-12-10），用于在 Codex 中快速恢复上下文。
> 原始流水见同目录 `handoff-appendix-sessions.md`（机器生成的逐轮摘要）。
> **请把它当作“当前状态快照”而不是历史记录**：过期信息直接改这里。

## 1. 项目是什么

- 仓库：`D:\Projects\gradu_repo`（Windows 本地，非 WSL）。
- 课题方向：具身智能 / 机器人学习（VLA、模仿学习、sim2real、skill 表征等）。
- 阶段：开题（proposal）已出骨架，尚未进正文实验；目标是“足够引用数量的文献 + 可交的开题报告”。

## 2. 已完成（可直接复用，不要重做）

| 产出 | 位置 | 状态 |
| --- | --- | --- |
| 任务书要求拆解 + 底线/完善/完美三档完成度 | `D:\Projects\gradu_repo\assignment-analysis.doc` | 完成（OOXML 格式，可当 .docx 打开） |
| 已有论文盘点（5 篇）+ 12×5 覆盖矩阵 + 缺口 | `D:\Projects\gradu_repo\embodied-coverage.md` | 完成 |
| 补充文献 20 篇 + 清单（19 篇 PDF 全文、1 个开源项目） | `D:\Projects\gradu_repo\embodied-required\references.md` | 完成 |
| 下载过程与坑（Schannel 失败 → Python/OpenSSL 成功） | `D:\Projects\gradu_repo\embodied-required\README.md` | 完成 |
| 质量核对记录 | `D:\Projects\gradu_repo\delivery-checklist.md` | 完成 |
| 开题报告 LaTeX 源（ctexart，6 章 + 25 条参考文献，9 处【待补】标红） | `D:\Projects\gradu_repo\proposal\proposal.tex` | 可编译出稿 |
| 开题报告 PDF（15 页 A4，封面/目录/正文/附录 A、B） | `D:\Projects\gradu_repo\proposal\build\proposal.pdf` | 完成 |
| 开题报告说明（结构、编译方法、待补清单） | `D:\Projects\gradu_repo\proposal\README.md` | 完成 |

## 3. 环境现状（本机实测，迁移后别假设还在）

- **没有安装 TeX 发行版**：`proposal.tex` 目前无法本机编译；PDF 是先前用别的方式产出的。要自己编译需先 `winget install MiKTeX` 或 `texlive`，且 LaTeX Workshop 的自动编译已被显式关闭（`"latex-workshop.latex.autoBuild.run": "never"`，Windows 用户 settings + WSL Machine settings 两处）。
- VS Code 双端已装 `james-yu.latex-workshop` 10.20.1；离线 VSIX 留在 `D:\Projects\gradu_repo\_work\vsix\`。
- PDF/DOCX 处理依赖 **DSH 自带 Python**（`C:\Users\ELESM\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`，3.12.14，含 python-docx/openpyxl/xlsxwriter/Pillow/lxml）。**Codex 侧没有这个解释器**，脚本里的绝对路径会失效——迁移后改用系统 Python 或 `uv`，并补装同样的库。
- 辅助脚本在 `D:\Projects\gradu_repo\_work\`：`read_docx.py`、`pdf_text.py`、`papers.py`、`gen_cards.py`、`gen_doc.py`（生成文献卡片/文档）；换解释器时保留即可。

## 4. 未完成 / 下一步（建议按顺序）

1. 补 `proposal\proposal.tex` 里 9 处【待补】（每处都标红了，搜 `待补` 即可）。
2. 决定是否本机装 TeX：不装就继续用现成 PDF 交，装了就恢复自动编译并重出 PDF。
3. 正文写作前，把 `embodied-coverage.md` 的缺口逐条对应到 `proposal.tex` 的参考文献（当前 25 条，目标数量以任务书要求为准）。
4. 需要新文献时，沿用 `embodied-required\README.md` 里验证过的下载路径（Python requests + 代理），不要再用 PowerShell 直连（Schannel 会挂）。

## 5. 在 Codex 里怎么接着干

```powershell
cd D:\Projects\gradu_repo
codex
```

首条消息建议：

> 读 `docs/handoff.md`（本文件）和 `proposal/README.md`，然后列出 `proposal.tex` 里所有【待补】的位置和各自缺什么，不要改文件。

- 本仓库的长期约定写进仓库根 `AGENTS.md`（Codex 会自动读）；本文件只放“当前状态”，状态过期就改它，别写进 AGENTS.md。
- 本机 Codex 是桌面版，沙箱为 `elevated`，写 `D:\Projects\gradu_repo` 与写 `D:\Documents` 一样需要授权，属正常。

## 2026-12-24 · Mini-LeWM
[独立环境与入口](../project/Mini-LeWM/README.md) · [已执行报告](../project/Mini-LeWM/Mini-LeWM.ipynb)。本地 .venv 通过 nbclient 执行 6 个代码单元，RTX 5070 Ti Laptop，结果目录 20261224-145421-160134。第十步误差高于保持原位。未做官方基准复现。四份 PDF 在 papers，用户自行导入 Zotero，未改开题正文。下一步可比较多步训练与单步训练。

## 2026-12-24 · Zotero 课程库已录入
[本机入口](Zoterocourse-index.md)。本地 API 回读确认 147 个父条目（新增 129，复用 18），31 个专题、24 条毕设交叉映射核对通过。8 个独立 PDF 已挂回父条目，含 LeWorldModel。共 26 篇有 PDF，121 篇仅题录。毕设必读 10 篇，当下学习与复现 5 篇，动态搜索按同名标签筛选。不要再次导入备用 RIS。下一步按学习队列补充可用全文。
