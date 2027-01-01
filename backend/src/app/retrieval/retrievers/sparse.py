from collections.abc import Callable, Sequence
from ..config import Config
from ..schemas import Chunk, Hit, Scope


def tokenize(text: str) -> list[str]:
    """One token per Han character, lowercase ASCII alphanumeric runs."""
    raise NotImplementedError("M01-04 tokenize")


class BM25Retriever:
    def __init__(self, chunks: Sequence[Chunk], config: Config = Config(),
                 tokenizer: Callable[[str], list[str]] = tokenize):
        self.chunks, self.config, self.tokenizer = tuple(chunks), config, tokenizer

    def search(self, query: str, scope: Scope, k: int) -> list[Hit]:
        """Compute corpus statistics only on visible rows. Positive hits only."""
        raise NotImplementedError("M01-04 BM25")
