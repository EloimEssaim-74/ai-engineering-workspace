# 任务提交与查询 · M01 / M02

§1–8 保留 [M01 内存基线](../results/20270101_m01_01.md)。当前默认启用持久化，跨重启和取消边界以 §9 为准。

## 1. 范围与非目标

M01 验证一个单协调器进程内的任务提交/查询协议：并发同键同载荷返回同一任务 ID，同键异载荷拒绝，未知 ID 不返回成功，取消有界退出，并通过 race 检查。

明确不在 M01 验收范围：落盘与崩溃恢复（M02）、租约与重派（M03）、选举（M04）、性能数字（M05）、跨项目集成。M01 全程仅使用进程内存，进程退出即丢失全部任务与键映射。

## 2. 传输方式与模块路径

- **传输**：HTTP/1.1 + JSON，仅使用 Go 标准库（`net/http`、`encoding/json`），不引入 gRPC 或任何第三方模块；只监听回环地址。
- **路由**：基路径 `/v1`。`POST /v1/tasks` 用于提交，`GET /v1/tasks/{task_id}` 用于查询；已定义路径上的其它方法返回 `405 METHOD_NOT_ALLOWED`，未定义路径返回 `404 NOT_FOUND`。响应均为 `application/json; charset=utf-8`。
- **服务装配**：`cmd/server` 为进程入口，默认监听 `127.0.0.1:8080`（可用 `-addr` 覆盖），仅负责参数解析、路由装配、优雅停机与端口释放。启动时绑定失败必须非零退出且不占用端口；停机后端口可立即重新绑定。
- **模块路径**：`distributed-backend`（本地模块路径，当前无远端仓库；后续若建远端再另行迁移，不改本契约）。M01 的实现只落在 `internal/rpc/**` 与 `cmd/server/**`；不创建 `internal/storage`、`internal/scheduler`、`internal/raft` 的代码，不新增外部依赖、数据库或系统服务。
- **接口形态**：`internal/rpc` 提供与传输无关的核心接口（概念签名）：

  ```go
  type Service interface {
      Submit(ctx context.Context, key string, payload json.RawMessage) (SubmitResult, error)
      Get(ctx context.Context, taskID string) (Task, error)
  }
  ```

  HTTP 适配只做编解码、状态码映射与上下文传递；并发与幂等语义在核心服务内实现，须能被内存单测直接覆盖。

## 3. 数据模型

- **Task**：`task_id`（服务端生成的不透明字符串，32 个小写十六进制字符，来自 16 字节 `crypto/rand` 随机数，不携带键信息）；`status`（M01 只使用 `"pending"`，表示已接受、未执行）；`payload`（提交时的 JSON 值）。客户端必须把 `task_id` 当作不透明字符串，不得解析。
- **幂等键**：客户端提供的非空 UTF-8 字符串，长度 1–128 字节，不透明、按字节精确比较（大小写敏感，不裁剪、不做 Unicode 归一化）。最大长度超出或为空返回 `400 INVALID_REQUEST`。

## 4. 提交：`POST /v1/tasks`

请求体必须是一个 JSON 对象，且只包含以下两个字段（缺字段、未知字段、非法 JSON 或尾随数据均返回 `400 INVALID_REQUEST`）：

```json
{"idempotency_key": "order-123-submit", "payload": {"amount": 10}}
```

`payload` 为任意 JSON 值且字段必须出现（允许 `null`），服务端不解释其内容，原样保存并返回。

**幂等键作用域**：每个协调器**进程实例**拥有一个全局键命名空间，不按客户端、租户或负载类型分组。键在实例生命周期内首次成功提交后，就与该负载绑定；本契约的 M01 不做跨进程/跨重启持久化。不同键互不干扰，即使负载相同也各自创建任务。

**负载相等规则**（"同载荷"的判定）：按解析后的 JSON 值比较。对象忽略键顺序与空白、字符串按解码后的值比较、数组顺序敏感、布尔与 `null` 按值比较；数字保留原始字面量（`1` 与 `1.0` 视为不同）；对象内重复键属于不合规请求，行为不在保证范围。实现必须保证判定与文档一致且有测试覆盖。

**响应**（HTTP 200，无论新建还是复用）：

```json
{"task_id": "<32位hex>", "created": true}
```

- 新键：创建任务，`created: true`。
- 同键且负载相等：不新建任务，返回同一 `task_id`，`created: false`。
- 同键但负载不等：**拒绝**，返回 `409 Conflict`，原任务保持首次提交的内容不变；错误响应不包含任务负载与新 `task_id`：

  ```json
  {"error": {"code": "IDEMPOTENCY_CONFLICT", "message": "idempotency key is already bound to a different payload"}}
  ```

- **并发规则**：同一键上的"检查并插入"必须是原子操作，语义上按到达锁的顺序线性化。100 个并发同键同载荷请求全部成功且返回同一个 `task_id`，`created: true` 恰好出现一次，服务内该键只对应一个任务；同键异载荷并发时恰好一个负载胜出并创建任务，其余全部收到 `409 IDEMPOTENCY_CONFLICT`，失败请求不得改写已有任务。任何请求都不得返回第二个任务 ID。

