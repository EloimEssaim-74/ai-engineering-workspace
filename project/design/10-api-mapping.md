# 10 页面与接口映射

V2 契约新增 GET /runs/{id}/events/stream。Rust 将已落库 Event 转为 SSE。现有 Live Provider 仍调用 after 补读，未接入订阅；本机暂停、恢复尚无 Web 路由。Python 只返回执行事实，不持有浏览器会话。
相对 [OpenAPI](openapi.json) 基址 /api/v1。以下是正式版映射，HTML 原型未请求服务。

| 页面动作 | 接口 | 异常处理 |
|---|---|---|
| 能力与实验 | GET /capabilities、POST /experiments | 不兼容显示原因 |
| 审核 | POST /releases、POST /releases/{id}/reviews | 403 收起操作，409 刷新版本 |
| 提交 | POST /runs | 同一意图复用请求键，422 标注字段 |
| 历史与恢复 | GET /projects/{id}/runs、GET /runs/{id} | 忽略旧修订，404 返回列表 |
| 监控 | GET /runs/{id}/events、GET /runs/{id}/events/stream、GET /runs/{id}/preview | 按 seq 去重，独立重连视频 |
| 停止 | POST /runs/{id}/stop | 202 后继续查询直至终态 |
| 产物 | GET /runs/{id}/artifacts、GET /artifacts/{id} | 暂无产物显示空状态 |

缺口包括登录与成员、项目列表、文件修订、版本查询、设备资源、产物类型和评测指标明细。接入前补契约，不从页面名称猜测权限。开发顺序为外壳、实验、运行、日志、真实训练、检查点、评测、预览、协作。
