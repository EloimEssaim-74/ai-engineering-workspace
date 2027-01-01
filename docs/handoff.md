2027-01-01 M00 已建独立仓库与模块分工。Go 可恢复任务服务为拟议方案。尚无依赖、代码和测试结果，未复测 t04。M01 先检查 Go 与 race 工具链，在 docs/api.md 定义 Submit/Get、幂等键范围与冲突响应，再建 go.mod、internal/rpc 并发测试和 cmd/server 入口。目标 go test -race ./... 待验。

## 2027-01-01 规划补充

[开发入口](../DEVELOPMENT.md) 和 [分阶段验收](plan.md) 已补齐。M03 先验证单协调器多 worker，M04 只验选举，M06 复制与切主为可选扩展。下一步仍为 M01，协议传输方式与 Go 模块路径待定。尚未执行功能或性能测试。
