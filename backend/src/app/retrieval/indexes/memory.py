from math import hypot, isfinite, fsum

from ..exceptions import InvalidInput
from ..schemas import Chunk, Hit, Key, Scope, Vector


class MemoryIndex:
    def __init__(self, dimension: int = 512):
        if dimension <= 0:
            raise InvalidInput("dimension must be positive")
        self.dimension = dimension
        self.rows: dict[Key, tuple[Chunk, Vector]] = {}

    def add(self, chunk: Chunk, vector: Vector) -> None:
        """Reject duplicates, wrong dimensions, nonfinite and zero. Copy vector."""
        if chunk.key in self.rows:
            raise InvalidInput("duplicate chunk")
        self.rows[chunk.key] = (chunk, self._unit(vector))

    def _unit(self, vector: Vector) -> Vector:
        if len(vector) != self.dimension:
            raise InvalidInput("invalid dimension")
        length = hypot(*vector)
        if not length or not isfinite(length):
            raise InvalidInput("invalid norm")
        return [x / length for x in vector]

    def search(self, vector: Vector, scope: Scope, k: int) -> list[Hit]:
        """Validate query, filter before cosine scoring. Stable ties. k<=0 -> []."""
        query = self._unit(vector)
        if k <= 0:
            return []
        hits = [Hit(chunk, fsum(x*y for x, y in zip(query, row)))
                for chunk, row in self.rows.values() if scope.allows(chunk)]
        return sorted(hits, key=lambda hit: -hit.score)[:k]
