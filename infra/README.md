# infra：服务端依赖（Docker Compose）

一条命令起三个依赖，避免在本机装 Postgres/Qdrant：

| 服务 | 镜像 | 端口 | 用途 |
|---|---|---|---|
| postgres | `pgvector/pgvector:pg16` | 5432 | 关系库 + 向量列（P3 知识库、15-445 实验） |
| redis | `redis:7-alpine` | **6380** | 任务队列/缓存（6379 留给 t01 的 redislite） |
| qdrant | `qdrant/qdrant:v1.12.4` | 6333 / 6334 | 向量检索（P3 知识库） |

## 前置（需你手动开启一次）

Docker Desktop → Settings → Resources → **WSL Integration** → 打开 `Ubuntu-22.04` → `Apply & Restart`。

验证：

```bash
docker info | head -3      # 应看到 Server Version
```

## 使用

```bash
cd D:/Workspace/01_Engineering/Platform/infra
docker compose up -d
docker compose ps
```

连接串：

```bash
postgresql+psycopg://dev:dev@localhost:5432/dev
redis://localhost:6380/0
http://localhost:6333
```

## 数据与清理

- 数据落在 `infra/volumes/`（已 gitignore）。
- `docker compose down` 停服保留数据；`docker compose down -v` 连数据一起删。
- 端口被占用时改 `docker-compose.yml` 左侧端口；应用侧同步改 `.env`。

## 并行任务的隔离栈（Platform）

上面的 `docker-compose.yml` 及端口约定保持不变，供仍在使用公共服务的旧工作流。五项目并行任务改用 Platform 的控制面与 `infra/parallel.compose.yml`：

```powershell
cd D:\Workspace\01_Engineering\Platform
.\scripts\platform.ps1 stack up --project P04 --task db-smoke --run-id m01-001 --owner alice --json
.\scripts\platform.ps1 stack list --json
.\scripts\platform.ps1 stack down <stack-lease-id> --owner alice --json
```

每个栈有独立 Compose 项目名、独立网络、独立命名卷、随机 Postgres 口令与 4 个只绑定 `127.0.0.1` 的动态端口（Postgres/Redis/Qdrant HTTP/Qdrant gRPC），端口从账本原子分配。`stack up` 成功后从输出或 `stack_connections` 使用连接信息；环境文件只在本机 `.runtime/stacks/`，包含口令，禁止提交或粘贴到共享记录。停止必须用 `stack down`（等价于仅对该栈执行 `down -v --remove-orphans` 并释放端口租约）；不要用全局 `docker compose down` 或清理旧 `portfolio_*` 容器。租约过期不会自动重建或回收，需要显式释放。
