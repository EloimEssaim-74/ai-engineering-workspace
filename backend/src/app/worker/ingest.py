"""One worker tick for a trusted, explicitly configured tenant."""
from app.identity.service import Denied
from app.knowledge.parsing import parse
from app.retrieval.exceptions import ModelUnavailable


def tick(service, tenant, encoder):
    lease = service.claim(tenant)
    if lease is None:
        return False
    try:
        pieces = parse(lease.filename, lease.raw)
        vectors = []
        for piece in pieces:
            service.renew(lease, completed=len(vectors), total=len(pieces))
            key = (tenant, lease.kb, str(len(vectors)))
            vectors.append(encoder.encode_documents({key: piece.text})[key])
        service.finish(lease, pieces, vectors)
    except Denied as exc:
        if exc.status != 409:
            try:
                service.fail(lease, "access_or_content_invalid", transient=False)
            except Denied:
                pass
    except (ModelUnavailable, OSError):
        try:
            service.fail(lease, "encoder_unavailable")
        except Denied:
            pass
    return True
