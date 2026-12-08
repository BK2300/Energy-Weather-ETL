import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'code'))
from ingestion import bounds, demo_data, load_raw, dmi_pages
from transform import clean_energy, clean_weather, build_gold
from analysis import scenario
from run_pipeline import run


@pytest.fixture
def sources(tmp_path):
    start, end = '2026-10-24', '2026-10-27'
    a,b = bounds(start,end)
    demo_data(start,end,tmp_path)
    energy, weather = load_raw(tmp_path)
    return a,b,energy,weather


def test_dst_month():
    a,b = bounds('2026-10-01','2026-11-01')
    assert (b-a).total_seconds()/3600 == 745
    a,b = bounds('2026-10-25','2026-10-26')
    assert (b-a).total_seconds()/3600 == 25
    a,b = bounds('2026-03-29','2026-03-30')
    assert (b-a).total_seconds()/3600 == 23


def test_energy_grain_and_units(sources):
    a,b,e,w = sources
    clean, q, d = clean_energy(e,a,b)
    assert len(clean) == 73*4*2
    assert all(x['passed'] for x in q)
    assert (clean.price_dkk_kwh == clean.price_dkk_mwh/1000).all()
    assert (clean.price_dkk_mwh < 0).any()


def test_missing_price_blocks_gate(sources):
    a,b,e,w = sources
    _,q,_ = clean_energy(e.iloc[1:],a,b)
    assert not all(x['passed'] for x in q)


def test_exact_duplicate_removed(sources):
    a,b,e,w = sources
    _,q,d = clean_energy(pd.concat([e,e.iloc[:1]],ignore_index=True),a,b)
    assert d == 1 and all(x['passed'] for x in q)


def test_conflicting_duplicate_raises(sources):
    a,b,e,w = sources
    conflict = e.iloc[:1].copy(); conflict['DayAheadPriceDKK'] += 10
    with pytest.raises(ValueError,match='conflicting duplicate'):
        clean_energy(pd.concat([e,conflict],ignore_index=True),a,b)


def test_missing_column_raises(sources):
    a,b,e,w = sources
    with pytest.raises(ValueError,match='Missing source columns'):
        clean_energy(e.drop(columns='TimeUTC'),a,b)


def test_weather_quarantine_and_join(sources):
    a,b,e,w = sources
    energy,_,_ = clean_energy(e,a,b)
    weather,hourly,rejected,q,d = clean_weather(w,a,b)
    assert len(rejected) == 1 and d == 1
    assert all(x['passed'] for x in q)
    gold = build_gold(energy,hourly)
    assert len(gold) == 146 and gold[['area','hour_utc']].duplicated().sum() == 0
    assert gold.temperature_c.isna().sum() == 1
    assert gold.wind_mps.notna().all()
    assert gold.price_slots.eq(4).all()
    assert gold.groupby(['area','local_date','local_hour']).size().max() == 2


def test_weather_missing_gate(sources):
    a,b,e,w = sources
    _,_,_,q,_ = clean_weather(w[w.area != 'DK1'],a,b)
    assert not all(x['passed'] for x in q)


def test_wind_end_timestamp(sources):
    a,b,e,w = sources
    weather,_,_,_,_ = clean_weather(w,a,b)
    wind = weather[weather.parameter == 'wind_speed']
    assert wind.timestamp_utc.min() == a + pd.Timedelta(minutes=10)
    assert wind.timestamp_utc.max() == b
    assert wind.interval_utc.min() == a


def test_scenario_preserves_energy(sources):
    a,b,e,w = sources
    energy,_,_ = clean_energy(e,a,b)
    sim = scenario(energy)
    assert len(sim) == 6 and sim.saving_dkk.ge(-1e-8).all()
    assert (sim.baseline_dkk-sim.shifted_dkk-sim.saving_dkk).abs().max() < 1e-8


def test_dmi_pagination(monkeypatch,tmp_path):
    import ingestion
    calls = []
    url = ingestion.DMI_URL+'/observation/items'
    def fake_fetch(s,u,params,path):
        calls.append(u)
        result = {'type':'FeatureCollection','features':[{'id':str(len(calls))}], 'links':[]}
        if len(calls)==1:
            result['links'] = [{'rel':'next','href':url+'?offset=1'}]
        ingestion.save_json(path,result)
        return result
    monkeypatch.setattr(ingestion,'fetch',fake_fetch)
    dmi_pages(None,url,{'limit':1},tmp_path,'page')
    assert len(calls)==2 and len(list(tmp_path.glob('*.json')))==2


