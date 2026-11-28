"""DB 接続。DATABASE_URL 環境変数(.env.example 参照)を読む。"""
from __future__ import annotations

import os

import psycopg


def connect(database_url: str | None = None) -> psycopg.Connection:
    """接続を返す(autocommit なし。トランザクションは呼び出し側で管理)。"""
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL が設定されていません(.env.example 参照)")
    return psycopg.connect(url)