## 5. 查询：`GET /v1/tasks/{task_id}`

- 存在：`200 OK`，响应体 `{"task_id": "...", "status": "pending", "payload": <原 JSON 值>}`。
- 不存在、已格式错误、空 ID 或任何其它未命中：`404 Not Found`，响应体 `{"error": {"code": "TASK_NOT_FOUND", "message": "task not found"}}`；**未知 ID 绝不返回成功状态码或成功体**。
- 查询不修改任务，不触发副作用。

## 6. 取消语义（有界退出）

"取消"指调用方上下文（Go `context.Context`；HTTP 对应请求 `r.Context()`）被取消或超时，**不是**任务级 Cancel RPC——M01 不提供 Cancel 端点，也不定义任务取消后的状态。

- **提交前取消不写入**：操作开始前 `ctx` 已取消，或取消发生在本次提交的原子提交点（把任务写入协调器内存）之前，`Submit` 直接返回 `ctx.Err()`，不得创建任务或占用该幂等键。`Get` 同理，返回 `ctx.Err()`。
- **提交后取消不回滚**：若任务已经提交而取消随后到达，任务保留；调用方以同一键重试会得到原 `task_id` 且 `created: false`，不得重复创建。
- **有界退出**：等待被同键在途请求占用的键时，等待必须可被 `ctx` 唤醒；从取消被观察到调用返回 `ctx.Err()` 的耗时必须有界。M01 的验收界为 **1 秒**（本机、测试条件），不得出现永久阻塞或依赖对端回包才能退出。
- **HTTP 层**：客户端断开/超时导致请求上下文取消时，处理器须停止等待并返回，取消后不得再提交；客户端可能收不到响应。取消语义与 M02 的"丢响应重试"不同：M01 只在内存实例生命周期内保证同一个键返回同一任务。

## 7. 错误响应格式

```json
{"error": {"code": "<ERROR_CODE>", "message": "<human readable>"}}
```

| HTTP 状态 | code | 触发条件 |
|---|---|---|
| 400 | `INVALID_REQUEST` | 非法 JSON、缺字段、未知字段、尾随数据、键为空或超过 128 字节 |
| 404 | `TASK_NOT_FOUND` | 查询的任务 ID 不存在或不合法 |
| 404 | `NOT_FOUND` | 未定义的路径 |
| 405 | `METHOD_NOT_ALLOWED` | 已定义路径使用了不支持的方法 |
| 409 | `IDEMPOTENCY_CONFLICT` | 同键不同负载 |
| 500 | `INTERNAL` | 未预期的服务端错误 |

错误码字符串属于契约；`message` 仅作人类可读说明，程序不得依赖其措辞。

## 8. M01 验收（行为必须覆盖）

1. 100 个并发同键同载荷请求：只产生一个 `task_id`，全部返回成功，`created: true` 恰好一次，查询该 ID 成功，且服务内只有一条任务。
2. 同键异载荷：后到者收到 `409 IDEMPOTENCY_CONFLICT`；原任务的 `payload` 不被改写；同键原载荷重试仍返回原 ID。
3. 未知 ID：返回 `404` + `TASK_NOT_FOUND`，不返回成功。
4. 取消：已取消上下文下 `Submit`/`Get` 返回 `ctx.Err()` 且不写入；并发等待中取消在 1 秒内返回；提交后取消不回滚。
5. race：`go test -race -count=10 ./...` 实际运行并通过，无数据竞争；普通测试通过不能替代。
6. 命令与退出码逐项留证：`go test ./...`、`go test -race -count=10 ./...`、`go vet ./...` 均为 0；工具链命令 `go version`、`go env GOOS GOARCH CGO_ENABLED CC`、`gcc --version` 可执行并记录结果。

以上全部通过才算 M01 通过；不以此推定 M02/M03 完成。

## 9. M02 持久化扩展

默认 -data tasks.db 指向专用目录。显式空字符串使用 M01 内存模式。路由、JSON、业务错误码和相等判定不变。持久模式下，键对整个目录有效，无自动过期。更换或丢失目录等同使用新命名空间。

提交的最后取消检查在同步临时文件后、发布调用前。此时观察到取消则放弃写入。发布开始后即使断连也可能成功，发布成功后不可回滚。等待同键请求仍可取消，磁盘系统调用本身无硬超时。持久化失败返回 500 INTERNAL，不安装新索引。响应丢失或结果不明时，用同键同载荷重试。已发布返回 200 和原 ID、created=false，未发布则正常创建。错误载荷仍返回 409。

启动校验失败不开放端口。进程崩溃以外的限制见 [存储设计](storage.md)。

## 10. M03 调度模式

通过显式 -schedule 根目录启用。v1 Submit、Get 继续使用原创建记录；旧 status=pending 单纯表示接收记录，执行进度通过 GET /v2/tasks/{id} 获取。新增协议详见 [M03 协议](m03-protocol.md)。注册和 v2 查询分别使用环境变量 P03_REGISTER_TOKEN、P03_QUERY_TOKEN 配置的不同 bearer 凭证；真实执行例为纯 JSON 回显。
