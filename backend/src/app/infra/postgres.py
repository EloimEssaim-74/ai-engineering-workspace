"""P02 production composition boundary. No default or administrative DSN."""
import os


def connect(dsn=None):
    import psycopg

    db = psycopg.connect(dsn if dsn is not None else os.environ["P02_APP_DSN"], autocommit=True)
    try:
        role = db.execute("""SELECT rolsuper,rolbypassrls,
            pg_has_role(current_user,'p02_app','USAGE')
            FROM pg_roles WHERE rolname=current_user""").fetchone()
        if role != (False, False, True):
            raise RuntimeError("P02_APP_DSN must use a nonprivileged application login")
        owns = db.execute("""SELECT EXISTS(SELECT FROM pg_class
            WHERE relnamespace='public'::regnamespace AND relname IN
            ('tenant','membership','document','document_version','document_chunk','ingest_job','upload_request')
            AND pg_has_role(current_user,relowner,'USAGE'))""").fetchone()[0]
        if owns:
            raise RuntimeError("application must not own tenant tables")
        return db
    except BaseException:
        db.close()
        raise
