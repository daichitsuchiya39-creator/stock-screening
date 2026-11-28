"""日次更新ジョブ(取得 -> PostgreSQL。手順は db/README.md)。

使い方:
  DATABASE_URL=... python -m jobs.daily_update --provider demo [--days 400] [--json-out PATH]

  --provider  demo / yfinance_dev(既定: DATA_PROVIDER)
  --days      取得期間(日、既定400)
  --json-out  成功後に metrics_latest + 銘柄情報を JSON で書き出す(静的配信用)
先に `python -m db.migrate` でスキーマを作っておくこと。失敗時は終了コード1。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
from pathlib import Path

from db import connect, repository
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


def _clean(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def write_json(conn, provider, path: Path) -> int:
    rows = [{k: (v.isoformat() if isinstance(v, dt.date) else _clean(v)) for k, v in r.items()}
            for r in repository.export_metrics(conn)]
    payload = {"attribution": provider.attribution,
               "data_date": max((r["as_of"] for r in rows), default=None),
               "count": len(rows), "rows": rows}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True),
                    encoding="utf-8")
    return len(rows)


MIN_FETCH_RATIO = 0.5


def check_fetch(symbols, frames) -> None:
    """取得元の障害で空や極端に少ない結果が返ったとき、既存データを壊さないよう中止する。"""
    if not symbols:
        raise RuntimeError("銘柄一覧が空です(取得元の障害の可能性)")
    ratio = len(frames) / len(symbols)
    if ratio < MIN_FETCH_RATIO:
        raise RuntimeError(f"日足を取得できた銘柄が少なすぎます: {len(frames)}/{len(symbols)}")


def run(provider, provider_name: str, days: int = 400, database_url: str | None = None,
        json_out: Path | None = None, today: dt.date | None = None) -> int:
    """日次更新を実行して終了コードを返す。"""
    today = today or dt.date.today()
    with connect(database_url) as conn:
        # 2. running 行を先にコミット
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (LOCK_KEY,))
            run_id = repository.start_run(conn, JOB, provider_name)
        try:
            # 3. 1トランザクション(失敗したら全体ロールバック)
            # 取得はネットワーク待ちが長いのでトランザクションの外で行う
            symbols = provider.list_symbols()
            frames = provider.fetch_daily([s.code for s in symbols],
                                          today - dt.timedelta(days=days), today)
            check_fetch(symbols, frames)
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (LOCK_KEY,))  # 1. 同時実行防止
                n_sym = repository.upsert_symbols(conn, symbols)
                n_prices = repository.replace_daily_prices(conn, frames)
                n_metrics = repository.rebuild_metrics_latest(
                    conn, repository.load_recent_prices(conn, 400))
                data_date = conn.execute("SELECT max(as_of) FROM metrics_latest").fetchone()[0]
                repository.finish_run(conn, run_id, data_date=data_date, symbols_count=n_sym,
                                      prices_count=n_prices, metrics_count=n_metrics)
        except Exception as e:  # ロールバック後に別トランザクションで failed を記録
            with conn.transaction():
                repository.fail_run(conn, run_id, f"{type(e).__name__}: {e}"[:2000])
            print(f"失敗: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(f"完了: 銘柄{n_sym} 日足{n_prices}行 指標{n_metrics}銘柄 データ日付={data_date}")
        if json_out:
            n = write_json(conn, provider, json_out)
            print(f"JSON: {n}銘柄 -> {json_out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="日次更新(取得 -> PostgreSQL)")
    ap.add_argument("--provider", default=None, help="demo / yfinance_dev(既定: DATA_PROVIDER)")
    ap.add_argument("--days", type=int, default=400, help="取得期間(日)")
    ap.add_argument("--json-out", type=Path, default=None, help="JSON 書き出し先(任意)")
    a = ap.parse_args(argv)
    provider = get_provider(a.provider)
    name = a.provider or os.environ.get("DATA_PROVIDER", "demo")
    return run(provider, name, a.days, json_out=a.json_out)


if __name__ == "__main__":
    sys.exit(main())
