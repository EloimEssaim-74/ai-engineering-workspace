# 04 SQLite 数据设计

Rust 应用层独占业务写入，Python 只提交执行事实。V2 保留现有 DDL，暂停写 phase。V3 多设备、重试及可选 PostgreSQL 迁移须先通过[数据迁移检查](architecture/09-data-architecture.md)。

以 [schema.sql](schema.sql) 为字段、索引和外键定义。版本 1 只在新库执行，每个连接开启 foreign_keys。ID 由服务生成，时间统一 UTC，created 同秒按 id 排序。p、u、r 分别指项目、用户、版本。资源名称仅展示，授权依据 ID 和成员状态。

| 表 | 关键约束及用途 |
|---|---|
| users、projects、members | 项目与用户复合主键，active=0 保留历史。登录凭据由独立身份模块管理 |
| releases、reviews | 摘要覆盖代码、入口、解释器环境和参数规则。审核按 seq 最新决定生效，默认拒绝 |
| experiments、runs | 项目复合外键隔离引用；请求键限定用户与项目，body_hash 对规范化请求计算 |
| specs、attempts | 运行快照一对一，记录种子、协议和输入摘要。execution JSON 记录实际解释器、命令、设备、开始和结束时间 |
| events | 每运行递增序号，游标只返回已提交记录。原始日志单独存放 |
| artifacts、inputs | 每个存储键唯一，输入关联已发布产物。由服务验证检查点类型、可用性和环境签名 |

## 事务与失败边界

1. 提交。在 BEGIN IMMEDIATE 中复核身份及版本。先查请求键，摘要相同返回原运行，不同返回冲突。写 runs、specs、inputs 与首事件，任一失败全部回滚。
2. 领取。短写事务内查队首，重新检查授权、审核和资源。失效项取消。按 id、revision 和 PENDING 条件更新 RUNNING 并递增 revision，受影响行须为 1。写 attempt 和事件后提交，事务外校验环境并启动。唯一部分索引在 STOPPING 期间继续占槽。数据库忙时有限等待，超时返回服务繁忙。
3. 停止。按修订号比较更新。排队直接取消，运行中写 STOPPING 与意图事件，提交后通知进程。重启重读未完成意图。终态请求返回原状态。停止与完成竞争时重新读取，已正常完成可从 STOPPING 转成功。
4. 完成。执行端先在尝试目录写临时文件，完成后发布清单。核对退出、路径归属、大小与摘要，再在同一事务写产物索引、终态及事件。终态离开唯一索引即释放槽位。未登记文件仅列为待核对，禁止当作成功结果。
5. 失联。心跳超时只更新健康度，核实 attempt、worker 和启动时间。确认进程中断后才能转 INTERRUPTED。V2 不自动重启。

## 查询与迁移

从评测反查训练来源，参数绑定当前获授权项目及评测运行。

```sql
SELECT a.id, a.digest, t.run, r.release, s.snapshot
FROM inputs i JOIN artifacts a ON a.id=i.artifact
JOIN attempts t ON t.id=a.attempt JOIN runs r ON r.id=t.run
JOIN specs s ON s.run=r.id
WHERE i.p=:project AND i.run=:evaluation AND a.kind='checkpoint';
```

SQL 保证外键、单槽、部分状态约束。快照必须存在、审核追加写、成员权限重查、产物核验及修订号比较由应用事务保证。禁止向成员暴露 SQL。升级前备份库及产物清单，副本上验证外键、行数与来源查询。V3 先引入设备占用表与尝试序号，再替换单槽和单尝试约束，失败回退到旧库与匹配代码。
