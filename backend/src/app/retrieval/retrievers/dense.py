from ..interfaces import Encoder, Index
from ..schemas import Hit, Scope


class DenseRetriever:
    def __init__(self, encoder: Encoder, index: Index):
        self.encoder, self.index = encoder, index

    def search(self, query: str, scope: Scope, k: int) -> list[Hit]:
        """Delegate to encoder and index. No work for empty grants or k<=0."""
        if not scope.kbs or k <= 0:
            return []
        return self.index.search(self.encoder.encode_query(query), scope, k)
