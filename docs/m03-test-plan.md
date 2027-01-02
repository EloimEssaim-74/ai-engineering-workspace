# M03-A · 故障矩阵与实施门槛

[设计](m03-design.md) · [协议](m03-protocol.md) · 全部为待实施用例。下列预期不计入测试通过数。

## 判定方法

每例使用全新临时目录、回环随机端口和可控时钟。C 为协调器，A/B 为不同会话。P0 表示未分配，A1 表示 epoch 7 的 A 持有轮次 1，B2 表示下一轮，D2 表示第二轮已完成。默认 t=0 发放，截止 t=10s。每例同时核对响应、v2 查询、事件序列与重新打开后的状态。独立计数执行开始次数、Completed 发布次数、成功响应次数。

- I1 每个任务最多一条 Completed，终态与结果不可变。
- I2 只有裁决时有效的 F 能首次完成，过期、错误会话或旧 epoch 不得写入结果。
- I3 每次 Grant 严格加一，续租和重试不加轮次。重启不复活授权。
- I4 先发布后确认。已确认状态在重启后可恢复，未发布内容不可见。
- I5 提交键、ID、原始载荷保持绑定，任务允许重复执行。

## 故障矩阵

| 编号与初态 | 顺序 | 预期 | 不变量 | 测试方法 |
|---|---|---|---|---|
| F01 P0 | A 领取后立即退出，t=6 可疑，t=10 回收，B 拉取并完成 | 到期前无人可再领，之后 B2 → D2 | I1 I2 I3 | 子进程在 Grant 回包后发屏障，父进程 Kill，推进假钟，核对两条 Grant |
| F02 A1 | A 执行结束后、Complete 前退出，B 到期后重做 | 两次执行，唯一 D2 | I1 I5 | 临时目录独立记录执行次数，回传前阻断并杀 A，比较次数与事件数 |
| F03 A1 | A 持续心跳但执行卡住，每 3 秒续租至 t=57，t=60 B 拉取 | 硬上限仍回收，B2 获得授权 | I2 I3 | 假钟推进，验证 t=59.999 无分配、t=60 能分配 |
| F04 B2，A1 已失效 | A/B 同时上报不同结果，分别让 A 或 B 先进入裁决 | A 409，B 200，D2 | I1 I2 | 双屏障控制两种顺序，再用 race 重复乱序，检查结果内容 |
| F05 B2 | A 在 B 完成前返回，B 提交后 A 再返回 | 两次均 STALE_ASSIGNMENT，B 结果不变 | I1 I2 | 暂存并重送 A 的原始请求，比较终态摘要 |
| F06 A1 | 强停 C，再启动并升至 8，A 续租及完成，B 新注册领取 | Recover 后 pending 保留轮次 1，旧请求 STALE_EPOCH，新授权为 8/2 | I2 I3 I4 | Kill C 并复用目录，恢复中再停一次，允许跳代，断言无旧代次成功 |
| F07 A1 | 完成已发布但丢回包，原请求重复两次，再提交不同结果 | 两次回执 replayed=true，异结果 RESULT_CONFLICT，只有一条完成 | I1 I4 | 代理断开响应，再重开目录查询；重启后旧回执请求须 STALE_EPOCH |
| F08 A1 | 续租和过期扫描竞争，分别在截止前 1 ms、正好截止、截止后裁决 | 提前续租成功，旧定时器无效；等于或晚于截止拒绝，回收只发生一次 | I2 I3 | 假钟和双屏障交换顺序，先扫描得 STALE_ASSIGNMENT，先请求得 LEASE_EXPIRED |
| F09 A1 | 相同 F 并发发送不同结果 | 恰一首次成功，另一 RESULT_CONFLICT | I1 | 同凭证双请求，交换先后，重启比对胜者 |
| F10 P0 | Grant、Renew、Completed 分别在发布前和发布后回包前中断 | 未发布事件不存在；已发布授权重启后回收，已发布完成永久保留 | I3 I4 | 每个窗口独立启动子进程，检查序号、重放及下一轮次 |
| F11 M02 两任务 | 离线迁移半途退出，再完整迁移，分别同键重试及冲突提交 | 半成品不启动，完整迁移复用原 ID、409 不覆盖 | I4 I5 | 对比旧目录校验值、字段、任务数，运行 v1 金样 |
| F12 A1 | 复制领取请求与续租请求，替换 session_id 或跳号 | 不重复执行、不额外延长，错误凭证 401，跳号 409 | I2 I3 | 固定时钟读取事件数、截止时间和会话绑定 |
| F13 已有事件链 | 删除中间事件、翻转字节、追加终态后事件或遗留临时文件 | 前三种拒绝服务，只有临时文件可忽略 | I1 I4 | 分别构造隔离副本，检查监听前退出和原件完整性 |

