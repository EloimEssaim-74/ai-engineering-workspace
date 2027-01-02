# v1.0 设计说明

## 架构决策

单人维护一个仓库。Python 模块化单体，API 与后台 Worker 共用应用服务和数据库，分进程运行。前端 Vue 3 + TypeScript 共用组件，按角色显示工作台。先用 PostgreSQL 作业表和本地持久卷，只有队列积压或多机需求有证据后才引入独立消息队列和对象存储。模型仅本机推理。

```mermaid
flowchart TD
  Web[员工端 / 管理端 / 运维端] --> API[FastAPI 会话与授权]
  API --> Docs[知识库与版本服务]
  Docs --> Jobs[(PostgreSQL 作业表)]
  Jobs --> W[Worker 解析、分块、编码]
  W --> DB[(PostgreSQL + pgvector)]
  W --> Files[本地文件卷]
  API --> QA[问答服务]
  API --> Agent[版本对比 Agent]
  Agent --> Search[授权检索与引用校验]
  QA --> Search
  Search --> DB
  QA --> Model[本地模型适配器]
  Agent --> Model
  API --> Ops[审计、指标与追踪]
  W --> Ops
```

## 目标目录（M00 已占位，原检索基线保留在根目录）

```text
backend/
  pyproject.toml, uv.lock
  src/app/
    api/                 HTTP 路由、会话、请求校验
    identity/            租户、成员、部门、角色、授权策略
    knowledge/           文件、版本、解析、分块、入库作业
    retrieval/           向量、关键词、融合、重排、证据
    qa/                  上下文、生成、引用校验、对话
    agents/              状态机、工具白名单、预算
    infra/               数据库、文件、模型、审计适配器
    worker/              抢占任务、重试、取消
  migrations/
  tests/{unit,integration,contract,isolation}/
web/src/{employee,admin,ops,shared}/
tests/e2e/               跨端业务验收
eval/{fixtures,metrics}/ 合成语料、标注与评测程序
deploy/                  Compose、配置样例与恢复脚本
docs/                    需求、设计、测试、决策与操作手册
results/                 每次本机运行单独目录
```

路由只做协议转换，业务授权放在应用服务。Agent 与员工问答调用同一个检索接口，工具不能绕过授权直接访问存储。保留纯 Python retrieve 作为精确参考实现。模型、原文、密钥、真实业务日志与虚拟环境不进版本库。

## 数据模型与约束

| 实体 | 关系与关键约束 |
|---|---|
| user、tenant、membership | 用户与租户多对多，成员身份和状态按租户唯一 |
| department、department_member、kb_grant | 部门属于一个租户，成员可跨部门，知识库对部门授权读或维护。角色与资源授权同时满足才放行 |
| knowledge_base、document、version | 知识库包含文档，文档含多个不可变版本。当前版本指针原子切换，审批发布时记录生效日 |
| chunk、embedding | 保存版本、序号、页码或段落、原文位置、向量和模型版本。唯一键含租户、版本、切分配置、序号和模型版本 |
| job、usage | 作业保存幂等键、尝试次数、租约和错误码。用量按租户和时段聚合，提交前检查额度 |
| conversation、message、citation、feedback | 对话绑定成员与租户，引用绑定具体版本和片段，历史答案记录全部证据依赖 |
| agent_run、tool_call、audit_event | 保存执行人、租户、请求 ID、动作、资源 ID、耗时、结果和错误码，避免记录全文 |

租户业务表必须带 tenant_id，跨表引用用包含租户的复合外键。会话选择企业时验证有效成员身份，租户 ID 不能单独作为授权依据。读取、写入、下载、工具调用和任务执行都检查租户状态与部门权限。普通检索只查当前有效版本，历史对比须显式授权。任何来源撤权时隐藏相关历史回答及派生摘要。

数据库以事务为界设置租户上下文，连接复用时测试是否残留。业务角色不拥有表、无超级用户或 BYPASSRLS 权限，租户表启用并强制行级安全策略，覆盖读和写，缺少上下文拒绝访问。平台运维只读脱敏元数据。文件按租户和内部 ID 存储，下载走授权接口。初版不缓存问答，避免撤权后残留。

