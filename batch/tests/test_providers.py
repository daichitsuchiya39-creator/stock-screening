import pytest

from providers import get_provider


@pytest.mark.parametrize("name", ["demo", "yfinance_dev"])
def test_production_rejects_dev_providers(monkeypatch, name):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError, match="§2.1"):
        get_provider(name)


def test_default_is_demo(monkeypatch):
    monkeypatch.delenv("DATA_PROVIDER", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    assert get_provider().attribution == "デモデータ(架空)"


def test_check_fetch_rejects_empty_or_sparse():
    from jobs.daily_update import check_fetch
    from providers.base import Symbol

    syms = [Symbol(str(i), "n", "プライム", "s") for i in range(10)]
    with pytest.raises(RuntimeError):
        check_fetch([], {})
    import pandas as pd

    ok = pd.DataFrame({"Close": [1.0]})
    empty = pd.DataFrame({"Close": []})
    nan = pd.DataFrame({"Close": [float("nan")]})
    with pytest.raises(RuntimeError):
        check_fetch(syms, {"0": ok, "1": ok})
    with pytest.raises(RuntimeError):  # 空・NaN だけの日足は数えない
        check_fetch(syms, {str(i): (empty if i % 2 else nan) for i in range(10)})
    with pytest.raises(RuntimeError):  # 一覧にないコードは数えない
        check_fetch(syms, {f"X{i}": ok for i in range(10)})
    check_fetch(syms, {str(i): ok for i in range(5)})