## 评审与后续文件计划

本轮自审对照 M02 的 [API](api.md)、[记录格式](storage.md) 和 [实测](../results/20270101_m02_01.md)。审查发现的三个风险已转为用例：旧读取器拒绝嵌套目录（F11），锁外检查造成过期后仍能写入（F08），回执重放被误计为再次接受（F07）。单写循环、迁移方式与超时参数仍需用户决定。

以下路径仅在批准后创建，每步先写对应失败断言。

| 顺序 | 文件与职责 | 通过条件 |
|---|---|---|
| B1 | internal/scheduler/state.go、clock.go、state_test.go | 纯状态机与假钟，F03–F05、F08–F09 |
| B2 | internal/storage/events.go、recovery.go、events_test.go、cmd/migrate/main.go | 发布、迁移、升代及校验，F06、F10、F11、F13 |
| B3 | internal/rpc/worker.go、worker_test.go、cmd/server/main.go | 注册鉴权、队列、v2 查询与重试，F07、F12 和 v1 回归 |
| B4 | cmd/worker/main.go、tests/scheduling_test.go、tests/failover_test.go | 单协调器与两个真实进程，执行 F01–F13，原有 24 项继续通过 |

拟运行 go test -count=1 ./...、go test -race -count=10 ./...、go vet ./...。记录版本、设备、命令、退出码、时钟步进、种子、PID、代次、轮次和事件数，不记录令牌。失败保留可复跑轨迹。无健康执行器、永久 I/O 故障或反复超时不作最终完成承诺。

## 实施用例映射

| 编号 | 实施证据 |
|---|---|
| F01–F02 | TestRealWorkersFailureAndRestart 两个真实 Worker 重派实验；TestF01F02F05ExpiryAndLate |
| F03 | TestF03HardLimit，假钟覆盖 59.999 与 60 秒 |
| F04–F05 | TestF04AndF09ConcurrentResults、TestF04TwoWorkersAndF08ConcurrentScan、TestF01F02F05ExpiryAndLate |
| F06 | TestRealWorkersFailureAndRestart、TestMigrationRPCRecovery、TestF06F13ReplayValidation，恢复中再次打开是设计覆盖，未单独强杀 Recover 的写入窗口 |
| F07 | TestCompletionResponseLost、TestF07F12Replays、TestWorkerRetriesClaimAndQueriesLostCompletion |
| F08 | TestF08RenewBoundary、TestF04TwoWorkersAndF08ConcurrentScan，假钟与真实并发 |
| F09 | TestF04AndF09ConcurrentResults |
| F10 | TestSchedulePublicationCrash 六个真实子进程窗口（通用事件发布层），TestEventRecoveryWindows 六个有效业务历史恢复对照；未在生产服务内插入崩溃开关 |
| F11 | TestScheduleMigration、TestMigrationRPCRecovery；未就绪根模拟迁移中断，未强杀迁移 CLI |
| F12 | TestF07F12Replays、TestMigrationRPCRecovery、Worker 重试测试 |
| F13 | TestScheduleCorruption、TestRejectIllegalTerminalHistory、TestScheduleEventChain |

完全执行本机行为验收。实际进程实验使用普通可执行文件，假钟测试验证精确时间边界；不引入 Docker。关于 F06、F10、F11 的注入层次如表所示。
