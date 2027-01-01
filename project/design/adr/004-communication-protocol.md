# ADR 004 · 按语义选择通信

2027-01-01 · 已接受 · [迁移报告](../architecture/00-technology-migration.md)

## 约束与备选

HTTP 游标已存在，长任务要求可恢复的实时事件。

## 决定

HTTP 控制、SSE 通知、JSONL 本地执行，媒体另传。

## 代价与复审条件

需处理重放与背压。跨节点再评估 gRPC，双向交互再评估 WebSocket。
