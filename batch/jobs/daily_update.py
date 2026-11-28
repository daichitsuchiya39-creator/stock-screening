"""日次更新ジョブ(取得 -> PostgreSQL。手順は db/README.md)。

使い方:
  DATABASE_URL=... python -m jobs.daily_update --provider demo [--days 400] [--export-static [PATH]]

  --provider  demo / yfinance_dev(既定: DATA_PROVIDER)
  --days      取得期間(日、既定400)
  --export-static  成功後に静的 JSON を出力(既定: web/public/data。docs/phase3-spec.md)
先に `python -m db.migrate` でスキーマを作っておくこと。失敗時は終了コード1。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

from db import connect, repository
from jobs.export_static import DEFAULT_OUT, export_static
from metrics import calc_metrics
from providers import get_provider

JOB = "daily_update"
LOCK_KEY = "screener.daily_update"


def compute_rows(provider, min_price: float, max_price: float, min_turnover: float,
                 today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    syms = {s.code: s for s in provider.list_symbols()}
    frames = provider.fetch_daily(list(syms), today - dt.timedelta(days=370), today)
    rows = []
    for code in sorted(frames):
        m = calc_metrics(frames[code])
        if m is None or code not in syms:
            continue
        if not (min_price <= m["price"] <= max_price):
            continue
        if m["turnover"] < min_turnover:
            continue
        s = syms[code]
        rows.append({"code": code, "name": s.name, "market": s.market, "sector": s.sector, **m})
    return rows




MIN_FETCH_RATIO = 0.5


def check_fetch(symbols, frames) -> None:
    """取得元の障害で空や極端に少ない結果が返ったとき、既存データを壊さないよう中止する。"""
    if not symbols:
        raise RuntimeError("銘柄一覧が空です(取得元の障害の可能性)")
    codes = {s.code for s in symbols}
    ok = sum(1 for code, df in frames.items()
             if code in codes and df is not None and not df.empty
             and df["Close"].notna().any())
    if ok / len(symbols) < MIN_FETCH_RATIO:
        raise RuntimeError(f"日足を取得できた銘柄が少なすぎます: {ok}/{len(symbols)}")


def run(provider, provider_name: str, days: int = 400, database_url: str | None = None,
        today: dt.date | None = None, static_out: Path | None = None) -> int:
    """日次更新を実行して終了コードを返す。"""
    today = today or dt.date.today()
    with connect(database_url) as conn:
        # 1. セッション単位のロックで、取得から保存までを丸ごと直列化する。
        #    後から始まったジョブは待ってから取得するので、古い取得結果で上書きしない。
        with conn.transaction():
            conn.execute("SELECT pg_advisory_lock(hashtext(%s))", (LOCK_KEY,))
        try:
            # 2. running 行を先にコミット
            with conn.transaction():
                run_id = repository.start_run(conn, JOB, provider_name)
            try:
                # 取得はネットワーク待ちが長いのでトランザクションの外で行う
                symbols = provider.list_symbols()
                frames = provider.fetch_daily([s.code for s in symbols],
                                              today - dt.timedelta(days=days), today)
                check_fetch(symbols, frames)
                # 3. 1トランザクション(失敗したら全体ロールバック)
                with conn.transaction():
                    n_sym = repository.upsert_symbols(conn, symbols)
                    n_prices = repository.replace_daily_prices(conn, frames)
                    n_metrics = repository.rebuild_metrics_latest(
                        conn, repository.load_recent_prices(conn, 400))
                    data_date = conn.execute(
                        "SELECT max(as_of) FROM metrics_latest").fetchone()[0]
                    repository.finish_run(conn, run_id, data_date=data_date,
                                          symbols_count=n_sym, prices_count=n_prices,
                                          metrics_count=n_metrics)
            except Exception as e:  # ロールバック後に別トランザクションで failed を記録
                with conn.transaction():
                    repository.fail_run(conn, run_id, f"{type(e).__name__}: {e}"[:2000])
                print(f"失敗: {type(e).__name__}: {e}", file=sys.stderr)
                return 1
            print(f"完了: 銘柄{n_sym} 日足{n_prices}行 指標{n_metrics}銘柄 データ日付={data_date}")
            if static_out is not None:
                try:
                    latest = export_static(static_out, database_url=database_url)
                    print(f"静的 JSON: {latest['count']}銘柄 -> {static_out}")
                except Exception as e:
                    print(f"静的 JSON 出力失敗: {e}", file=sys.stderr)
                    return 1
        finally:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (LOCK_KEY,))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="日次更新(取得 -> PostgreSQL)")
    ap.add_argument("--provider", default=None, help="demo / yfinance_dev(既定: DATA_PROVIDER)")
    ap.add_argument("--days", type=int, default=400, help="取得期間(日)")
    ap.add_argument("--export-static", nargs="?", type=Path, const=DEFAULT_OUT,
                    default=None, help="成功後に静的 JSON を出力(既定: web/public/data)")
    a = ap.parse_args(argv)
    provider = get_provider(a.provider)
    name = a.provider or os.environ.get("DATA_PROVIDER", "demo")
    return run(provider, name, a.days, static_out=a.export_static)


if __name__ == "__main__":
    sys.exit(main())
