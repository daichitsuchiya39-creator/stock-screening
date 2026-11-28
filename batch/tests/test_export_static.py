"""静的 JSON 統合テスト。接続先とは別の使い捨て DB だけを変更する。"""
import datetime as dt
import json
import os
from pathlib import Path

import pandas as pd
import pytest

from db import connect, repository
from jobs import daily_update, export_static
from metrics import series_payload
from providers.demo import DemoProvider
from tests.test_db_integration import db_url, migrated  # noqa: F401

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"),
                                reason="DATABASE_URL 未設定")


@pytest.fixture
def seeded(migrated):
    provider = DemoProvider(n=5)
    assert daily_update.run(provider, "demo", database_url=migrated) == 0
    with connect(migrated) as conn:
        # inactive / 指標なしの銘柄にも日足は存在する。
        conn.execute("UPDATE symbols SET is_active=false WHERE code='1307'")
        conn.execute("DELETE FROM metrics_latest WHERE code='1314'")
        conn.execute("UPDATE metrics_latest SET price=1234.567, cost100=123456.7, "
                     "chg1d=-1.236, ret1m='NaN', ret3m=NULL, pos52=42.126, dev25=1.234, "
                     "volratio=1.239, turnover=1234567.8 WHERE code='1300'")
        conn.execute("UPDATE daily_prices SET open=NULL WHERE code='1300'")
        # 250本を超え、暦日400日より前のデータも残す。
        conn.execute("INSERT INTO daily_prices (code,date,open,high,low,close,volume) "
                     "SELECT '1300', d::date, 1.234, 2.345, 1.123, 1.789, 10 "
                     "FROM generate_series('2020-01-01'::date,'2020-02-01'::date,'1 day') d")
    return migrated


def snapshot(out):
    return {str(p.relative_to(out)): p.read_bytes() for p in out.rglob('*.json')}


def test_structure_rounding_nulls_and_series(seeded, tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_PROVIDER", "invalid")  # 出典は環境ではなく DB の履歴から。
    latest = export_static.export_static(tmp_path, database_url=seeded)
    raw = (tmp_path / 'latest.json').read_bytes()
    assert json.loads(raw) == latest
    assert set(latest) == {'data_date', 'generated_at', 'attribution', 'count', 'metrics', 'series_base'}
    assert dt.datetime.fromisoformat(latest['generated_at']).utcoffset() == dt.timedelta(hours=9)
    assert latest['attribution'] == 'デモデータ(架空)'
    assert latest['count'] == 3
    assert latest['metrics'] == f"{latest['data_date']}/metrics.json"
    assert latest['series_base'] == f"{latest['data_date']}/series/"
    metrics_raw = (tmp_path / latest['metrics']).read_bytes()
    payload = json.loads(metrics_raw)
    assert set(payload) == {'data_date', 'items'}
    assert payload['data_date'] == latest['data_date']
    assert metrics_raw == json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
    items = payload['items']
    assert [r['code'] for r in items] == ['1300', '1321', '1328']
    item = items[0]
    assert set(item) == set('code name market sector price cost100 chg1d ret1m ret3m pos52 dev25 volratio turnover uptrend date'.split())
    assert item['date'] == latest['data_date']
    assert {k: item[k] for k in ['price', 'cost100', 'chg1d', 'ret1m', 'ret3m', 'pos52', 'dev25', 'volratio', 'turnover']} == {
        'price': 1234.57, 'cost100': 123457, 'chg1d': -1.24, 'ret1m': None,
        'ret3m': None, 'pos52': 42.13, 'dev25': 1.23, 'volratio': 1.24, 'turnover': 1234568}
    assert type(item['cost100']) is int and type(item['turnover']) is int
    assert type(item['uptrend']) is bool
    series_dir = tmp_path / latest['series_base']
    assert sorted(p.stem for p in series_dir.iterdir()) == [r['code'] for r in items]
    with connect(seeded) as conn:
        # 独立に全日足を読み、共通の series_payload と比較。
        rows = conn.execute('SELECT date, open, high, low, close, volume FROM daily_prices '
                            "WHERE code='1300' ORDER BY date").fetchall()
    frame = pd.DataFrame(rows, columns=['date', 'Open', 'High', 'Low', 'Close', 'Volume'])
    frame['date'] = pd.to_datetime(frame['date'])
    series = json.loads((series_dir / '1300.json').read_text())
    assert series == series_payload(frame.set_index('date'))
    assert set(series) == set('tohlcv')
    assert all(len(values) == 250 for values in series.values())
    assert series['o'] == [None] * 250
    assert series['t'] == sorted(series['t'])


def test_rerun_byte_identical_except_timestamp(seeded, tmp_path):
    export_static.export_static(tmp_path, database_url=seeded)
    first = snapshot(tmp_path)
    export_static.export_static(tmp_path, database_url=seeded)
    second = snapshot(tmp_path)
    a, b = (json.loads(s.pop('latest.json')) for s in (first, second))
    a.pop('generated_at')
    b.pop('generated_at')
    assert a == b
    assert first == second
    assert not list(tmp_path.glob('.tmp-*'))
    assert not list(tmp_path.glob('.backup-*'))


@pytest.mark.parametrize('keep', [1, 3])
def test_pruning(seeded, tmp_path, keep):
    (tmp_path / 'notes').mkdir()
    (tmp_path / '2026-99-99').mkdir()
    for day in range(1, 6):
        with connect(seeded) as conn:
            conn.execute('UPDATE metrics_latest SET as_of=%s', (dt.date(2026, 11, day),))
        export_static.export_static(tmp_path, keep=keep, database_url=seeded)
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith('2026-11')) == [
        f'2026-11-{day:02}' for day in range(6 - keep, 6)]
    assert (tmp_path / 'notes').is_dir()
    assert (tmp_path / '2026-99-99').is_dir()


