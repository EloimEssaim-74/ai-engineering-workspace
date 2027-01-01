from unittest.mock import Mock
import pytest
from app.retrieval.service import RetrievalService
from app.retrieval.config import Config
from app.retrieval.schemas import Scope, Hit
from app.retrieval.exceptions import InvalidInput, ScopeViolation


def test_snapshot(encoder, docs, scope):
    svc = RetrievalService(encoder, Config(dimension=2))
    assert svc.search("住宿", scope) == []
    svc.replace_documents(docs)
    with pytest.raises(InvalidInput):
        svc.replace_documents([docs[1], docs[1]])
    assert svc.search("住宿", scope, 1)[0].chunk == docs[0]
    assert svc.search("住宿", Scope("A", frozenset())) == []
    assert svc.search("住宿", Scope("B", scope.kbs))[0].chunk == docs[3]
    svc.replace_documents([])
    assert svc.search("住宿", scope) == []


def test_blank(encoder, scope):
    with pytest.raises(InvalidInput):
        RetrievalService(encoder).search(" ", scope)


@pytest.mark.parametrize("stage", ["before", "after"])
def test_rerank_boundary(stage, encoder, docs, scope):
    bad, good = Hit(docs[2], 1), Hit(docs[0], 1)
    reranker = Mock()
    svc = RetrievalService(encoder, reranker=reranker)
    svc.retriever = Mock()
    svc.retriever.search.return_value = [bad if stage == "before" else good]
    reranker.rerank.return_value = [bad]
    with pytest.raises(ScopeViolation):
        svc.search("住宿", scope)
    assert reranker.rerank.call_count == (0 if stage == "before" else 1)