def test_full_run_replay_and_tamper(tmp_path):
    import sqlite3
    first = run('2026-10-01','2026-10-08','demo',tmp_path)
    second = run('2026-10-01','2026-10-08','demo',tmp_path,first)
    assert (first/'gold/energy_weather_hourly.csv').read_bytes() == (second/'gold/energy_weather_hourly.csv').read_bytes()
    assert json.loads((second/'manifest.json').read_text(encoding="utf-8"))['status']=='success'
    with sqlite3.connect(second/'gold/blakedata.sqlite') as conn:
        assert conn.execute('select count(*) from energy_weather_hourly').fetchone()[0]==336
    assert (second/'source_profile.csv').is_file()
    assert not list(second.rglob('*.html'))
    assert json.loads((second/'manifest.json').read_text(encoding="utf-8"))['mode'] == 'demo'
    (first/'bronze/energy.json').write_text('{}')
    with pytest.raises(ValueError,match='checksum mismatch'):
        run('2026-10-01','2026-10-08','demo',tmp_path,first)
    assert json.loads((tmp_path/'demo/latest.json').read_text(encoding="utf-8"))['run_id']==second.name


def test_operating_window(sources):
    a,b,e,w = sources
    energy,_,_ = clean_energy(e,a,b)
    sim = scenario(energy)
    assert sim.energy_kwh.eq(100).all()
    starts = pd.to_datetime(sim.shift_start_local, utc=True).dt.tz_convert('Europe/Copenhagen')
    assert starts.dt.hour.between(6, 20).all()
    assert ((starts.dt.hour != 20) | (starts.dt.minute == 0)).all()
    assert (sim.unrestricted_dkk <= sim.shifted_dkk + 1e-8).all()
    assert (sim.shifted_dkk <= sim.baseline_dkk + 1e-8).all()


def test_failed_quality_gate_preserves_latest(monkeypatch, tmp_path):
    import run_pipeline
    first = run('2026-10-01', '2026-10-08', 'demo', tmp_path)
    original = run_pipeline.demo_data
    def incomplete(start, end, raw):
        original(start, end, raw)
        data = json.loads((raw/'energy.json').read_text(encoding="utf-8"))
        data['records'].pop()
        (raw/'energy.json').write_text(json.dumps(data))
    monkeypatch.setattr(run_pipeline, 'demo_data', incomplete)
    with pytest.raises(ValueError, match='Coverage gate failed'):
        run('2026-10-01', '2026-10-08', 'demo', tmp_path)
    assert json.loads((tmp_path/'demo/latest.json').read_text(encoding="utf-8"))['run_id'] == first.name
    failed = [p for p in (tmp_path/'demo').iterdir() if p.is_dir() and p != first][0]
    assert (failed/'quality.csv').exists()
    assert not (failed/'gold').exists()
    assert json.loads((failed/'manifest.json').read_text(encoding="utf-8"))['status'] == 'failed'


def test_live_connector_with_mock_http(monkeypatch, tmp_path):
    import ingestion
    fixture = tmp_path / 'fixture'
    fixture.mkdir()
    demo_data('2026-10-01', '2026-10-08', fixture)

    class Response:
        status_code = 200
        def __init__(self, url, payload):
            self.url = url
            self.payload = payload
            self.content = json.dumps(payload).encode('utf-8')
        def raise_for_status(self):
            pass
        def json(self):
            return self.payload

    def fake_get(self, url, params=None, timeout=None):
        if url == ingestion.ENERGY_URL:
            name = 'energy.json'
            assert params['start'] == '2026-10-01'
        else:
            station = params['stationId']
            area = next(a for a, s in ingestion.STATIONS.items() if s == station)
            if '/station/' in url:
                name = f'station_{area}_01.json'
            else:
                assert 'datetime' in params
                name = f'weather_{area}_{params["parameterId"]}_01.json'
        return Response(url, json.loads((fixture / name).read_text(encoding='utf-8')))

    monkeypatch.setattr(ingestion.requests.Session, 'get', fake_get)
    folder = run('2026-10-01', '2026-10-08', 'live', tmp_path / 'output')
    assert len(list((folder / 'bronze').glob('*.meta.json'))) == 7
    assert json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))['gold_rows'] == 336
