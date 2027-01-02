# P03 · 可恢复任务服务

Go 标准库实现单协调器 HTTP/JSON 服务。M02 支持提交、查询和跨重启去重。任务停留在 pending，尚无执行器。

~~~powershell
go run ./cmd/server -addr 127.0.0.1:8080 -data ./tasks.db
~~~

从同一工作目录重启，使用同一专用目录。每个目录只运行一个实例。另开终端，首次提交后重启再执行一次。

~~~powershell
$uri = 'http://127.0.0.1:8080/v1/tasks'
$r = Invoke-RestMethod -Method Post -Uri $uri -ContentType application/json -Body '{"idempotency_key":"demo","payload":{"amount":10}}'
$r
Invoke-RestMethod "$uri/$($r.task_id)"
~~~

新目录应先返回 created=true，重试返回相同 ID 和 created=false。更改金额再提交应得 409。若发生校验错误，停止写入、保留目录并从可信备份恢复。切勿通过删除记录消除报错。

[开发入口](DEVELOPMENT.md) · [API](docs/api.md) · [存储设计](docs/storage.md) · [实验结果](results/20270101_m02_01.md) · [路线](docs/plan.md) · [交接](docs/handoff.md)

[课程 B5](../../../../03_Learning/c01_learning/course_plan.md) 与 [t04](../../f01_labs/t04_durable_workflow/README.md) 仅作对照，项目独立运行。

## M03 · 本机多 Worker 调度

M03 通过独立目录启用，不改变 M02 默认模式。首先停掉所有使用旧目录的进程并备份；若没有 M02 数据，可省略 -src。目标目录必须不存在，父目录必须已存在。以下使用本机临时实验目录与随机生成的演示凭证。请在同一个 PowerShell 中运行，也可以将环境变量安全地传给其他终端。

~~~powershell
$env:P03_REGISTER_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:P03_QUERY_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$root = Join-Path $env:TEMP ('p03-schedule-' + [guid]::NewGuid().ToString('N'))
go run ./cmd/migrate -dst $root
# 旧 M02 迁移时使用 go run ./cmd/migrate -src ./tasks.db -dst $root
go run ./cmd/server -schedule $root -addr 127.0.0.1:8080
~~~

在继承相同凭证的两个终端分别运行：

~~~powershell
go run ./cmd/worker -addr http://127.0.0.1:8080
~~~

v1 提交后通过 v2 查询（携带查询凭证）查看执行结果。Worker 默认将 JSON payload 原样作为纯计算结果，支持 -work-delay、-result-delay 用于本机演示；没有外部副作用承诺。运行时凭证仅用于本机可信演示，不要提交或输出到日志。目录要求单协调器独占，启动第二个协调器前必须停止原进程。

[调度设计](docs/m03-design.md) · [协议](docs/m03-protocol.md) · [故障验收](docs/m03-test-plan.md)

客户端终端可执行（使用相同 P03_QUERY_TOKEN）：

~~~powershell
$uri = 'http://127.0.0.1:8080'
$r = Invoke-RestMethod -Method Post -Uri "$uri/v1/tasks" -ContentType application/json -Body '{"idempotency_key":"m03-demo","payload":42}'
Invoke-RestMethod -Uri "$uri/v2/tasks/$($r.task_id)" -Headers @{Authorization="Bearer $env:P03_QUERY_TOKEN"}
~~~

重复查询直至 state=completed，检查 result=42。关闭 worker 与 server 后再用原 root 重启可检查恢复。禁止同时打开两个使用同一 root 的 Coordinator。
