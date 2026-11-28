"""開発専用プロバイダ(yfinance / JPX Excel)。本番では使用不可(CLAUDE.md §2.1)。

yfinance は Yahoo! の非公式APIで、公開アプリでの表示・配信は禁止。ローカル検証専用。
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import pandas as pd

from .base import DataProvider, Symbol

# JPX「東証上場銘柄一覧」の掲載ページ。ファイルのURL・形式(xls/xlsx)が変わることがあるので、ページから探す
JPX_PAGE = "https://www.jpx.co.jp/markets/statistics-equities/misc/01.html"
JPX_BASE = "https://www.jpx.co.jp"
CACHE = Path("cache")


class YFinanceDevProvider(DataProvider):
    production_allowed = False
    attribution = "開発用データ(yfinance・非公式。公開不可)"

    def list_symbols(self) -> list[Symbol]:
        return self.load_universe()

    def load_universe(self) -> list[Symbol]:
        """開発専用: JPX公式Excelから内国株式を取得(reference の load_universe を移植)。"""
        CACHE.mkdir(exist_ok=True)
        cached = sorted(CACHE.glob(f"jpx_list_{dt.date.today():%Y%m}.*"))
        if cached:
            path = cached[0]
        else:
            import re

            import requests
            headers = {"User-Agent": "Mozilla/5.0"}
            page = requests.get(JPX_PAGE, timeout=60, headers=headers)
            page.raise_for_status()
            m = re.search(r'href="([^"]*data_j\.(xlsx?))"', page.text)
            if not m:
                raise RuntimeError(f"JPXの銘柄一覧ファイルが見つかりません: {JPX_PAGE}")
            r = requests.get(JPX_BASE + m.group(1), timeout=60, headers=headers)
            r.raise_for_status()
            path = CACHE / f"jpx_list_{dt.date.today():%Y%m}.{m.group(2)}"
            path.write_bytes(r.content)
        df = pd.read_excel(path, dtype=str)
        df = df.rename(columns={"コード": "code", "銘柄名": "name",
                                "市場・商品区分": "market", "33業種区分": "sector"})
        df = df[df["market"].str.contains("内国株式", na=False)].copy()
        df["market"] = df["market"].str.replace(r"[（(]内国株式[）)]", "", regex=True).str.strip()
        df["code"] = df["code"].str.strip()
        return [Symbol(r.code, r.name, r.market, r.sector) for r in df.itertuples()]

    def fetch_daily(self, codes: list[str], start: dt.date, end: dt.date,
                    chunk: int = 200) -> dict[str, pd.DataFrame]:
        import yfinance as yf  # 遅延import(dev-yfinance extra)
        tickers = [f"{c}.T" for c in codes]
        frames: dict[str, pd.DataFrame] = {}
        for i in range(0, len(tickers), chunk):
            part = tickers[i:i + chunk]
            data = None
            for attempt in range(3):
                try:
                    data = yf.download(part, start=start.isoformat(), end=end.isoformat(),
                                       interval="1d", group_by="ticker", auto_adjust=True,
                                       threads=True, progress=False)
                    break
                except Exception:  # 一時的な通信エラーはリトライ
                    time.sleep(5 * (attempt + 1))
            if data is None or data.empty:
                continue
            if isinstance(data.columns, pd.MultiIndex):
                have = set(data.columns.get_level_values(0))
                for t in part:
                    if t in have:
                        d = data[t].dropna(how="all")
                        if not d.empty:
                            frames[t[:-2]] = d
            else:
                frames[part[0][:-2]] = data.dropna(how="all")
            time.sleep(1.0)
        return frames
