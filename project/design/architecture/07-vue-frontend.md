# Vue 3 与 TypeScript 工程

[A07](atlas.md) · 以现有 [入口](../../RoboEval/frontend/src/main.ts) 和 [Provider](../../RoboEval/frontend/src/api/provider.ts) 为基线。保留 Vite、Hash 路由、Pinia、pnpm 锁、ECharts、Three.js 和视觉规范。

分层迁移次序为 api/generated.ts → HTTP 与事件客户端 → 用例服务 → Pinia 和 composables → 页面与组件。管理平台负责项目、版本、成员和资源；工作台持有当前实验、草稿、运行控制、曲线、视频和结果。运行事实从服务恢复，布局与草稿按用户和项目隔离。界面不保存 Python 路径或执行凭据。

进入运行页先取快照和历史事件，按连续 seq 建立订阅。切换路由取消旧请求、关闭 EventSource、销毁图表与渲染资源。丢弃旧 run_id 的迟到事件。Live 故障显示重连状态和最后确认时间，禁止回退 Demo。V3 可视化订阅按帧丢旧数据，评测记录仍完整保存。

[返回架构目录](README.md)
