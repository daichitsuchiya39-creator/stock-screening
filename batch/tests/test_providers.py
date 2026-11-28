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
    with pytest.raises(RuntimeError):
        check_fetch(syms, {"0": None, "1": None})
    check_fetch(syms, {str(i): None for i in range(5)})
