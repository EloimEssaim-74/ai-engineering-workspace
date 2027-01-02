# 当前交接 · Enterprise Agent RAG

2027-01-02 · M03 / v0.3 项目工程验收通过，待 CTRL 独立复核与合并。用户桌面验收提交 a9f7602，双轮 PostgreSQL 迁移、RLS、M02 8 项及 M03 14 项测试全部通过。个人 D 待验。 见 [M03](M03.md)。下一步交 CTRL 按证据独立复核与合并主线；未进入 M01-B/M04。旧日志与 WIP 均保留。以下为历史。

2027-01-02 · 用户首轮桌面 M03 迁移与 RLS SQL 已成功，但 pytest 临时根创建 WinError 5，未到业务测试。已改为 Python 专属系统临时目录、提前运行 tmp_path 预检，Codex 预检通过，完整重跑仍受 Docker 管道拒绝。见 [M03 修复记录](M03.md)，下一步普通桌面 PowerShell 重跑 infra/verify_m03.ps1；不进入 M04。

2027-01-02 · M03 入库开发与非 Docker 验收完成（29 项通过，原始 3 项通过，11 项后续未选）；真实 PostgreSQL 双轮验收由用户执行，尚未通过。M02 e783607 已由 CTRL 完成实库验收。 见 [M03](M03.md)。当前分支 feat/m03-ingestion，下一步只执行 infra/verify_m03.ps1、核对 PASS 与 CTRL 交接；未进入 M04。以下为历史记录。

2027-01-02 · [M02-B 验收与阻塞](M02.md)。FastAPI 合同通过，22 项通过、11 项后续失败。Docker 管道拒绝、psycopg 缺包，下一步仅补 PostgreSQL 实测。以下为历史记录。

2027-01-01 · [M02 更新与 CTRL 交接](M02.md)。M01 基础检索 1707f15，M02 应用层通过，PostgreSQL RLS 和 FastAPI 接入待验。下一步仅补 M02 验收。下方为历史记录。

## 2027-01-01 · M00 完成，M01 待实现

独立 main 已初始化，尚无提交和远端。目录与六份子规则见[协作入口](../AGENTS.md)。不改原基线。继续深入 Coding，由用户独立实现 [BGE](../backend/src/app/retrieval/embeddings/bge.py)。先在 backend 运行 .venv/Scripts/python.exe -B -m pytest -s -x -k embedding，验证缺模型异常、查询前缀、512 维和批次顺序。再按 [M01](M01.md) 推进。

本机 Windows、Python 3.10.22、CPU。项目根运行 backend/.venv/Scripts/python.exe -B -m unittest -v test_retrieval，3 项通过，退出 0。[基线日志](../results/20270101_m00/check.log)。进入 backend 运行 .venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -s --tb=short，3 项通过、23 项失败，退出 1。[本机失败记录](../results/20270101_m00/full.log)。未验收生成、真实隔离、延迟与吞吐。以下为原交接。

## 当前分工

深入 Coding。用户实现核心业务和算法，助手提供整模块任务包并验收。若工具不自动加载项目指令，开场可直接发送“先读项目根目录 AGENTS.md 和 docs/handoff.md，按其中规则只读接手”。

## 已有证据

- [项目计划](plan.md) 估算 20 周、每周 15 小时。[目标架构](design.md) 与 [验收矩阵](quality.md) 已写好，平台尚未实现。
- 用户已实现 [余弦 Top-K](../retrieval.py)，[三组单测](../test_retrieval.py) 历史通过。本次建交接未复跑。
- [本地 BGE 示范](../results/20261227_bge/demo.py) 由助手完成。历史环境为 Python 3.10.22、CPU、ONNX Runtime，输出 512 维。[原问](../results/20261227_bge/run.log) 正确片段排第二，[改写](../results/20261227_bge/rewrite.log) 后排第一。用户独立编码器尚待实现。
- 本机有 .venv 和 .work，换机器先核对解释器、依赖和模型文件，不假设随仓库迁移。项目根使用本地解释器执行 `python -B -m unittest -v test_retrieval` 可复查基线。

## 下一步 · M01 检索引擎

2026-12-29 已交付 [M01 任务包](M01.md)、backend/src/app/retrieval/、backend/tests/、backend/uv.lock 与独立 backend/.venv。下一步用户完成 embeddings/bge.py。原实现未迁移。新环境 Python 3.10.22 CPU 复跑 [原三项和历史示范](../results/20261229_m01/check.log) 成功。调整测试初始化后以 [最终全量日志](../results/20261229_m01/full.log) 为准，3 项环境检查通过，23 项因核心实现留空而失败。性能基准未跑，未验收用户实现。

开发顺序为 BGE 编码 → 内存索引 → 稠密检索 → BM25 → RRF 融合 → 统一服务 → 集成评测。重排只预留接口。以模拟授权范围测试同名制度跨租户隔离，不能据此标记真实鉴权已完成。

M01 是开发任务编号，R1–R6 是产品需求编号。M01 约 20 小时为跨迭代估算，首轮优先编码和基线，后续混合检索仍按计划验收。未验证本地生成模型容量和平台性能。
