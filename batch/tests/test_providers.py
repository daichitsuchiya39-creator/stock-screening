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
