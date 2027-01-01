from ..config import Config
from ..interfaces import Retriever
from ..schemas import Hit, Scope


class HybridRetriever:
    def __init__(self, dense: Retriever, sparse: Retriever, config: Config = Config()):
        self.dense, self.sparse, self.config = dense, sparse, config

    def search(self, query: str, scope: Scope, k: int) -> list[Hit]:
        """Fuse authorized rankings by key, dense first. Reject scope violations."""
        raise NotImplementedError("M01-05")
