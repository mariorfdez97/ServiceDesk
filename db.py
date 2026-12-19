import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def database_password():
    credentials = os.environ.get("CREDENTIALS_DIRECTORY")
    if credentials:
        return (Path(credentials) / "db-password").read_text(encoding="utf-8")
    return os.environ["SERVICEDESK_DB_PASSWORD"]


def connect_db():
    return psycopg.connect(
        host=os.getenv("SERVICEDESK_DB_HOST", "127.0.0.1"),
        dbname=os.getenv("SERVICEDESK_DB_NAME", "servicedesk"),
        user="servicedesk_app",
        password=database_password(),
        connect_timeout=5,
        row_factory=dict_row,
    )
