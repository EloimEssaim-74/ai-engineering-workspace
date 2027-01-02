"""ASGI factory for a server configured with project-local environment variables."""
import os
from app.api.asgi import create_app
from app.infra.postgres import connect


def factory():
    origin = os.environ["P02_ORIGIN"]
    if not origin.startswith("https://") or origin.endswith("/"):
        raise ValueError("P02_ORIGIN must be an exact HTTPS origin without trailing slash")
    return create_app(connect, origin)