@pytest.mark.parametrize('failure', ['series', 'latest'])
@pytest.mark.parametrize('new_date', [False, True])
def test_failure_preserves_published_files(seeded, tmp_path, monkeypatch, failure, new_date):
    export_static.export_static(tmp_path, database_url=seeded)
    before = snapshot(tmp_path)
    with connect(seeded) as conn:
        conn.execute('UPDATE metrics_latest SET price=price+1')
        if new_date:
            conn.execute('UPDATE metrics_latest SET as_of=as_of+1')
    if failure == 'series':
        original = export_static._write_json

        def fail(path, payload):
            if path.name == '1321.json':
                raise OSError('injected failure')
            original(path, payload)
        monkeypatch.setattr(export_static, '_write_json', fail)
    else:
        original = Path.replace

        def fail(path, target):
            if Path(target).name == 'latest.json':
                raise OSError('injected failure')
            return original(path, target)
        monkeypatch.setattr(Path, 'replace', fail)
    with pytest.raises(OSError, match='injected failure'):
        export_static.export_static(tmp_path, database_url=seeded)
    assert snapshot(tmp_path) == before
    assert not list(tmp_path.glob('.tmp-*'))
    assert not list(tmp_path.glob('.backup-*'))


def test_cli_and_daily_update(migrated, tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', migrated)
    assert export_static.DEFAULT_OUT == Path(__file__).resolve().parents[2] / 'web/public/data'
    assert daily_update.main(['--provider', 'demo', '--export-static', str(tmp_path)]) == 0
    assert export_static.main(['--out', str(tmp_path), '--keep', '3']) == 0
    assert (tmp_path / 'latest.json').is_file()
    assert export_static.main(['--out', str(tmp_path), '--keep', '0']) == 1


def test_failed_update_does_not_export(migrated, tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('fetch failed')
    provider = DemoProvider(n=1)
    monkeypatch.setattr(provider, 'fetch_daily', fail)
    assert daily_update.run(provider, 'demo', database_url=migrated, static_out=tmp_path) == 1
    assert not (tmp_path / 'latest.json').exists()
