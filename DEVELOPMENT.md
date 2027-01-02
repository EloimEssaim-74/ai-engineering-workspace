# 开发入口 · P03
## 1. 项目定位与边界
单协调器提交与查询。只验进程故障，存储目录由一个进程独占使用。
## 2. 当前阶段与状态
M01 为历史证据，回归已实测。M02 已实测。M03 计划中。
## 3. 环境与快速开始
Go 1.27.5，race 需要 CGO 与可用 C 编译器。无第三方模块。按 [README](README.md) 启动。默认缓存不可写时将 GOCACHE 指向本机可写的独立缓存目录。
## 4. 目录、入口与写入边界
cmd/server 装配，internal/rpc 协调，internal/storage 发布与读取，tests 做故障验证。按 [AGENTS](AGENTS.md) 和局部规则限定路径。只对临时目录做故障注入。
## 5. 架构、数据流与不变量
按键保留写入权，锁外同步并发布单条记录，锁内同时更新 ID 和键索引。恢复完成才监听。
## 6. 接口与错误语义
[API](docs/api.md) §9 定义跨重启范围。冲突 409，存储错误 500，损坏时启动失败。
## 7. 开发、验证与提交流程
在 engine 核对 relay show/history、Git 与版本后领取，分支开发，每步 save，检查 git diff --check 和暂存差异，按路径本地提交并 release。CTRL 独占远端。
~~~powershell
go version
go env GOOS GOARCH CGO_ENABLED CC
gcc --version
go test -count=1 -v ./...
go test ./...
go test -race ./...
go vet ./...
gofmt -l .
go mod tidy -diff
~~~
## 8. 测试、验收与证据矩阵
cmd/server 覆盖真实入口重启，tests 覆盖双窗口、断连和并发，internal/storage 覆盖损坏，internal/rpc 保留 M01 回归。见 [M02 实测](results/20270101_m02_01.md)。
## 9. 阻塞、待定与下一步
M02 无阻塞。M03 待定租约和执行轮次协议，先定义恢复后的拒绝规则。
## 10. 相关文档索引与变更记录
2027-01-01 从 M01 内存服务扩展至 [不可变记录](docs/storage.md)。见 [路线](docs/plan.md) 与 [交接](docs/handoff.md)。

## M03 实施说明

默认 M02 接口保持原样。显式 -schedule 接入 v2；[协议](docs/m03-protocol.md) 为详细契约，[设计](docs/m03-design.md) 描述事件恢复。[README](README.md) 提供初始化、离线迁移与运行命令。

本地测试使用 Go 标准库、临时目录、系统分配的回环端口。tests/TestRealWorkersFailureAndRestart 在临时目录构建真实 server 与 worker 二进制，并在执行窗口终止进程，运行约数十秒。go test -short 跳过这一真实进程实验，完整验收不得使用 -short。Race 运行测试二进制及进程集成测试，后者启动的普通 go build 子进程不带 race；期望更深入的进程内检测可另建 -race 二进制。无需 Docker。
