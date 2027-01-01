"""Synthetic single-process index benchmark, excluding model and ingestion."""
import platform
import random
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from app.retrieval.indexes.memory import MemoryIndex
from app.retrieval.schemas import Chunk, Scope

if __name__ == "__main__":
    print(sys.executable, platform.platform(), "CPU seed=42 N=1000 D=512 k=5 warmup=3 n=30")
    rng = random.Random(42)
    index = MemoryIndex()
    scope = Scope("A", frozenset({"public"}))
    for i in range(1000):
        index.add(Chunk("A", "public", str(i), str(i)), [rng.uniform(-1, 1) for _ in range(512)])
    times = []
    for i in range(33):
        q = [rng.uniform(-1, 1) for _ in range(512)]
        start = time.perf_counter()
        hits = index.search(q, scope, 5)
        elapsed = (time.perf_counter() - start) * 1000
        assert len(hits) == 5 and all(scope.allows(h.chunk) for h in hits)
        if i >= 3:
            times.append(elapsed)
    print("ms", times, "median", median(times), "p95", sorted(times)[28])
