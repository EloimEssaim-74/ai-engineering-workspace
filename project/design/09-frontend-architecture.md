# 09 前端工程设计
Vue 3、Vite、JavaScript、ECharts，复用 Three.js。当前 HTML 是原型，未创建 Vue 工程。路由建议 /projects、/projects/:projectId/workbench、/runs/:runId、/models、/devices。外壳保存用户和模式，项目路由保存资源选择，运行编号是恢复监控的依据。
 
组件层 PortalShell、WorkbenchShell 组合 Explorer、SceneViewer、DraftEditor、Inspector、RunControls 与 OutputPanel。布局尺寸属于界面状态，配置草稿按项目隔离，运行状态来自服务。切换项目销毁订阅、预览和图表实例。状态跨页共享后采用 Pinia。
 
组件只调用服务接口。Mock 提供可重复测试，Demo 独立内存示例，Live 连接 HTTP。Live 失败不得回退到模拟成功。V1 先实现提交与假执行器、状态恢复、事件曲线，再接真实 Reach。V2 加入权限与媒体。
