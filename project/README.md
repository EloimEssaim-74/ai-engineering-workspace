# RoboEval 工作台

[正式前端](RoboEval/frontend/README.md) · [Dragonfly 原型](design/dragonfly/index.html)

[首版设计资料与验证入口](design/README.md) · 需求、架构、领域与包、数据库、API 和进程通信。

[技术定向 v0.2](RoboEval-technical-direction.md) 记录 V1 至 V4 范围与决策。目标为三月交付 V2。以下说明仅对应当前静态原型。

[软件设计 v0.1](RoboEval-software-design.md) 定义版本审核、实验运行、模块接口与验收场景，尚未实现。

用 Edge 或 Chrome 直接打开 [design/prototype-v0/index.html](design/prototype-v0/index.html)，启用 WebGL。推荐 1600 × 960。依赖均在本地，无需安装包或启动服务。

- 顶部选择 Push 或 Reach，点击工作区名称查找文件。左侧切换目录、搜索、版本记录、运行、扩展、账户与设置。
- 中间可编辑示例代码，切换文件保留本次修改，刷新会重置。拖动场景旋转，滚轮缩放，右上角恢复视角或展开场景。
- 下方切换训练监控、策略评测、日志、终端与历史。评测页支持导出示例 CSV。右侧助手仅显示预设回复。
- 截图见 [训练](screenshots/01-training-workbench.png) 与 [评测](screenshots/02-policy-evaluation.png)。均为界面设计示例，不作真实结果引用。

前端为 HTML、CSS、JavaScript 和 ECharts 5.6.0（Apache-2.0）。Three.js r159（MIT）绘制简化机械臂，Lucide 图标许可见源码目录。未接入真实文件、Git、扩展、模型、命令执行、训练或 AI 服务。后续拟由 Flask 接收任务配置，SQLite 保存实验索引，文件存储权重及视频，按实验编号读取日志和评测结果。
