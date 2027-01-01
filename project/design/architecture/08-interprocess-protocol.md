# 接口与通信协议

[A11–A16](atlas.md) · [REST 契约](../openapi.json) · [进程样例](../05-communication.md)

|边界|已验证范围|V2 目标|
|---|---|---|
|Vue → Rust|Live Provider 具备 HTTP 调用代码，尚未服务联调|保留 /api/v1 的 12 条原路径，增加 GET /runs/{id}/events/stream|
|Rust → Python|JSONL v1，单次 run_id 与 attempt_id 相同，数字 command_id|拆分身份，固定快照引用，扩展字段需双方协商|
|Python → Rust|ready、metric、heartbeat、ack、finished、error|按 attempt_id 与 worker_seq 去重，分配 Run 内 seq，提交后再发布|
|Rust → Vue|现有 after 游标查询|同一 Event JSON 作为 SSE data，id 为十进制 seq。重连用 Last-Event-ID，首次用 after，缺口用 HTTP 补齐|

相同游标只接收严格更大的序号。重复事件丢弃，缺号暂停推进游标。订阅时验证项目成员身份，撤权关闭连接。慢客户端断开后补读，媒体独立限速。暂停仅属执行端 phase，Run 仍占槽。未定义 Web 暂停路由。V3 远端 gRPC 承载租约与控制，WebSocket 仅在双向场景同步需要时引入。

[返回架构目录](README.md)
