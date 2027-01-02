2027-01-01 M00 已建独立仓库与模块分工。Go 可恢复任务服务为拟议方案。尚无依赖、代码和测试结果，未复测 t04。M01 先检查 Go 与 race 工具链，在 docs/api.md 定义 Submit/Get、幂等键范围与冲突响应，再建 go.mod、internal/rpc 并发测试和 cmd/server 入口。目标 go test -race ./... 待验。

## 2027-01-01 规划补充

[开发入口](../DEVELOPMENT.md) 和 [分阶段验收](plan.md) 已补齐。M03 先验证单协调器多 worker，M04 只验选举，M06 复制与切主为可选扩展。下一步仍为 M01，协议传输方式与 Go 模块路径待定。尚未执行功能或性能测试。

## 2027-01-01 · M01 契约设计（本轮，工具链阻塞）

- 范围：用户仅批准 M01（RPC Submit/Get、并发同键同载荷、异载荷冲突、取消有界退出、race）；M02/M03 不计入本轮验收，也未启动。
- 基线：M00 脚手架 13 个文件已本地提交为 `7b6186b`（`docs: record M00 scaffold baseline`，root commit），随后建 `feat/m01-rpc` 并在该分支工作；未推送，Git 身份与既有暂存未改动。
- 契约：[api.md](api.md) 已落盘。HTTP/1.1 + JSON（仅 Go 标准库、仅回环），模块路径 `distributed-backend`，M01 只落 `internal/rpc/**` 与 `cmd/server/**`；幂等键为单进程实例内全局命名空间、按字节精确比较（1–128 字节）；同键同载荷返回同一 `task_id`（`created:false`），同键异载荷 `409 IDEMPOTENCY_CONFLICT` 且不改写原任务；未知/非法 ID `404 TASK_NOT_FOUND`；取消在提交点前返回 `ctx.Err()` 不写入、提交后不回滚，等待争用键须可被唤醒并在 1 秒内退出。完整请求/响应、错误码表与验收清单见该文件。
- 工具链实测（受限只读）：`go version`、`go env GOOS GOARCH CGO_ENABLED CC`、`gcc --version` 均因 `go`/`gcc` 命令不存在而失败（Windows PowerShell CommandNotFoundException，无原生退出码；探测进程 exit 1）。Go 官方 MSI 与 MSYS2/WinLibs GCC 均未安装。
- 阻塞与状态：工具链和 race 未就绪，按停止条件停在契约阶段。**未创建 `go.mod`、`go.sum`、任何源码或测试**；`go test ./...`、`go test -race -count=10 ./...`、`go vet ./...` 尚未执行，M01 未实现、未测试、未通过。
- 未提交归属：`docs/api.md`（新增）与 `docs/handoff.md`（本段）位于 `feat/m01-rpc` 工作树，属本轮任务、尚未提交；其余文件保持基线 `7b6186b`。
- 下一步：待用户确认由用户本人安装或授权总控安装 Go 官方 Windows MSI + MSYS2 `mingw-w64-x86_64-gcc`（或 WinLibs MinGW-w64）；属系统环境变更，未获确认前不安装、不改 ACL。就绪后先验证 `go version`、`go env GOOS GOARCH CGO_ENABLED CC`、`gcc --version` 并记录退出码，再建 `go.mod`/`go.sum`、`internal/rpc/**`、`cmd/server/**`，跑通 `go test ./...`、`go test -race -count=10 ./...`、`go vet ./...` 后更新本文件、save、release。若 race 不可用则停在契约阶段。未新增外部依赖或系统服务。

## 2027-01-01 · M01 实现与验收通过（工具链就绪后）

