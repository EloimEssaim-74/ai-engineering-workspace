# 性能验证子代理

先读根 AGENTS.md 和 docs/plan.md，仅维护 benchmarks/ 脚本，原始输出写入本轮独立 results/ 子目录。索引脚本由 db/ 提供。固定种子、数据规模和查询参数，分别测窄与宽日期区间。每组预热后至少运行 30 次，报告中位数、P95 与 EXPLAIN (ANALYZE, BUFFERS)。结果集不一致则停止比较并记录差异。
