# M03-A · 调度接口草案

待评审。对应 [状态机](m03-design.md) 和 [测试编号](m03-test-plan.md)。所有新增路径仅在显式调度模式下启用，使用回环 HTTP/JSON。示例字段为提案，未部署。

## 兼容与身份

保留 [v1](api.md) 的 Submit、Get、错误格式、原始 payload 和 JSON 等价规则。v1 的 pending 固定表示已接收的创建记录，不能表示执行进度。旧客户端若把 pending 理解为尚未执行，不得直接迁移，须先升级到 v2 或保留 M02 模式。v2 GET /v2/tasks/{task_id} 返回 task_id、state（pending/running/completed）、attempt，终态另带 result 与 winning_epoch。未知 ID 返回 404。提交仍走 v1。禁止向查询者暴露会话密钥。

Worker 启动生成随机 128 位 instance_id，重启换新。协调器为其签发随机 session_id 和独立随机 256 位 bearer 凭证，均绑定 epoch。注册使用启动配置的本机共享凭证，Worker 请求通过 Authorization 头传递相应凭证，日志与事件均不存凭证明文。共享凭证只适合可信本机演示。相同 instance_id 在活跃期重复注册复用同一会话。失效后须换新实例 ID。旧进程不得把旧任务改挂到新会话。

## 消息

下表除注册外的 POST 均需会话凭证和 epoch、session_id。任务凭据 F = (task_id, epoch, attempt, session_id)，四项逐字匹配，不能以显示名称替代。轮次与代次为正整数，线上用无前导零的十进制字符串。队列序号同理，从 1 开始。JSON 未知字段或缺字段返回 400。

| 方法及路径 | 额外输入 | 正常回应与重试 |
|---|---|---|
| POST /v2/workers/register | instance_id | 200，返回 epoch、session_id、token、heartbeat_ms、lease_ms |
| POST /v2/workers/heartbeat | 无 | 200，更新 last_seen，不续租 |
| POST /v2/claims | claim_seq | 200，返回 F、payload、remaining_ms、renew_seq_next。无任务 204，建议 500 ms 后以新序号再拉取 |
| POST /v2/leases/renew | task_id、attempt、renew_seq | 200，返回当前 remaining_ms 与 renew_seq_next |
| POST /v2/completions | task_id、attempt、result | 首次 200，accepted=true、replayed=false。同一胜者同结果重试 200，accepted=true、replayed=true，仅返回既有回执 |
| GET /v2/tasks/{task_id} | 路径 ID | 200，读取已发布状态。协调器重启或回执不明时据此核对 |

完成请求体示例，鉴权头省略。

```json
{"task_id":"07934a81749e7a715da41a04c98f1ba7","epoch":"7","attempt":"2","session_id":"sB","result":{"count":4}}
```

结果沿用 v1 载荷等价比较，区分 1 与 1.0。摘要仅用于完整性，等价判定比较解码值。首版建议限制 result 原始 JSON 为 1 MiB，过大 413 RESULT_TOO_LARGE。null 允许，缺字段不允许。

## 排队、时间与重试

