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
