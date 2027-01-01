# Codex 与 DeepSeek Harness 共用交接协议

在 Windows 同一份 D:/Workspace 打开工程，主入口为 01_Engineering/Projects/engine。若客户端未自动读取 AGENTS.md，首条指令使用下面这段。

> 先读 D:/Workspace/AGENTS.md、01_Engineering/Projects/engine/AGENTS.md 和其 00_control/relay.md。对目标仓运行 relay.ps1 show 和 history，读项目交接，报告当前任务、证据、Git 边界与下一步。仅接手时保持只读，收到开始再按协议领取。

## 每次新会话、压缩上下文或换模型
1. 工作目录显式设为 engine。依次读根、分区、总控、仓库和目标目录的 AGENTS.md，以及总控 decisions、handoff、dashboard、当前 Sprint、项目 README、docs/handoff.md、计划与锁文件。根规则指定的“接手”流程仍完整执行。运行 ./manage.ps1 validate 和 git 子命令。P05 在 gradu_repo 管理 Git，源码 project/RoboEval。CTRL 管理共享文件和调度，其余 P01–P05 只管各自仓库。
2. 对目标仓运行 show 和 history，核对 git status -sb、git diff、git diff --cached、最近提交和未跟踪文件。按最近 save/release 的任务编号回查实际文件、测试日志、分支与交接。计划不能证明完成，冲突先只读核对。报告上次停点、未验项、下一条命令及文件级计划。
3. 仅在获准开发后领取。每个会话使用不同 owner，填写 show 的最新版本号。不同仓可并行，同仓单写。总控、项目各自领取，跨仓按 CTRL、P01 至 P05 顺序。子代理仅由持有人分配互斥路径，不能提交、转交、改公共接口。写入前检查 owner 与版本，失败即停写。无后台轮询。

## 命令示例
以下版本号仅示意，以各次实际输出为准。使用 PowerShell 7，在 engine 执行。

~~~powershell
./relay.ps1 show P01
./relay.ps1 history P01
./relay.ps1 claim P01 --owner codex-a1 --rev 0 --note 'M01 | tests/test_value.py | 先写共享节点用例'
./relay.ps1 save P01 --owner codex-a1 --rev 1 --note 'M01 | 用例已落盘 | 测试待跑 | 下一步 unittest'
./relay.ps1 release P01 --owner codex-a1 --rev 2 --note 'M01 | 文件与证据见 docs/handoff.md | 未提交 | 下一步运行 unittest'
./relay.ps1 show P01
./relay.ps1 claim P01 --owner dsh-b1 --rev 3 --note 'M01 | 已核对暂存区和交接 | 继续运行 unittest'
~~~

## 持久化与恢复
- 任务开始写明目标、范围、验收、用户保留部分。每个小步、测试后、换端前先保存编辑器文件，追加 save。说明任务号、进度、决策、变动路径、命令与退出码、证据位置、未提交归属、阻塞、下一条命令。不得写密钥或私有数据。首条 claim 不覆盖上一条交出记录，必须读 history。
- 切换前停掉写入任务，核查未保存缓冲区和子代理，先更新项目交接及适用的总控记录，按 done.md 收尾。完成本任务范围的本地提交后最后 release，未完成可交出但必须列出在途内容。交出后原端停止写入。跨端继续同一周计划与里程碑，工程 C 与个人 D 分开记录。试验失败保留原证据。
- 交出后 Git 或规则变化会阻断 claim。核查来源后原持有人用 reconcile 加说明重新持有，再 save、release。意外中断不超时抢占。原端不可恢复时先确认已停写并获用户授权，由恢复者以记录中的原 owner 执行带恢复者身份与原因的 save（已交出则 reconcile），核对差异、release 后以新身份领取。不得删除数据库、自动 stash、reset、clean 或覆盖工作树。
- .relay/events.sqlite 仅本机共用，按仓追加事件，时间 UTC，rev 全局递增。记录工作树指纹和说明，不保存文件正文。忽略文件、未保存内容、外部服务及未遵守协议的工具不受保护。不可跨副本当作锁。交接文档与本地 Git 保留持久证据。数据库缺失却有在途记录时先查明原因，禁止从零抢占。

## Git 与管线
主代理可在已授权范围建分支、按路径暂存和本地提交。先读已有差异，禁止 git add .、全量提交或夹带既有暂存。混合修改不能分离时保持现场并登记。推送、发布、强推、重写、破坏性回退、付费、重大架构和削减核心目标另询。用户已明确授权：GitHub 总远端库只由总控主代理管理，每日由总控先拉取远端，验证项目成果后再提交、合并和推送；其余主会话与子代理不操作 GitHub 远端。详见 [GitHub 总远端库工作流](git-workflow.md)。强推、重写历史、删除远端分支与破坏性回退仍需确认。核心任务用户独立实现，未验不勾选。周计划与里程碑、十二项收尾见 decisions.md 和 ../06_shared/standards/done.md。
