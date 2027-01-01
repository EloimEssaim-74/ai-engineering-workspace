from typing import Protocol, Sequence
from .schemas import Chunk, Hit, Key, Scope, Vector


class Encoder(Protocol):
    def encode_query(self, text: str) -> Vector: ...
    def encode_documents(self, docs: dict[Key, str]) -> dict[Key, Vector]: ...


class Index(Protocol):
    def add(self, chunk: Chunk, vector: Vector) -> None: ...
    def search(self, vector: Vector, scope: Scope, k: int) -> list[Hit]: ...


class Retriever(Protocol):
    def search(self, query: str, scope: Scope, k: int) -> list[Hit]: ...


class Reranker(Protocol):
    def rerank(self, query: str, hits: Sequence[Hit]) -> list[Hit]: ...
