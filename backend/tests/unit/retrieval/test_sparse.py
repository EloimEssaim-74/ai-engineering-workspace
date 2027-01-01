from math import log
import pytest
from app.retrieval.retrievers.sparse import tokenize, BM25Retriever
from app.retrieval.schemas import Chunk


def test_tokens():
    assert tokenize("差旅，PDF12 / A!") == ["差", "旅", "pdf12", "a"]


def test_local_stats(docs, scope):
    engine = BM25Retriever(docs, tokenizer=str.split)
    hits = engine.search("住宿 住宿", scope, 4)
    assert [h.chunk for h in hits] == docs[:1]
    assert hits[0].score == pytest.approx(log(2)*2.5/(1+1.5*(.25+.75*2/1.5)))
    assert engine.search("食堂", scope, 5) == []


def test_tf(scope):
    docs = [Chunk("A", "public", str(i), t) for i, t in enumerate(["x y", "x x"])]
    engine = BM25Retriever(docs, tokenizer=str.split)
    assert engine.search("x", scope, 1)[0].chunk == docs[1]
    assert BM25Retriever([]).search("x", scope, 1) == []
