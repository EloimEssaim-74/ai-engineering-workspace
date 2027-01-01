from unittest.mock import Mock
from app.retrieval.retrievers.dense import DenseRetriever
from app.retrieval.schemas import Scope


def test_delegation(encoder, scope):
    index = Mock()
    index.search.return_value = []
    assert DenseRetriever(encoder, index).search("住宿", scope, 4) == []
    index.search.assert_called_once_with([1., 0.], scope, 4)


def test_no_work(scope):
    enc = Mock()
    dense = DenseRetriever(enc, Mock())
    assert dense.search("x", scope, 0) == []
    assert dense.search("x", Scope("A", frozenset()), 2) == []
    enc.encode_query.assert_not_called()
