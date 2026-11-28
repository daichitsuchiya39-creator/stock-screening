"""指標計算(純粋関数)。reference/jp_cheap_stock_screener.py の calc_metrics / series_payload を移植。"""
from __future__ import annotations

import math

import pandas as pd


def calc_metrics(d: pd.DataFrame) -> dict | None:
    """調整後日足から最新指標を計算する。30本未満は None。"""
    d = d.dropna(subset=["Close"])
    if len(d) < 30:
        return None
    c, v = d["Close"], d["Volume"].fillna(0)
    last = float(c.iloc[-1])

    def ret(n):
        return (last / float(c.iloc[-n - 1]) - 1) * 100 if len(c) > n else math.nan

    ma25 = float(c.rolling(25).mean().iloc[-1])
    ma75 = float(c.rolling(75).mean().iloc[-1]) if len(c) >= 75 else math.nan
    hi = float(d["High"].tail(250).max())
    lo = float(d["Low"].tail(250).min())
    vol5, vol20 = float(v.tail(5).mean()), float(v.tail(20).mean())
    return {
        "price": last,
        "cost100": last * 100,
        "chg1d": ret(1),
        "ret1m": ret(21),
        "ret3m": ret(63),
        "pos52": (last - lo) / (hi - lo) * 100 if hi > lo else math.nan,
        "dev25": (last / ma25 - 1) * 100 if ma25 else math.nan,
        "volratio": vol5 / vol20 if vol20 > 0 else math.nan,
        "turnover": float((c.tail(20) * v.tail(20)).mean()),
        "uptrend": bool(not math.isnan(ma75) and last > ma25 > ma75),
        "date": d.index[-1].strftime("%Y-%m-%d"),
    }


def series_payload(d: pd.DataFrame) -> dict:
    """チャート用の系列(直近250本)。t は 1970-01-01 からの日数。"""
    d = d.dropna(subset=["Close"]).tail(250)
    epoch = pd.Timestamp("1970-01-01")

    def r(s):
        return [round(float(x), 1) if pd.notna(x) else None for x in s]

    idx = d.index.tz_localize(None) if d.index.tz is not None else d.index
    return {"t": [int((ts.normalize() - epoch).days) for ts in idx],
            "o": r(d["Open"]), "h": r(d["High"]), "l": r(d["Low"]), "c": r(d["Close"]),
            "v": [int(x) if pd.notna(x) else 0 for x in d["Volume"]]}