## API 合同草案

统一前缀 /api/v1。浏览器同源会话，写请求校验 CSRF。错误返回 code、message、request_id，列表带游标。未登录 401，禁止操作 403，不可见资源 404，版本冲突 409，输入非法 422，超额 429，服务不可用 503。

| 方法与路径 | 主要输入 → 输出 |
|---|---|
| POST /sessions、DELETE /sessions/current、POST /sessions/switch | 登录、退出、切换 → 当前成员与可用能力 |
| POST /tenants、PATCH /tenants/{id} | 企业名称、状态、配额 → 租户摘要 |
| POST /members、PATCH /members/{id}、POST /departments | 邀请或调整成员、部门 → 授权版本 |
| POST /knowledge-bases、PUT /knowledge-bases/{id}/grants | 名称、部门权限列表 → 更新后的授权 |
| POST /knowledge-bases/{id}/documents | 原始文件体 application/octet-stream、filename/document_id 查询参数、Idempotency-Key → 202 与作业 |
| GET /jobs/{id}、POST /jobs/{id}/retry | 作业 ID → 状态、进度或新尝试 |
| POST /documents/{id}/publish、POST /documents/{id}/archive | JSON kb、version、expected → 当前版本，回滚复用发布 |
| GET /knowledge-bases/{kb}/versions/{version}/chunks/{ordinal} | 显式已发布版本片段与来源，重算授权 |
| POST /answers | question、kb_ids、可选 conversation_id → status、answer、citations、request_id |
| GET /citations/{id}、GET /conversations/{id}、POST /feedback | 可见原页或段、历史消息、反馈回执 |
| POST /comparisons、GET /runs/{id} | 两版 ID、对比字段 → run_id、逐项证据和停止原因 |
| GET /ops/usage、GET /ops/jobs、GET /audit-events | 时间范围、游标 → 按权限过滤的管理列表 |

示例：甲企业员工问“上海住宿上限”，授权条款规定每晚 500 元，返回 answered、金额、版本、页码与引用 ID。缺职级条件返回 clarify，无授权证据返回 insufficient，不透露不可见文档存在。以上为合成样例。

## 三条关键路径

1. 入库按 queued → running → ready 或 failed 流转。核对文件类型和大小，按租户、知识库、文档、内容摘要和处理配置去重。Worker 租约到期可恢复，瞬时错误最多重试两次。发布前检查完整性，失败保留原版本。
2. 问答先约束可见集合，再做精确余弦检索。第二组实验对中文分词 BM25 与向量排名做 RRF 融合，第三组加入可选重排。以标注集校准拒答，禁止直接把余弦值当可信度。生成后验证引用属于本次授权候选，逐条支持性另作人工核查。
3. Agent 只能选择授权检索、读取条款、对比和结束。文档内容作为不可信数据，不执行其中指令。限制 6 次工具调用、2 次改写、90 秒总时长，任一耗尽即返回部分证据和缺项。工具异常不扩权。先写显式循环，有持久恢复需求再评估 LangGraph。

## 技术依据

通过 Context7 对照 [FastAPI 分组路由](https://fastapi.tiangolo.com/tutorial/bigger-applications/)、[pgvector 过滤和迭代扫描](https://github.com/pgvector/pgvector#filtering)、[LangGraph 步数控制](https://docs.langchain.com/oss/python/langgraph/graph-api-control-flow)。近似索引可能在过滤后返回不足 K 条，启用前以授权集合内精确检索为对照。数据库权限边界参考 [PostgreSQL 行级安全](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)。

## M03 当前实现

具体原件存储、作业状态、RLS、坐标与接口详见 [M03](M03.md)。本轮数据库内 BYTEA 原件和归一化 JSON 向量作为原子持久化基线，pgvector 与容量优化留待后续；Worker 独立进程按租户领取。
