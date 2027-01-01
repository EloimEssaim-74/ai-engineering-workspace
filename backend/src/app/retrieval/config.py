from dataclasses import dataclass
from pathlib import Path

from .exceptions import InvalidInput

MODEL_DIR = Path(__file__).resolve().parents[4] / ".work" / "bge-small-zh"
PREFIX = "为这个句子生成表示以用于检索相关文章："


@dataclass(frozen=True)
class Config:
    model_dir: Path = MODEL_DIR
    dimension: int = 512
    max_tokens: int = 512
    k1: float = 1.5
    b: float = 0.75
    rrf_k: int = 60
    candidates: int = 20

    def __post_init__(self):
        if not (type(self.dimension) is int and self.dimension > 0 and 4 <= self.max_tokens <= 512
                and self.k1 > 0 and 0 <= self.b <= 1
                and self.rrf_k > 0 and self.candidates > 0):
            raise InvalidInput("invalid retrieval configuration")
