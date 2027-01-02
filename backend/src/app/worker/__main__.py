"""Explicit foreground worker, one tick by default; no implicit background task."""
import argparse
import time
from contextlib import closing

from app.knowledge.service import Ingestion
from app.retrieval.embeddings.bge import BGEEmbedding
from app.worker.ingest import tick


def main():
    from app.infra.postgres import connect
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    model = BGEEmbedding()
    while True:
        with closing(connect()) as db:
            worked = tick(Ingestion(db), args.tenant, model)
        if not args.loop:
            break
        if not worked:
            time.sleep(2)


if __name__ == "__main__":
    main()
