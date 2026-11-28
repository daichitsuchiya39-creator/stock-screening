"""デモ用プロバイダ(架空データ)。reference の demo_data と同一の乱数列を再現する。"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from .base import DataProvider, Symbol

_SECTORS = ["情報・通信業", "サービス業", "小売業", "卸売業", "電気機器", "化学",
            "不動産業", "建設業", "銀行業", "機械"]
_MARKETS = ["プライム", "スタンダード", "グロース"]


class DemoProvider(DataProvider):
    production_allowed = False
    attribution = "デモデータ(架空)"

    def __init__(self, n: int = 300):
        self.n = n
        self._symbols: list[Symbol] | None = None
        self._frames: dict[str, pd.DataFrame] | None = None

    def _build(self) -> None:
        if self._frames is not None:
            return
        rng = np.random.default_rng(0)
        syms, frames = [], {}
        idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=250)
        for i in range(self.n):
            code = str(1300 + i * 7)
            syms.append(Symbol(code, f"サンプル銘柄{i:03d}", _MARKETS[i % 3],
                               _SECTORS[i % len(_SECTORS)]))
            p0 = rng.uniform(80, 900)
            r = rng.normal(rng.normal(0, 0.001), rng.uniform(0.01, 0.035), len(idx))
            close = p0 * np.exp(np.cumsum(r))
            op = close * (1 + rng.normal(0, 0.006, len(idx)))
            hi = np.maximum(op, close) * (1 + np.abs(rng.normal(0, 0.008, len(idx))))
            lo = np.minimum(op, close) * (1 - np.abs(rng.normal(0, 0.008, len(idx))))
            vol = rng.lognormal(np.log(rng.uniform(2e4, 2e6)), 0.5, len(idx))
            frames[code] = pd.DataFrame({"Open": op, "High": hi, "Low": lo,
                                         "Close": close, "Volume": vol}, index=idx)
        self._symbols, self._frames = syms, frames

    def list_symbols(self) -> list[Symbol]:
        self._build()
        return list(self._symbols)

    def fetch_daily(self, codes: list[str], start: dt.date, end: dt.date) -> dict[str, pd.DataFrame]:
        self._build()
        s, e = pd.Timestamp(start), pd.Timestamp(end)
        out = {}
        for c in codes:
            f = self._frames.get(c)
            if f is None:
                continue
            f = f.loc[(f.index >= s) & (f.index <= e)]
            if not f.empty:
                out[c] = f.copy()
        return out
