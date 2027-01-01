import pytest
from app.retrieval.embeddings.bge import BGEEmbedding
from app.retrieval.service import RetrievalService


@pytest.mark.model
def test_pipeline(docs, scope):
    svc = RetrievalService(BGEEmbedding())
    svc.replace_documents(docs)
    for tenant, target in [("A", docs[0]), ("B", docs[3])]:
        hits = svc.search("住宿", type(scope)(tenant, scope.kbs), 2)
        assert hits[0].chunk == target
        assert all(h.chunk.tenant == tenant and h.chunk.kb == "public" for h in hits)
