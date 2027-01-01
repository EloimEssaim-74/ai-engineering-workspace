import pytest
from app.retrieval.indexes.memory import MemoryIndex
from app.retrieval.exceptions import InvalidInput


@pytest.mark.parametrize("vector", [[0, 0], [1], [1, float("nan")], [float("inf"), 1]])
def test_invalid(vector, docs, scope):
    index = MemoryIndex(2)
    with pytest.raises(InvalidInput):
        index.add(docs[0], vector)
    with pytest.raises(InvalidInput):
        index.search(vector, scope, 2)


def test_scope_before_top_k(docs, scope):
    index = MemoryIndex(2)
    for doc, v in zip(docs, [[100, 100], [3, 1], [1, 0], [1, 0]]):
        index.add(doc, v)
    out = index.search([1, 0], scope, 1)
    assert [h.chunk for h in out] == [docs[1]]
    assert out[0].score == pytest.approx(3 / 10**0.5)


def test_stable_and_copy(docs, scope):
    index = MemoryIndex(2)
    v = [1, 0]
    for d in docs[:2]:
        index.add(d, v)
    v[0] = -1
    hits = index.search([1, 0], scope, 9)
    assert [h.chunk for h in hits] == docs[:2]
    assert [h.score for h in hits] == pytest.approx([1, 1])
    assert index.search(v, scope, 0) == []
    with pytest.raises(InvalidInput):
        index.add(docs[0], v)
