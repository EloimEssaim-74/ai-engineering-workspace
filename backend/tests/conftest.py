import pytest
from app.retrieval.schemas import Chunk, Scope


@pytest.fixture
def scope():
    return Scope("A", frozenset({"public"}))


@pytest.fixture
def docs():
    return [Chunk("A", "public", "1", "住宿 500"),
            Chunk("A", "public", "2", "火车票"),
            Chunk("A", "private", "1", "住宿 900"),
            Chunk("B", "public", "1", "住宿 800")]


class FakeEncoder:
    """Deterministic adapter for tests only."""
    def encode_query(self, text):
        return [1., 0.] if "住宿" in text else [0., 1.]

    def encode_documents(self, docs):
        return {key: self.encode_query(text) for key, text in docs.items()}


@pytest.fixture
def encoder():
    return FakeEncoder()
