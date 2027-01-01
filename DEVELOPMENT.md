# 本机开发入口

从仓库根目录执行。当前为 M00，尚无 Go 模块。

1. 阅读 [交接](docs/handoff.md)、[路线](docs/plan.md) 和目标目录规则。运行 git status -sb -uall，区分个人改动和本轮文件。
2. M01 检查 go version、go env GOOS GOARCH CGO_ENABLED CC。记录 race 构建失败原因，普通测试不能替代竞态检测。
3. 先定 docs/api.md 与模块路径，再建 go.mod。先写 internal/rpc/submit_test.go 的并发重复与冲突用例，再实现内存服务、RPC 适配和 cmd/server。提交前取消不写入，提交后丢响应通过原键重试确认。
4. 有代码后在 PowerShell 依次运行以下命令，每项记录退出码。失败先保留最小复现。

~~~powershell
go test ./...
go test -race -count=10 ./...
go vet ./...
~~~

每阶段完成后检查 git diff --check、git diff --cached --check 和未跟踪文件。首次授权提交后按 feat/m01-rpc 等短分支推进。交接写明变更路径、实测命令、失败、待验和下一步。课程 lab 和项目测试分开存证。