- 范围与边界：用户仅批准 M01；本轮实现单进程内存协调器与 HTTP/JSON 适配，未创建 `internal/storage`、`internal/scheduler`、`internal/raft` 代码，未开 M02/M03。进程退出即丢失全部任务与键映射；无持久化、无 worker 租约/重派、无选举、无吞吐/p95 数字，不据此宣称 M02/M03 或性能目标完成。
- 工具链（用户 m00231 要求重试；安装已下发并生效，exit 0）：`go version` → `go version go1.27.5 windows/amd64`；`go env GOOS GOARCH CGO_ENABLED CC` → `windows`、`amd64`、`1`、`gcc`；`gcc --version` → `gcc.exe (Rev9, Built by MSYS2 project) 16.2.0`。设备 Windows 10.0.26300 x64。
- 实现（均在工作树，按路径提交到 `feat/m01-rpc`）：
  - `go.mod`：`module distributed-backend`、`go 1.27.5`；无第三方依赖，无 `go.sum`（`go mod tidy -diff` exit 0，无差异）。
  - `internal/rpc/service.go`：`Service` 接口（`Submit(ctx context.Context, key string, payload json.RawMessage) (SubmitResult, error)`、`Get(ctx context.Context, taskID string) (Task, error)`）与 `NewService()` 内存实现。`coordinator` 以互斥锁原子完成“检查键绑定 → 写入任务/绑定”；同键并发用每键 `inflight` 通道等待，等待用 `select` 响应 `ctx.Done()`。幂等键 1–128 字节、按字节精确比较、单进程全局命名空间；`task_id` 为 16 字节 `crypto/rand` 的 32 位小写 hex；`status` 仅 `pending`。负载相等按解析后 JSON 值比较（对象键序/空白忽略、数组顺序敏感、数字按字面量 `json.Number` 比较，`1`≠`1.0`、`100`≠`1e2`）。取消：开始前/提交点前返回 `ctx.Err()` 不写入；提交后不回滚；等待争用键可被 `ctx` 唤醒。
  - `internal/rpc/http.go`：`NewHandler(svc Service) http.Handler`；`POST /v1/tasks`、`GET /v1/tasks/{task_id}`；请求体必须恰为 `idempotency_key` 与 `payload` 两个精确字段；响应/错误码按 `docs/api.md`（400 `INVALID_REQUEST`、404 `TASK_NOT_FOUND`/`NOT_FOUND`、405 `METHOD_NOT_ALLOWED`、409 `IDEMPOTENCY_CONFLICT`、500 `INTERNAL`）；`Content-Type: application/json; charset=utf-8`。
  - `cmd/server/main.go`：`-addr`（默认 `127.0.0.1:8080`）、信号触发的优雅停机（5s）、绑定失败返回错误由 `main` 打印 `server:` 并以 1 退出、停机后释放端口。
  - 测试（18 个函数：`internal/rpc` 16 个、`cmd/server` 2 个）：`internal/rpc/submit_test.go`、`internal/rpc/http_test.go`、`cmd/server/main_test.go`。覆盖 100 并发同键同载荷（核心服务与 HTTP 两条路径）、64 并发异载荷恰一胜者、负载相等规则、键/payload 校验、未知 ID、开始前取消不写、等待中取消 <1s 且有界、提交后取消不回滚、HTTP 路由/方法/错误码/非法请求表、端口占用第二实例失败且原实例可用、停机后端口可重新绑定。
  - `docs/api.md`：更新状态为已实现并通过本机验收，修正 `lease` 拼写；契约语义与错误码未改动。
  - 证据：`results/20270101_m01_01/`（原始日志，已忽略未跟踪）与 `results/20270101_m01_01.md`（脱敏摘要，跟踪）。
- 实测（2027-01-01，`GOCACHE` 指向工作区内可写目录；先 `go clean -testcache`）：
  - `go test ./...` → exit 0：`ok distributed-backend/cmd/server 0.843s`；`ok distributed-backend/internal/rpc 0.640s`。
  - `go test -race -count=10 ./...` → exit 0：`ok distributed-backend/cmd/server 1.837s`；`ok distributed-backend/internal/rpc 2.494s`（race 检测器实际运行，18 个测试 × 10 轮）。
  - `go vet ./...` → exit 0（无输出）；`gofmt -l .` → exit 0（无输出）；`go test -list ".*" ./...` → exit 0 列出 18 个测试；`go mod tidy -diff` → exit 0（无差异）。
  - 环境失败样例（已解决，不是行为断言失败）：首次 `go test ./...` 因受限沙箱拒绝默认构建缓存目录而 exit 1（`failed to initialize build cache ... Access is denied`）；改用工作区内 `GOCACHE` 后通过，未改 ACL、未关 CGO、未改平台。
- 验收结论（仅 M01，本机证据）：[docs/api.md](api.md) §8 六项均有对应实现/测试/日志 → M01 通过；不推定个人掌握，不推定 M02/M03。
- 遗留/未知：未做独立第三方代码审查；未测超出契约 100 并发的更大规模与长时间运行；错误 `message` 措辞不作契约；契约声明不在保证范围的“负载对象内重复键”未专门处理；未改根交接与 Vault 首页，待汇总事项交 CTRL。
- 下一步：本轮只完成 M01；是否进入 M02（`internal/storage` 持久化与崩溃窗口，单机对照 t04）需用户批准。本轮结束后 relay `save` → `release`；变更本地提交、不推送。

