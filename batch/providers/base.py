"""データ取得の抽象インターフェース。

本番で使えるのは再配信が契約上許可されたプロバイダのみ(CLAUDE.md §2.1)。
"""
from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

# DataFrame の列(調整後株価)。index は tz なしの DatetimeIndex(日付)
OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


@dataclass(frozen=True)
class Symbol:
    code: str     # 4桁(英字を含む新コードもあり得るので str)
    name: str
    market: str   # プライム / スタンダード / グロース
    sector: str   # 33業種区分


class DataProvider(ABC):
    #: 本番(APP_ENV=production)で使ってよいか。再配信許諾のあるプロバイダのみ True
    production_allowed: bool = False
    #: 画面に出すデータ出典の表記
    attribution: str = ""

    @abstractmethod
    def list_symbols(self) -> list[Symbol]:
        """内国株式の銘柄一覧を返す。"""

    @abstractmethod
    def fetch_daily(self, codes: list[str], start: dt.date, end: dt.date) -> dict[str, pd.DataFrame]:
        """code -> 調整後日足(OHLCV_COLUMNS)。データが無い銘柄は含めない。"""
