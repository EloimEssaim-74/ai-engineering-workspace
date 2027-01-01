import math
import pytest
from app.retrieval.config import Config
from app.retrieval.embeddings.bge import BGEEmbedding
from app.retrieval.exceptions import ModelUnavailable, InvalidInput
from app.retrieval.indexes.memory import MemoryIndex
from app.retrieval.retrievers.dense import DenseRetriever
from app.retrieval.schemas import Scope


@pytest.mark.model
def test_dense_isolation(docs):
    model = BGEEmbedding()
    index = MemoryIndex()
    batch = model.encode_documents({d.key: d.text for d in docs})
    assert list(batch) == [d.key for d in docs]
    for d in docs:
        assert math.hypot(*batch[d.key]) == pytest.approx(1)
        index.add(d, batch[d.key])
    for d in (docs[0], docs[3]):
        scope = Scope(d.tenant, {"public"})
        hits = DenseRetriever(model, index).search("住宿", scope, 10)
        print(d.tenant, [(h.chunk.key, h.score) for h in hits])
        assert hits[0].chunk == d and all(scope.allows(h.chunk) for h in hits)
    with pytest.raises(ModelUnavailable):
        BGEEmbedding(Config(dimension=8)).encode("住宿")
    with pytest.raises(InvalidInput):
        Config(dimension=True)
