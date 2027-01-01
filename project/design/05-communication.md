# 05 API 与进程通信

[OpenAPI 3.1](openapi.json) 定义 13 条实验主链路径。基址 /api/v1。V1 本机单所有者，V2 使用受保护会话，局域网经 HTTPS，写操作检查来源及防伪令牌。登录、成员管理及编辑器属于独立边界，本契约从已认证主体开始。权限取自服务会话，客户端不能指定提交者。

## REST 用例

| 方法与相对路径 | 语义 |
|---|---|
| GET /capabilities | 返回当前允许的组合及不可用原因 |
| POST /experiments | 在授权项目下创建研究目标，201 |
| POST /releases、POST /releases/{id}/reviews | 管理员登记快照、解释器和入口，再对确切摘要批准或撤销，201 |
| POST /runs | 必传 Idempotency-Key，202 表示已接收。返回运行 ID、状态与修订号 |
| GET /projects/{id}/runs、GET /runs/{id} | 历史与当前快照。仅使用更高或相同修订号刷新 |
| POST /runs/{id}/stop | 重复请求返回当前状态，202 不保证已退出 |
| GET /runs/{id}/events?after=0 | 按 seq 升序取严格大于游标的最多 100 条，next 为最后序号，空页保持游标 |
| GET /runs/{id}/preview | V2 预览建议使用 MJPEG，响应含 boundary，慢客户端丢旧帧，断开不停止训练 |
| GET /runs/{id}/artifacts、GET /artifacts/{id} | 枚举授权产物，按 ID 下载。文件名与类型由服务输出，支持 CSV、视频和检查点 |

提交示例，ID 为占位值。参数须通过版本清单的白名单，禁止额外入口和命令。协议 ID 指向服务端预登记的不可变测试条件，执行前展开为快照。models 为不同的检查点产物 ID。

```json
{"type":"train","experiment":"e","release":"v","task":"reach","algorithm":"ppo","device":"cuda:0","seed":3,"parameters":{"learning_rate":0.0003}}
```
```json
{"type":"evaluate","experiment":"e","release":"v","protocol":"reach20","models":["m1","m2"],"seed":3,"parameters":{}}
```
```json
{"id":"r","status":"PENDING","revision":0}
```

401 未登录，403 操作未授权，404 无可见对象，409 请求键或状态冲突，422 配置、模型或版本不兼容，503 服务暂时繁忙。超时重发沿用原请求键。错误响应示例：

```json
{"code":"MODEL_MISMATCH","message":"检查点动作维度与环境不一致","request_id":"req1"}
```

## SSE 订阅

GET /runs/{id}/events/stream 提供 text/event-stream。data 为单个 Event 的 JSON，id 对应 seq。首次接受 after，重连时合法 Last-Event-ID 优先。检查成员身份；连接终止不停止实验。原 JSON 分页接口继续保留。

## 控制与数据通信

下文为 V2 目标。M02.9 已支持额外的 pause、resume、ack，当前发数字 command_id、固定 task 与 seed，尚无任意 spec_ref 加载。详见[协议差异](architecture/08-interprocess-protocol.md)。

```mermaid
sequenceDiagram
 participant B as 浏览器
 participant A as Rust API
 participant D as SQLite
 participant S as 调度与监督
 participant W as 执行器
 B->>A: 提交及请求键
 A->>D: 创建运行与快照
 A-->>B: 202 和运行编号
 S->>D: 原子领取并创建尝试
 S->>W: launch
 W-->>S: ready / heartbeat / metric
 S->>D: 追加运行事件
 B->>A: 取快照并订阅 SSE
 A->>D: 按权限读取
 A-->>B: SSE 事件，缺口按游标补读
 opt 停止请求
 B->>A: stop
 A->>D: 记录停止意图
 S->>D: 读取意图
 S->>W: stop
 end
 W-->>S: finished 与清单引用
 S->>D: 确认退出后提交终态
```

V1/V2 使用本机子进程专用管道。UTF-8 JSON Lines，每行一个对象，上限 64 KiB，训练脚本标准输出单独记录。网关发送 launch、inspect、stop，执行器返回 ready、heartbeat、metric、finished、error。首个 launch 绑定尝试与清单，重复命令按 command_id 返回原处理结果。每次启动先校验协议主版本与身份，未知主版本拒绝执行。

```json
{"v":1,"command_id":"c1","attempt_id":"a1","run_id":"r","kind":"launch","payload":{"spec_ref":"s1"}}
```
```json
{"v":1,"attempt_id":"a1","run_id":"r","worker_seq":12,"kind":"metric","payload":{"step":100,"reward":0.5}}
```

以上数字为协议样例。监督器按当前尝试和 worker_seq 去重，最近序号随事件同事务存入 attempts.execution。缺序号时登记缺口，核对本地追加日志；无法补齐标为缺失。服务另分配 run 级 seq，前端按该序号去重。建议初值为心跳 5 秒，连续缺三次标失联，页面优先订阅 SSE，断线用 after 补读。重启后先用执行身份和本地清单核对，管道断开不能推断终态。finished 只报告候选结果，退出码、清单和必要产物均须确认。

图像、动作和张量在数据平面传递，管道只发送引用。V3 新增独立的场景状态通道，V4 远端协议需另行评审身份与传输边界。
