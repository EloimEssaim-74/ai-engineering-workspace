# 09 Vue 前端工程设计

Vue 3、Vite、TypeScript、Router、Pinia、ECharts、Three.js。保留当前页面与交互，模块图表示目标依赖。

```mermaid
flowchart TB
 Router["Vue Router"] --> Portal["管理平台"] & Studio["实验工作台"]
 Portal & Studio --> Store["Pinia · 项目 / 草稿 / 运行"]
 Store --> Provider{"数据源"}
 Provider --> Demo["Demo 内存"]
 Provider --> Mock["Mock 固定样本"]
 Provider --> Live["Live · OpenAPI 类型客户端"]
 Live <-->|HTTP / SSE| Rust["Rust 服务"]
 Store --> Charts["ECharts"]
 Studio --> Media["视频回放 / Three.js"]
 Media -->|授权媒体| Rust
```

组件层 PortalShell、WorkbenchShell 组合 Explorer、SceneViewer、DraftEditor、Inspector、RunControls 与 OutputPanel。布局尺寸属于界面状态，配置草稿按项目隔离，运行状态来自服务。切换项目销毁订阅、预览和图表实例。跨页状态使用 Pinia。

组件只调用服务接口。Mock 提供可重复测试，Demo 在 sessionStorage 保存示例，Live 连接 HTTP。Live 失败不得回退到模拟成功。V1 先实现提交与假执行器、状态恢复、事件曲线，再接真实 Reach。V2 加入权限与媒体。


[实际入口](../RoboEval/frontend/src/main.ts) · [分层、恢复与资源释放](architecture/07-vue-frontend.md)
