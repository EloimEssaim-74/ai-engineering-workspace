from unittest.mock import Mock
import pytest
from app.retrieval.schemas import Hit
from app.retrieval.exceptions import ScopeViolation
from app.retrieval.retrievers.hybrid import HybridRetriever


def source(*hits):
    adapter = Mock()
    adapter.search.return_value = list(hits)
    return adapter


def test_fusion(docs, scope):
    dense = source(Hit(docs[0], 999), Hit(docs[1], .01))
    sparse = source(Hit(docs[1], .001))
    out = HybridRetriever(dense, sparse).search("x", scope, 1)
    dense.search.assert_called_once_with("x", scope, 20)
    assert len(out) == 1 and out[0].chunk == docs[1]
    assert out[0].score == pytest.approx(1/62 + 1/61)


def test_tie(docs, scope):
    d, s = source(Hit(docs[1], .5)), source(Hit(docs[0], 9))
    assert [h.chunk for h in HybridRetriever(d, s).search("x", scope, 3)] == docs[1::-1]


def test_leak(docs, scope):
    with pytest.raises(ScopeViolation):
        HybridRetriever(source(), source(Hit(docs[-1], 1))).search("x", scope, 1)
