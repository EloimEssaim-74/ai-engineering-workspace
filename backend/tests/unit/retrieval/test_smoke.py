import pytest
from app.retrieval.config import Config, MODEL_DIR
from app.retrieval.exceptions import InvalidInput

pytestmark = pytest.mark.smoke


def test_policy(scope, docs):
    assert [scope.allows(c) for c in docs] == [True, True, False, False]
    assert len({c.key for c in docs}) == 4


def test_config():
    with pytest.raises(InvalidInput):
        Config(b=2)


@pytest.mark.model
def test_local_assets():
    import onnxruntime as ort
    from tokenizers import Tokenizer
    assert Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json")).get_vocab_size() > 0
    session = ort.InferenceSession(str(MODEL_DIR / "model_quantized.onnx"),
                                   providers=["CPUExecutionProvider"])
    assert session.get_outputs()[0].shape[-1] == 512
