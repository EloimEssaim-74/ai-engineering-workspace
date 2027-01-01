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
