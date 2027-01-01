class RetrievalError(Exception):
    """Base error at the retrieval boundary."""


class InvalidInput(RetrievalError, ValueError):
    """Blank text, invalid vector, duplicate key or invalid configuration."""


class ModelUnavailable(RetrievalError):
    """Local model missing or unusable."""


class ScopeViolation(RetrievalError):
    """An adapter returned a chunk outside the supplied scope."""
