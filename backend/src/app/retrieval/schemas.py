from dataclasses import dataclass
from .exceptions import InvalidInput

Vector = list[float]
Key = tuple[str, str, str]


@dataclass(frozen=True)
class Chunk:
    tenant: str
    kb: str
    id: str
    text: str

    def __post_init__(self):
        if not all(x.strip() for x in (self.tenant, self.kb, self.id, self.text)):
            raise InvalidInput("chunk fields must be nonblank")

    @property
    def key(self) -> Key:
        return self.tenant, self.kb, self.id


@dataclass(frozen=True)
class Scope:
    """Trusted upstream read grants. Empty knowledge base set grants nothing."""
    tenant: str
    kbs: frozenset[str]

    def __post_init__(self):
        if not self.tenant.strip() or any(not kb.strip() for kb in self.kbs):
            raise InvalidInput("blank scope")
        object.__setattr__(self, "kbs", frozenset(self.kbs))

    def allows(self, chunk: Chunk) -> bool:
        return chunk.tenant == self.tenant and chunk.kb in self.kbs


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
