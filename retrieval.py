def retrieve(query: list[float], chunks: dict[str, list[float]], k: int) -> list[str]:
    """按余弦相似度降序返回前 k 个片段 ID。输入均为同维非零向量。

    同分保持输入顺序，k <= 0 返回空列表，k 超过片段数则返回全部。
    """
    if k <= 0 or not chunks:
        return []

    # 预先计算 query 的模长平方
    query_norm_sq = sum(x * x for x in query)

    scored: list[tuple[float, int, str]] = []

    for index, (chunk_id, vector) in enumerate(chunks.items()):
        dot = 0.0
        vector_norm_sq = 0.0

        for q, v in zip(query, vector):
            dot += q * v
            vector_norm_sq += v * v

        # 防御性处理；题目保证输入为非零向量
        if query_norm_sq == 0.0 or vector_norm_sq == 0.0:
            similarity = 0.0
        else:
            similarity = dot / ((query_norm_sq * vector_norm_sq) ** 0.5)

        scored.append((similarity, index, chunk_id))

    # 按相似度降序；同分时按原始输入顺序 index 升序
    scored.sort(key=lambda item: (-item[0], item[1]))

    return [chunk_id for _, _, chunk_id in scored[:k]]
