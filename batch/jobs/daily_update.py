"""日次更新ジョブ(Phase 1: JSON出力のみ。DB投入は Phase 2)。

使い方: python -m jobs.daily_update --provider demo [--out PATH]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

from metrics import calc_metrics
from providers import get_provider

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "output" / "metrics_latest.json"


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="日次更新(指標計算)")
    ap.add_argument("--provider", default=None, help="demo / yfinance_dev(既定: DATA_PROVIDER)")
    ap.add_argument("--max-price", type=float, default=600)
    ap.add_argument("--min-price", type=float, default=0)
    ap.add_argument("--min-turnover", type=float, default=5_000_000)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)

    provider = get_provider(a.provider)
    rows = compute_rows(provider, a.min_price, a.max_price, a.min_turnover)
    rows = [{k: _clean(v) for k, v in r.items()} for r in rows]
    payload = {"attribution": provider.attribution,
               "data_date": max((r["date"] for r in rows), default=None),
               "count": len(rows), "rows": rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True),
                     encoding="utf-8")
    print(f"完了: {len(rows)}銘柄 -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
