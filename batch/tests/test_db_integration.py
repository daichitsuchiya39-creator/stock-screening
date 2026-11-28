"""DB 統合テスト。DATABASE_URL が無ければスキップ。セッションごとに使い捨て DB を作って破棄する。"""
import math
import os
import uuid
from pathlib import Path

import pandas as pd
import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from db import connect, repository
from db.migrate import migrate
from jobs import daily_update
from providers.base import Symbol
from providers.demo import DemoProvider

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"),
                                reason="DATABASE_URL 未設定")
FIXTURE = Path(__file__).resolve().parents[2] / "reference" / "fixtures" / "demo_metrics.csv"
TABLES = {"symbols": "code", "daily_prices": "code, date", "metrics_latest": "code"}


@pytest.fixture
def db_url():
    admin_url = os.environ["DATABASE_URL"]
    name = "test_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    url = make_conninfo(admin_url, dbname=name)
    try:
        yield url
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def migrated(db_url):
    with connect(db_url) as conn:
        migrate(conn)
    return db_url


def dump(url):
    with connect(url) as conn:
        return {t: conn.execute(f"SELECT * FROM {t} ORDER BY {o}").fetchall()
                for t, o in TABLES.items()}


def runs(url):
    with connect(url) as conn:
        return conn.execute("SELECT status, error FROM batch_runs ORDER BY id").fetchall()


def run_job(url, provider=None):
    return daily_update.run(provider or DemoProvider(), "demo", database_url=url)


def test_migrate_twice_is_noop(db_url):
    with connect(db_url) as conn:
        assert migrate(conn) == ["001_init.sql"]
        assert migrate(conn) == []
        assert conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 1


def test_job_idempotent(migrated):
    assert run_job(migrated) == 0
    first = dump(migrated)
    assert len(first["metrics_latest"]) > 0
    assert run_job(migrated) == 0
    assert dump(migrated) == first
    assert [r[0] for r in runs(migrated)] == ["succeeded", "succeeded"]


def test_metrics_match_reference(migrated):
    assert run_job(migrated) == 0
    exp = pd.read_csv(FIXTURE, encoding="utf-8-sig", dtype={"コード": str}).set_index("コード")
    cols = {"price": "株価", "cost100": "100株の金額", "chg1d": "前日比%", "ret1m": "1ヶ月騰落%",
            "ret3m": "3ヶ月騰落%", "pos52": "52週レンジ位置%", "dev25": "25日線乖離%",
            "volratio": "出来高倍率(5日/20日)", "turnover": "日平均売買代金"}
    with connect(migrated) as conn:
        rows = {r["code"]: r for r in repository.export_metrics(conn)}
    for code in exp.index:
        r, e = rows[code], exp.loc[code]
        for k, col in cols.items():
            if math.isnan(e[col]):
                assert r[k] is None
            else:
                # 出来高は bigint に丸めて保存するため、出来高由来の指標は丸め誤差(~1e-5)を許容
                rel = 1e-4 if k in ("volratio", "turnover") else 1e-6
                assert r[k] == pytest.approx(e[col], abs=1e-6, rel=rel), (code, k)
        assert r["uptrend"] == bool(e["上昇トレンド"])


class Subset(DemoProvider):
    def __init__(self, drop):
        super().__init__()
        self.drop = drop

    def list_symbols(self):
        return [s for s in super().list_symbols() if s.code != self.drop]


def test_removed_symbol_deactivated(migrated):
    assert run_job(migrated) == 0
    code = DemoProvider().list_symbols()[0].code
    assert run_job(migrated, Subset(code)) == 0
    with connect(migrated) as conn:
        assert conn.execute("SELECT is_active FROM symbols WHERE code=%s", (code,)).fetchone() == (False,)
        assert conn.execute("SELECT count(*) FROM metrics_latest WHERE code=%s", (code,)).fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM daily_prices WHERE code=%s", (code,)).fetchone()[0] > 0


def test_failure_rolls_back_and_records(migrated, monkeypatch):
    assert run_job(migrated) == 0
    before = dump(migrated)

    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(repository, "rebuild_metrics_latest", boom)
    assert run_job(migrated, Subset(DemoProvider().list_symbols()[0].code)) == 1
    assert dump(migrated) == before
    r = runs(migrated)
    assert [x[0] for x in r] == ["succeeded", "failed"]
    assert "boom" in r[1][1]


def test_nan_close_skipped_and_volume_rounded(migrated):
    idx = pd.bdate_range("2026-01-05", periods=3)
    df = pd.DataFrame({"Open": [1.0, 2, 3], "High": [1.0, 2, 3], "Low": [1.0, 2, 3],
                       "Close": [1.0, float("nan"), 3.0], "Volume": [10.4, 5.0, 10.6]}, index=idx)
    with connect(migrated) as conn:
        with conn.transaction():
            repository.upsert_symbols(conn, [Symbol("1111", "t", "m", "s")])
            assert repository.replace_daily_prices(conn, {"1111": df, "9999": df}) == 2
        assert conn.execute("SELECT volume FROM daily_prices ORDER BY date").fetchall() == [(10,), (11,)]


def test_concurrent_run_waits_for_lock(migrated):
    """別のジョブがロックを持っている間は、取得も始めずに待つ(古い取得結果での上書きを防ぐ)。"""
    import threading

    import psycopg

    fetched = threading.Event()

    class Watching(DemoProvider):
        def list_symbols(self):
            fetched.set()
            return super().list_symbols()

    holder = psycopg.connect(migrated, autocommit=True)
    holder.execute("SELECT pg_advisory_lock(hashtext(%s))", (daily_update.LOCK_KEY,))
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("rc", run_job(migrated, Watching())))
    t.start()
    try:
        assert not fetched.wait(1.0), "ロック保持中に取得が始まった"
    finally:
        holder.execute("SELECT pg_advisory_unlock(hashtext(%s))", (daily_update.LOCK_KEY,))
        holder.close()
    t.join(60)
    assert result.get("rc") == 0 and fetched.is_set()
