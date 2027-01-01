# RoboEval · 架构基线 02

[迁移报告](architecture/00-technology-migration.md) · [架构导航](architecture/README.md) · [20 页图集](architecture/atlas.pdf) · [Mermaid 源图](architecture/atlas.md)

[浅色前端演示](prototype/index.html) · [产品](06-frontend-product.md) · [视觉](07-design-system.md) · [工作台](08-workbench-design.md) · [工程](09-frontend-architecture.md) · [API 映射](10-api-mapping.md)。[Dragonfly](dragonfly/index.html) 和浅色演示依赖 prototype-v0 归档资源。正式工程见 [Vue 前端](../RoboEval/frontend/README.md)。下表保留首版交付边界。范围到 V1/V2 实验主链的接口设计。没有可部署的服务。V3/V4 仅定义扩展方向。

| 设计阶段 | 成果 | 可用于论文 | 后续应留存的证据 |
|---|---|---|---|
| 需求 | [产品需求](01-product.pdf) · [TeX](01-product.tex) | 需求分析 R1–R4 | 任务书原件、验收记录 |
| 架构 | [总体架构](02-architecture.pdf) · [TeX](02-architecture.tex) | 系统设计 | 进程图、资源采样与选型对照 |
| 领域与模块 | [详细设计](03-domain-packages.md) | 类与包的职责 | 真实代码依赖、版本审核记录 |
| 数据库 | [数据设计](04-database.md) · [DDL](schema.sql) | ER 图、事务与一致性 | 迁移记录、并发实测日志 |
| 通信 | [协议](05-communication.md) · [OpenAPI](openapi.json) | 时序图和接口附录 | 脱敏请求、事件轨迹、恢复记录 |
| 验证 | [契约检查](check.py) | 设计验证方法 | 与后续服务集成测试分开归档 |

## 取舍记录

参考 [AWS ADR](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/welcome.html) 留下背景、决定及代价。参考 [Microsoft API 设计](https://learn.microsoft.com/en-us/azure/architecture/best-practices/api-design) 按资源组织 HTTP 接口，借鉴 [Google AIP-151](https://google.aip.dev/151) 用可查询对象跟踪长操作。此处使用本项目 Run，未实现 Google 的 Operations 服务。这些公开实践供选材，未套用企业内部流程。

| 编号 | 问题与决定 | 代价和重新评估条件 |
|---|---|---|
| D1 | 长训练跨越浏览器会话，202 返回 Run，执行独立进程 | 需监督进程和处理失联。V3 多执行器时重评通信 |
| D2 | V2 共享一台设备，SQLite 约束单槽 | 队头等待。V3 改为逐设备租约并做竞争测试 |
| D3 | 草稿可能在排队后改变，执行只读获批快照 | 多占存储，需建立引用保留策略 |
| D4 | 高频图像不进入业务事件，预览独立通道 | 增加编码开销。V3 评估状态同步渲染 |

## 工作队列与完成条件

1. V1 环境探针。记录解释器、驱动、资产和设备，验证重置、关节方向、接触和录像。基准环境通过不能代替 XLeRobot 通过。
2. V1 骨架。按包边界接入假执行器，验证重复请求、停止竞态和重启核对，再接 Reach PPO 短跑。
3. V2 毕业要求。接入 Push，完成两策略同条件各至少 20 回合，逐回合重算四项指标，保存 CSV、回放、耗时和资源记录。
4. V2 平台。双用户授权、外部项目和独立解释器、视频流、单槽排队，逐项做负面用例。冻结可部署版本。
5. V3 先验收仿真专家数据离线训练，换臂和换引擎可延期。V4 真机评测另行评审。

本机在仓库根用 Python 3.12 和 jsonschema 4 执行 python -B project/design/check.py。采用 SQLite 内存库和合成样例。检查范围不含 HTTP 网络、完整 OpenAPI 元规范、物理仿真或真实并发。TeX 使用 XeLaTeX 或 Tectonic，优先本机缓存字体，缺失时需完整 Fandol 字体包。

## 基线 02 复核与导出

2027-01-01 Windows 本机验证。工作目录 project/RoboEval。下列工具使用项目外层 _work 缓存，未更改前端或仿真依赖。

~~~powershell
pnpm.cmd --dir frontend contract
uv run --no-project --python 3.12 --with 'jsonschema>=4,<5' python -B ../design/check.py
uv run --no-project --python 3.12 --with openapi-spec-validator python -m openapi_spec_validator ../design/openapi.json
npm.cmd install --prefix ../_work/migration-tools --ignore-scripts mermaid@11.17.2 playwright-core@1.66.1
node ../design/render-atlas.cjs
tectonic --outdir ../design ../design/01-product.tex
tectonic --outdir ../design ../design/02-architecture.tex
~~~

导出依赖本机 Edge 与 TeX 字体。先生成图集再编译总体架构，第二页内嵌 A01。此次使用本机 Tectonic 离线缓存，先在临时目录核对页面再更新 PDF。图集 20 页，产品 1 页，总体架构 2 页。

OpenAPI 3.1 格式检查、SQLite 内存库与载荷用例、13 条路径与页面映射、TypeScript 路径集合、8 种运行状态、10 条合法迁移、SSE 事件引用、架构与 ADR 相对链接均通过。前端 lint、3 项单测、类型检查与构建、1 项 Edge Demo 用例通过。未验证在线 SSE、鉴权、容器部署、分布式执行或训练性能。
