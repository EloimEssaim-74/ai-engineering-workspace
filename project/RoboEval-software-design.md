# RoboEval 软件设计 v0.2

依据[产品技术定向](RoboEval-technical-direction.md)。已确认权限 A 与版本目标。[架构基线 02](design/architecture/README.md) 已批准。Rust 本机执行器已通过五项测试，平台服务与数据库联调待实现。用一次 Reach 训练和一次双策略评测贯穿 V1，V2 增加局域网协作和外部训练项目。

## 1. 从代码到实验结果

管理员审核一个可执行版本，成员选择版本和参数创建运行。运行固定输入与配置，执行器只读取已审核快照。评测引用训练产生的检查点，创建独立运行。这样可以追溯某个成功率来自哪份代码、参数、模型和测试条件。

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : holds
    PROJECT ||--o{ MEMBERSHIP : grants
    PROJECT ||--o{ RELEASE : registers
    RELEASE ||--o{ REVIEW : records
    PROJECT ||--o{ EXPERIMENT : groups
    EXPERIMENT ||--o{ RUN : contains
    USER ||--o{ RUN : submits
    RELEASE ||--o{ RUN : pins
    RUN ||--|| RUN_SPEC : freezes
    RUN ||--o| ATTEMPT : launches
    RUN ||--o{ RUN_EVENT : logs
    ATTEMPT ||--o{ ARTIFACT : writes
    ARTIFACT ||--o{ RUN_INPUT : supplies
    RUN ||--o{ RUN_INPUT : uses
```

| 聚合根 | 自己维护的规则 | 其他模块如何使用 |
|---|---|---|
| Project | 项目归属、成员角色、访问范围 | 按用户和项目检查权限，不能只凭文件 ID 读取 |
| Release | 一份可执行快照、审核记录、批准与撤销 | 运行只引用确切版本，禁止自动切换到最新版 |
| Experiment | 实验目标、说明、归档 | 可维护说明，历史运行快照不随编辑变化 |
| Run | 配置快照、提交者、输入、执行尝试、状态与事件序号 | 由应用服务调用领域方法变更，执行器仅报告事实 |
| Artifact | 所属尝试、类型、存储键、大小、摘要与可用性 | 仅已核验产物可作为新输入，检查点和视频分别校验 |

实体以 ID 区分。RunSpec、环境签名、评测协议快照是不可变值对象。RunSpec 固定运行类型、版本、种子、代码与环境摘要、适配器版本、参数、输入和资源需求。实际设备、解释器、命令、起止时间、退出码留在 Attempt。V1/V2 每次运行最多一次尝试，排队取消可以没有尝试。V3 自动重试新增 Attempt，人工重跑始终新建 Run 并记录来源。

## 2. 协作与执行权限

| 操作 | 项目成员 | 项目管理员 |
|---|---|---|
| 查看本项目实验、日志和已授权产物 | 允许 | 允许 |
| 编辑草稿 | 有编辑权时允许 | 允许 |
| 登记、批准、撤销可执行版本及解释器绑定 | 禁止 | 允许 |
| 选择已批准版本，设置允许的参数并提交 | 允许 | 允许 |
| 取消排队或停止执行 | 仅本人提交 | 本项目全部 |

建议采用项目内角色。V1 本机只有一个所有者和预登记的内置版本。V2 后端对每个请求检查身份与项目关系，执行器使用独立受限身份。代码编辑器只操作草稿，保存时比较文件修订号，冲突返回 409，避免覆盖他人的修改。

1. 登记时冻结源码、入口、依赖清单、解释器环境标识、参数类型与取值范围、输出规则。审核记录绑定快照摘要、审核人、时间和决定。已审核目录对成员和执行器只读。
2. 代码、入口、依赖或参数规则变化产生新候选版本，须重新审核。允许范围内的学习率或种子变化只产生新 Run。旧版是否继续可用由管理员单独撤销。
3. 提交和领取时均检查成员资格、版本有效性及项目归属。启动前验证快照和环境，禁止读取可变工作目录。成员不能指定命令、解释器路径、任意导入模块或任意文件路径。输入通过授权资源 ID 解析。日志和权重写入本次尝试的独立目录。
4. 建议撤销后阻止新提交、取消排队任务并对活动任务请求停止。未确认退出前保留槽位。记录管理员、版本、受影响运行与最终结果。代码审核不提供操作系统级隔离，V2 限可信实验室场景。

## 3. 模块与依赖

```mermaid
flowchart TB
    UI["Vue 3 + TypeScript 工作台"] --> HTTP["Rust API / Axum 路由与 DTO"]
    HTTP --> APP["application / 用例与事务"]
    APP --> DOMAIN["domain / 权限、版本、运行规则"]
    APP --> PORT["ports / 仓储与执行接口"]
    INFRA["infrastructure / SQLite 与文件"] --> PORT
    LOCAL["Rust 执行器"] --> PORT
    LOCAL --> MSG["contracts / 命令、事件、清单"]
    WORKER["Python SDK / Worker"] --> MSG
    PLUGIN["plugins / 算法、环境、具身设备"] --> SPI["runtime / 插件协议"]
    WORKER --> SPI
```

箭头表示依赖方向。启动模块负责装配具体实现。领域层无需导入 Axum、SQLite、PyTorch 或 ManiSkill。控制进程只读取插件描述，训练依赖在指定解释器中加载。插件不直接更新业务数据库。

| 服务 | 入口 | 结果与边界 |
|---|---|---|
| ReleaseService | register、approve、revoke | 冻结版本并保留审核历史 |
| RunService | submit、requestStop、get | 授权、构建 RunSpec、接受用户意图 |
| Scheduler | claimNext | 事务内领取一个待运行项并占用槽位 |
| RuntimeGateway | launch、inspect、stop | 通过 attempt_id 定位执行，返回执行事实 |
| Watcher | observe | 采集心跳、退出码和资源使用，不裁定终态 |
| Supervisor | reconcile | 核对意图与观察，调用状态机，登记终态并释放槽位 |
| ArtifactService | verify、publish、open | 核验清单，按项目权限提供产物 |

## 4. 提交、领取与结束

```mermaid
sequenceDiagram
    actor U as 成员
    participant A as RunService
    participant D as SQLite
    participant S as Rust Scheduler
    participant W as Python Runtime
    participant V as Rust Supervisor
    U->>A: 提交实验、获批版本、参数、请求键
    A->>D: 校验授权并原子写入快照、运行和首条事件
    A-->>U: 202 与 run_id
    S->>D: 复核权限，领取队首并占用唯一槽位
    S->>W: 按 attempt_id 启动固定快照
    W-->>V: 就绪、心跳、指标、产物清单
    opt 主动停止
        U->>A: 请求停止
        A->>D: 持久化停止意图
        V->>D: 读取意图
        V->>W: 通知指定尝试退出
    end
    V->>W: 核实身份和退出结果
    V->>D: 提交最终状态、事件、产物索引并释放槽位
```

| 用例 | 必须保持的约束 | 异常处理 |
|---|---|---|
| 提交 | 同用户、项目、请求键唯一。同内容重复提交返回同一 Run | 同键不同内容返回 409，越权拒绝，配置不兼容返回 422 |
| 领取 | 按入队时间和 ID 排序。槽位占用与 Attempt 创建同事务，提交后才启动进程 | 启动结果未知时保留槽位，先核对尝试身份再决定，禁止重复启动 |
| 停止 | 未领取直接取消。已领取但未启动时阻止启动，运行中进入 STOPPING | 重复请求幂等。已完成的终态不可覆盖，记录竞态处理结果 |
| 完成 | 比较状态修订号及当前 attempt_id。成功须退出码为零且必要产物核验通过 | 失联只改健康度。缺必要产物记失败。迟到事件不能改写后续尝试 |

## 5. 运行状态

暂停只写 Attempt.phase，失联只更新 health。两者继续占槽。事件事务提交后按 seq 向 SSE 发布。V3 多尝试需先迁移唯一约束，详见[数据设计](design/architecture/09-data-architecture.md)。

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> CANCELLED: 未领取时取消
    PENDING --> RUNNING: 占槽并开始初始化
    RUNNING --> STOPPING: 接受停止意图
    RUNNING --> SUCCEEDED: 完成且产物核验通过
    RUNNING --> FAILED: 确认失败
    RUNNING --> INTERRUPTED: 确认异常中断
    STOPPING --> STOPPED: 确认按请求终止
    STOPPING --> SUCCEEDED: 停止生效前已正常完成
    STOPPING --> FAILED: 确认执行失败
    STOPPING --> INTERRUPTED: 确认异常中断
```

状态与阶段、健康度分开。初始化、训练、评测、保存是阶段。心跳超时标记 UNREACHABLE，恢复后继续观察。重启时核对执行器身份、启动时间和尝试标识，禁止只按进程号判断。终态写入与释放槽位同事务，文件先写后核验，数据库仅发布核验后的索引。

## 6. 跨版本验收用例

| 编号 | 操作 | 可观察结果 |
|---|---|---|
| V1-01 | 提交 Reach，重复点击并刷新页面 | 仅一个训练进程，恢复同一运行的曲线、日志与状态 |
| V1-02 | 重载两份检查点做独立评测 | 可从评测逐回合记录反查两次训练及协议 |
| V2-01 | 成员修改已审核项目草稿并尝试提交新版 | 新版未审核被拒，原版本执行内容不变 |
| V2-02 | 两人提交，撤销排队版本，模拟心跳超时 | 排队版本不启动，失联运行未确认退出前无第二进程 |
| V2-03 | 跨项目读取产物，或提交未批准入口 | 拒绝并留下审计记录 |
| V2-04 | 训练失败后手动重跑 | 原记录保留，无自动重试，新运行可追溯来源 |
| V3-01 | 使用仿真专家数据训练 ACT | 离线训练不创建仿真实例，产出检查点可供后续仿真评测 |

以上为系统级验收设计。单次进程验证不能代替服务联调。参见[实施顺序](design/architecture/12-migration-roadmap.md)。