## 2027-01-01 · M02 工程 C 通过，待 CTRL 汇总

1. 测试与审查。核对发布点、取消、失败释放、恢复校验及 HTTP 回归。24 项、race、vet、t04 两项对照通过。[实测](../results/20270101_m02_01.md) 含失败重试记录。
2. Git。feat/m02-recovery 基于 2836332，代码 70f31dc，文档另提。仅本地，未操作远端。
3. README 与 DEVELOPMENT 已更新。本节兼作变更记录。
4. 本仓交接在此。分区与根交接交 CTRL 合并。
5. 任务池、看板和 Sprint 请 CTRL 登记 M02 通过，M03 未启动。
6. Vault 首页与知识卡交 CTRL 汇总。助手实现，个人 D 待独立解释、实现和迁移。
7. Zotero 与课程无新增阅读或交卷，不更新进度。
8. 简历证据限定为 100 并发同键一次创建、进程恢复和故障测试，无吞吐或高可用结论。
9. 技术债为全量扫描、孤立临时文件、外部单写约束、其他平台与断电未验。
10. 下一任务待派工。M03 先约定执行轮次、租约、过期重派、恢复后旧结果拒绝及持久状态转换。见 [设计](storage.md)。
11. 接口影响。M01 HTTP 保持兼容，默认目录 tasks.db，-data 可指定专用目录。[API §9](api.md) 说明取消及恢复边界。
12. 摘要。不可变任务记录同时持久化键映射，校验失败拒绝启动。无阻塞。未实施 worker、Raft 或复制。

## 2027-01-02 · P03-M03-A 设计评审，等待用户决策

从本地 main fa5aba5 建 docs/m03-a-review。已核对 M02 历史 full.log 24 项、race 四包、vet 空日志与摘要退出码、t04 两项。本轮只进行文档自审、链接与 Git 范围检查，未重跑 Go 或 t04，未实施调度，不代表 M03 工程 C 或个人 D 通过。

- [设计](m03-design.md) · [协议](m03-protocol.md) · [故障矩阵与实施计划](m03-test-plan.md)。现有 API、创建记录、存储核心和 Worker 均未更改。
- 待用户确认 D1 新根离线迁移与不可变事件，D2 单槽拉取、10 秒租期、3 秒续租、60 秒硬上限，D3 v1 创建视图与 v2 状态查询分离，D4 重启升代且旧回执通过只读查询核对。
- 代价与待验项为事件数增长、同步写入延迟、旧客户端对 pending 的理解、跨平台文件语义。下一步仅在批准后从 B1 假钟与状态机用例开始。
- CTRL 待汇总为设计待审，不更新业务验收或简历数字。根交接、看板和 Vault 由 CTRL 汇总。课程、Zotero、性能测量和业务发布不适用。

## 2027-01-02 · M03 B1–B4 本机工程 C 通过，待 CTRL 总验

- D1–D4 已获批准，实施分支 feat/m03-scheduler 基于 b5ff12d（M02 fa5aba5）。代码提交 2de0078。保留 M02 默认模式与 24 项测试，新增 22 项顶层测试函数。最终普通、race、vet 均退出 0。F01–F13 行为证据及注入层次见 [矩阵](m03-test-plan.md)、[实测](../results/20270102_m03_01.md)。
- 真实进程两次 Worker 失联均重派至 attempt=2。Coordinator 强制终止后从 epoch=1 提升至 2，回收运行授权，旧结果不能覆盖，已有 Completed 保留。六个事件发布窗口通过。并发完成、续租扫描在 Race 下验证，迁移 v1 保持 ID 及冲突判定。
- README、DEVELOPMENT、API、存储与设计文档已更新。无需 Docker，无用户部署步骤。目录独占是运维前提，事件与内存全量增长，未验证断电、跨平台、实际远程 Worker、复杂负载或外部副作用；迁移 CLI 中断与恢复中再次断电未单独强杀，见测试矩阵。运行原始日志仅本地。
- 审查与 Git：按路径提交、检查差异；未操作远端。简历证据只可写本机双 Worker 故障重派、代次隔离及 46 项自动化测试，不使用未实测性能数字。
- 工程 C 本轮本机通过，个人 D 待独立解释、实现与迁移。请 CTRL 汇总任务池、看板、Sprint、工程/根交接、Vault 首页及知识卡；未涉及课程或 Zotero，无新增学习认定。技术债见上。下一步等待正式派工 M04，仅独立选举实验；未编写 Raft、多协调器或多副本代码。