- 每会话最多一个在途领取请求和一项授权。按入队顺序拉取，过期任务排至队尾，重启后按任务 ID 确定性重建。优先由其他空闲实例重领，无其他实例时可由原实例以新轮次重领。首版不保证全局公平。
- 协调器保存每会话最近 claim_seq 和结果。当前序号重试返回同一仍有效的授权并重算剩余时间，空响应仍为空，已失效返回 409 CLAIM_CLOSED。更旧或跳号返回 409 BAD_SEQUENCE。有授权时新序号返回 409 WORKER_BUSY。仅 200/204 消耗新序号。丢包不换号，禁止同一 Worker 对重放的 F 再启动第二份执行。
- 建议租期 10 秒，每 3 秒续租，单轮最长 60 秒。每 2 秒心跳，6 秒未收到有效活动标记可疑，扫描间隔 250 ms。可疑仅阻止领取新任务，不提前撤销授权。有效心跳或续租恢复活跃。连续 90 秒无活动注销，旧凭证失效。计时以协调器单调钟为准，Worker 依据本地发送时刻和 remaining_ms 保守估计，不能自行延长。
- 续租从每轮 1 开始，按序更新 deadline=min(now+10s, grant+60s)。相同序号只读剩余时间，不二次延长。过旧或跳号 BAD_SEQUENCE。扫描和请求入口均可触发过期，先复核 F 与 deadline。到期后必须先发布 Expire 才可重派。续租失败、超时或未知结果时停止新增副作用，无法确认有效授权则放弃本地执行。
- 网络失败、500 或 503 只以原请求重试，建议从 100 ms 指数退避到 1 秒并受剩余租期限制。完成不明先查 v2，已完成直接对照结果。不得因重试自行增加 attempt。领取响应丢失后也可等其自然过期。

## 错误优先级

使用 v1 的 error.code 和 error.message。请求格式通过后依次检查 epoch（409 STALE_EPOCH）、凭证及会话（401 INVALID_SESSION）、任务（404 TASK_NOT_FOUND）。跨代请求即使与旧胜者完全相同也拒绝。已注销的胜者凭证只能改走任务查询。

对完成请求，终态先检查胜者 F 和结果，相同返回原回执，同一胜者不同结果返回 409 RESULT_CONFLICT，其他轮次返回 409 STALE_ASSIGNMENT。非终态先比较 F，不匹配或已回收返回 409 STALE_ASSIGNMENT。仍绑定但 now ≥ deadline 时回收并返回 409 LEASE_EXPIRED。续租对终态总是拒绝。存储失败返回 500 INTERNAL，恢复中拒绝连接或 503 UNAVAILABLE，不得先发送成功。

## 失联和迟到时序

```mermaid
sequenceDiagram
    participant A as Worker A
    participant C as Coordinator
    participant J as Journal
    participant B as Worker B
    A->>C: Claim
    C->>J: Publish Grant 7/1
    J-->>C: OK
    C-->>A: Lease 7/1
    Note over A,C: A misses renewal
    C->>J: Publish Expire 7/1
    B->>C: Claim
    C->>J: Publish Grant 7/2
    C-->>B: Lease 7/2
    A->>C: Complete 7/1
    C-->>A: 409 STALE_ASSIGNMENT
    B->>C: Complete 7/2
    C->>J: Publish Completed 7/2
    J-->>C: OK
    C-->>B: 200 accepted
    B->>C: Retry same completion
    C-->>B: 200 replayed
```

图中 7/2 表示代次 7、轮次 2。每个 Publish 都须等待成功，图中省略两处中间确认。

## 审查补充

v2 查询使用独立的本机只读凭证，重启后沿用配置，避免旧会话失效后无法核对结果。凭证无效返回 401。v1 不增加认证字段。会话接口的空闲、忙碌和注册重试不改变任务授权。可疑会话领取返回 409 HEARTBEAT_REQUIRED，不消耗序号。过期检查与队列回收发生在选择候选任务前。剩余租期按发送响应前的协调器时钟向下取整，非正值不得开始执行。拒绝迟到请求时可能触发独立的 Expire 事件，但不能产生 Completed。

## 实施记录（2027-01-02）

启动 -schedule 时要求注册和只读查询凭证非空且不同，只允许数字回环监听地址。领取与续租返回十进制字符串序号，result 允许任意合法 JSON（最多 1 MiB）。请求体整体上限 2 MiB，超过上限可能先返回 INVALID_REQUEST。Worker 通过保守本地截止时间限制计算、续租及回执重试，失去授权后放弃任务；跨代重新注册随机实例 ID。首版执行器为纯 JSON 回显，延时仅用于故障演示。所有令牌仅驻内存或启动环境。
