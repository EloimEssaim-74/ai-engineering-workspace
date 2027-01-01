from collections.abc import Sequence
from .config import Config
from .interfaces import Encoder, Reranker, Retriever
from .schemas import Chunk, Hit, Scope


class RetrievalService:
    def __init__(self, encoder: Encoder, config: Config = Config(),
                 reranker: Reranker | None = None):
        self.encoder, self.config, self.reranker = encoder, config, reranker
        self.retriever: Retriever | None = None

    def replace_documents(self, chunks: Sequence[Chunk]) -> None:
        """Trusted full snapshot only. Construct off to the side, swap on success."""
        raise NotImplementedError("M01-06 build")

    def search(self, query: str, scope: Scope, top_k: int = 5) -> list[Hit]:
        """Validate, retrieve, check grants before/after optional rerank, truncate."""
        raise NotImplementedError("M01-06 search")
