import math

import numpy as np
import pandas as pd

from metrics import calc_metrics


def frame(n, close=100.0, vol=1000.0, hi=None, lo=None):
    idx = pd.bdate_range("2025-01-01", periods=n)
    c = np.full(n, close) if np.isscalar(close) else np.asarray(close)
    return pd.DataFrame({"Open": c, "High": c if hi is None else hi, "Low": c if lo is None else lo,
                         "Close": c, "Volume": np.full(n, vol)}, index=idx)


def test_too_few_rows():
    assert calc_metrics(frame(29)) is None


def test_under_75_rows_no_uptrend():
    m = calc_metrics(frame(60, close=np.linspace(100, 200, 60)))
    assert m is not None and m["uptrend"] is False


def test_flat_range_pos52_nan():
    assert math.isnan(calc_metrics(frame(80))["pos52"])


def test_zero_volume_volratio_nan():
    assert math.isnan(calc_metrics(frame(80, vol=0.0))["volratio"])


def test_uptrend_true():
    assert calc_metrics(frame(100, close=np.linspace(100, 200, 100)))["uptrend"] is True
