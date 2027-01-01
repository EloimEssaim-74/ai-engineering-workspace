# ADR 001 · Rust 控制核心

2027-01-01 · 已接受 · [迁移报告](../architecture/00-technology-migration.md)

## 约束与备选

原 Flask 仍停留在设计，Rust 已有本机监督器。

## 决定

由 Rust 统一授权、排队和终态判定，Axum、Tokio、SQLx 为首选候选。

## 代价与复审条件

增加 Rust 构建与异步维护成本。若阻塞任务影响连接响应，先隔离执行线程再评估拆分。
