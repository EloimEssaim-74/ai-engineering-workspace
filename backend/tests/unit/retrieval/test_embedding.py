import pytest
import numpy as np
from app.retrieval.config import Config, PREFIX
from app.retrieval.embeddings.bge import BGEEmbedding
from app.retrieval.exceptions import InvalidInput, ModelUnavailable


def test_missing(tmp_path):
    with pytest.raises(ModelUnavailable):
        BGEEmbedding(Config(model_dir=tmp_path))


@pytest.mark.model
def test_query():
    model = BGEEmbedding()
    v = model.encode_query("住宿")
    assert isinstance(v, list) and len(v) == 512 and np.isfinite(v).all()
    assert np.linalg.norm(v) > 0
    np.testing.assert_allclose(v, model.encode(PREFIX + "住宿"), atol=1e-5)
    assert not np.allclose(v, model.encode_query("火车票"))


@pytest.mark.model
def test_documents(docs):
    model = BGEEmbedding()
    data = {d.key: d.text for d in docs}
    out = model.encode_documents(data)
    assert list(out) == list(data)
    for key, text in data.items():
        np.testing.assert_allclose(out[key], model.encode(text), atol=1e-5)
    assert model.encode_documents({}) == {}


@pytest.mark.model
def test_limits():
    model = BGEEmbedding()
    for method in (model.encode, model.encode_query):
        with pytest.raises(InvalidInput):
            method("  ")
    assert len(model.encode("差旅" * 600)) == 512
