"""DB 読み書き(db/README.md の日次更新手順に対応)。トランザクション管理は呼び出し側。"""
from __future__ import annotations

import datetime as dt
import math

import pandas as pd
import psycopg

from metrics import calc_metrics
from providers.base import Symbol

_METRIC_COLS = ["price", "cost100", "chg1d", "ret1m", "ret3m", "pos52", "dev25", "volratio",
                "turnover", "uptrend"]


def _null(x):
    """NaN / inf -> None(NULL)。"""
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


# --- symbols -------------------------------------------------------------

def upsert_symbols(conn: psycopg.Connection, symbols: list[Symbol]) -> int:
    """一覧を upsert し、一覧から消えた銘柄は is_active=false にする(行は消さない)。"""
    rows = [(s.code, s.name, s.market, s.sector) for s in symbols]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO symbols (code, name, market, sector, is_active, updated_at) "
            "VALUES (%s, %s, %s, %s, true, now()) "
            "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, market = EXCLUDED.market, "
            "sector = EXCLUDED.sector, is_active = true, updated_at = now() "
            # 変化が無ければ触らない(再実行で updated_at も含めて同一になる)
            "WHERE (symbols.name, symbols.market, symbols.sector, symbols.is_active) "
            "IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.market, EXCLUDED.sector, true)", rows)
        cur.execute("UPDATE symbols SET is_active = false, updated_at = now() "
                    "WHERE is_active AND NOT (code = ANY(%s))", ([r[0] for r in rows],))
    return len(rows)


# --- daily_prices --------------------------------------------------------

def _price_rows(code: str, df: pd.DataFrame):
    df = df.dropna(subset=["Close"])  # Close が NaN の行は捨てる
    idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
    df = df.set_index(idx.normalize())
    df = df[~df.index.duplicated(keep="last")]
    for ts, r in zip(df.index, df.itertuples(index=False)):
        vol = 0 if pd.isna(r.Volume) else int(round(float(r.Volume)))
        yield (code, ts.date(), _null(_f(r.Open)), _null(_f(r.High)), _null(_f(r.Low)),
               float(r.Close), vol)


def _f(x):
    return None if pd.isna(x) else float(x)


def replace_daily_prices(conn: psycopg.Connection, frames: dict[str, pd.DataFrame]) -> int:
    """銘柄ごとに取得期間 [min, max] の既存行を削除してから挿入する(期間外は残す)。

    symbols に無いコードは無視する。挿入した行数を返す。
    """
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE staging_prices (LIKE daily_prices) ON COMMIT DROP")
        with cur.copy("COPY staging_prices (code, date, open, high, low, close, volume) "
                      "FROM STDIN") as cp:
            for code in sorted(frames):
                for row in _price_rows(code, frames[code]):
                    cp.write_row(row)
        cur.execute("DELETE FROM staging_prices WHERE code NOT IN (SELECT code FROM symbols)")
        cur.execute(
            "DELETE FROM daily_prices p USING "
            "(SELECT code, min(date) AS d0, max(date) AS d1 FROM staging_prices GROUP BY code) r "
            "WHERE p.code = r.code AND p.date BETWEEN r.d0 AND r.d1")
        cur.execute("INSERT INTO daily_prices SELECT * FROM staging_prices")
        n = cur.rowcount
        cur.execute("DROP TABLE staging_prices")
    return n


