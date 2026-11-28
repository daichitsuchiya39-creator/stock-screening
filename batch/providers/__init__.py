"""プロバイダの選択。DATA_PROVIDER 環境変数(既定 demo)。"""
from __future__ import annotations

import os

from .base import DataProvider, Symbol

__all__ = ["DataProvider", "Symbol", "get_provider"]


def get_provider(name: str | None = None) -> DataProvider:
    name = name or os.environ.get("DATA_PROVIDER", "demo")
    if name == "demo":
        from .demo import DemoProvider
        provider: DataProvider = DemoProvider()
    elif name == "yfinance_dev":
        from .yfinance_dev import YFinanceDevProvider
        provider = YFinanceDevProvider()
    else:
        raise ValueError(f"未知のプロバイダです: {name}")
    if os.environ.get("APP_ENV") == "production" and not provider.production_allowed:
        raise RuntimeError(
            f"本番環境(APP_ENV=production)ではプロバイダ '{name}' は使えません。"
            "再配信が許諾されたプロバイダのみ利用できます(CLAUDE.md §2.1)。")
    return provider
