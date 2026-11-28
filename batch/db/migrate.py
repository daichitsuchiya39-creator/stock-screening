"""マイグレーション適用。

使い方: DATABASE_URL=... python -m db.migrate
db/migrations/NNN_*.sql を番号順に適用し、schema_migrations に記録する。再実行しても何もしない。
"""
from __future__ import annotations

import sys
from pathlib import Path

import psycopg

from . import connect

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def migrate(conn: psycopg.Connection, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """未適用のマイグレーションを適用し、適用したバージョン名を返す。"""
    with conn.transaction():
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                     "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        # 同時実行でも二重適用しない
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('schema_migrations'))")
    applied = []
    for path in sorted(migrations_dir.glob("[0-9][0-9][0-9]_*.sql")):
        with conn.transaction():  # ファイルごとに1トランザクション
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('schema_migrations'))")
            done = conn.execute("SELECT 1 FROM schema_migrations WHERE version = %s",
                                (path.name,)).fetchone()
            if done:
                continue
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied


def main() -> int:
    with connect() as conn:
        applied = migrate(conn)
    print("適用:", ", ".join(applied) if applied else "なし(最新)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