def load_recent_prices(conn: psycopg.Connection, days: int = 400) -> dict[str, pd.DataFrame]:
    """アクティブ銘柄の直近 days 日(DB 内の最新日基準)の日足を code -> DataFrame で返す。"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT p.code, p.date, p.open, p.high, p.low, p.close, p.volume "
            "FROM daily_prices p JOIN symbols s USING (code) "
            "WHERE s.is_active AND p.date >= (SELECT max(date) FROM daily_prices) - %s "
            "ORDER BY p.code, p.date", (days,))
        rows = cur.fetchall()
    return _price_frames(rows)


def _price_frames(rows) -> dict[str, pd.DataFrame]:
    if not rows:
        return {}
    df = pd.DataFrame(rows, columns=["code", "date", "Open", "High", "Low", "Close", "Volume"])
    df["date"] = pd.to_datetime(df["date"])
    df[["Open", "High", "Low", "Close"]] = df[["Open", "High", "Low", "Close"]].astype(float)
    out = {}
    for code, g in df.groupby("code", sort=True):
        out[code] = g.drop(columns="code").set_index("date")
    return out


# --- metrics_latest ------------------------------------------------------

def rebuild_metrics_latest(conn: psycopg.Connection, frames: dict[str, pd.DataFrame]) -> int:
    """全件 DELETE 後、frames(DB から読んだ日足)から calc_metrics で再計算して挿入する。"""
    rows = []
    for code in sorted(frames):
        m = calc_metrics(frames[code])
        if m is None:
            continue
        rows.append((code, dt.date.fromisoformat(m["date"]),
                     *(_null(m[k]) for k in _METRIC_COLS)))
    with conn.cursor() as cur:
        cur.execute("DELETE FROM metrics_latest")
        cur.executemany(
            "INSERT INTO metrics_latest (code, as_of, " + ", ".join(_METRIC_COLS) + ") "
            "VALUES (" + ", ".join(["%s"] * (2 + len(_METRIC_COLS))) + ")", rows)
    return len(rows)


# --- batch_runs ----------------------------------------------------------

def start_run(conn: psycopg.Connection, job: str, provider: str) -> int:
    return conn.execute("INSERT INTO batch_runs (job, provider, status) "
                        "VALUES (%s, %s, 'running') RETURNING id", (job, provider)).fetchone()[0]


def finish_run(conn: psycopg.Connection, run_id: int, *, data_date: dt.date | None,
               symbols_count: int, prices_count: int, metrics_count: int) -> None:
    conn.execute("UPDATE batch_runs SET status = 'succeeded', finished_at = now(), "
                 "data_date = %s, symbols_count = %s, prices_count = %s, metrics_count = %s "
                 "WHERE id = %s", (data_date, symbols_count, prices_count, metrics_count, run_id))


def fail_run(conn: psycopg.Connection, run_id: int, error: str) -> None:
    conn.execute("UPDATE batch_runs SET status = 'failed', finished_at = now(), error = %s "
                 "WHERE id = %s", (error, run_id))


def export_metrics(conn: psycopg.Connection) -> list[dict]:
    """metrics_latest + 銘柄情報(JSON 静的配信用)。code 順。"""
    with conn.cursor() as cur:
        cur.execute("SELECT m.code, s.name, s.market, s.sector, m.as_of, "
                    + ", ".join("m." + c for c in _METRIC_COLS) +
                    " FROM metrics_latest m JOIN symbols s USING (code) WHERE s.is_active ORDER BY m.code")
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def load_export_prices(conn: psycopg.Connection, codes: list[str]) -> dict[str, pd.DataFrame]:
    """指定銘柄の直近250本を日付順に取得(暦日数では制限しない)。"""
    rows = conn.execute(
        "SELECT s.code, p.date, p.open, p.high, p.low, p.close, p.volume "
        "FROM symbols s CROSS JOIN LATERAL ("
        "SELECT date, open, high, low, close, volume FROM daily_prices "
        "WHERE code = s.code ORDER BY date DESC LIMIT 250) p "
        "WHERE s.code = ANY(%s) ORDER BY s.code, p.date", (codes,)).fetchall()
    return _price_frames(rows)


def latest_successful_provider(conn: psycopg.Connection) -> str:
    row = conn.execute(
        "SELECT provider FROM batch_runs WHERE job = 'daily_update' AND status = 'succeeded' "
        "ORDER BY finished_at DESC, id DESC LIMIT 1").fetchone()
    if row is None:
        raise RuntimeError("成功した daily_update がありません")
    return row[0]
