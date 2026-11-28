import math
from pathlib import Path

import pandas as pd
import pytest

from jobs.daily_update import compute_rows
from providers.demo import DemoProvider

FIXTURE = Path(__file__).resolve().parents[2] / "reference" / "fixtures" / "demo_metrics.csv"
COLS = {"price": "株価", "cost100": "100株の金額", "chg1d": "前日比%", "ret1m": "1ヶ月騰落%",
        "ret3m": "3ヶ月騰落%", "pos52": "52週レンジ位置%", "dev25": "25日線乖離%",
        "volratio": "出来高倍率(5日/20日)", "turnover": "日平均売買代金"}


def test_matches_reference_fixture():
    exp = pd.read_csv(FIXTURE, encoding="utf-8-sig", dtype={"コード": str}).set_index("コード")
    rows = {r["code"]: r for r in compute_rows(DemoProvider(), 0, 600, 5_000_000)}
    assert set(rows) == set(exp.index)
    for code, r in rows.items():
        e = exp.loc[code]
        assert r["name"] == e["銘柄名"] and r["market"] == e["市場"] and r["sector"] == e["業種"]
        for k, col in COLS.items():
            if math.isnan(e[col]):
                assert math.isnan(r[k])
            else:
                assert r[k] == pytest.approx(e[col], rel=1e-9), (code, k)
        assert r["uptrend"] == bool(e["上昇トレンド"])
