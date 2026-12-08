import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ENERGY_URL = 'https://api.energidataservice.dk/dataset/DayAheadPrices'
DMI_URL = 'https://opendataapi.dmi.dk/v2/metObs/collections'
ZONE = 'Europe/Copenhagen'
STATIONS = {'DK1': '06104', 'DK2': '06180'}
PARAMETERS = ['temp_dry', 'wind_speed']


def save_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def bounds(start, end):
    a, b = [pd.Timestamp(x).tz_localize(ZONE) for x in (start, end)]
    if a != a.normalize() or b != b.normalize() or not 1 <= (b.date() - a.date()).days <= 31:
        raise ValueError('Choose 1–31 full Danish calendar days.')
    return a.tz_convert('UTC'), b.tz_convert('UTC')


def session():
    s = requests.Session()
    retries = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                    allowed_methods=['GET'], respect_retry_after_header=True)
    s.mount('https://', HTTPAdapter(max_retries=retries))
    s.headers['User-Agent'] = 'Blakedata-Energy-Weather/3.0'
    return s


def fetch(s, url, params, path):
    response = s.get(url, params=params, timeout=(10, 60))
    response.raise_for_status()
    path.write_bytes(response.content)
    save_json(path.with_suffix('.meta.json'), {
        'url': response.url, 'retrieved_utc': datetime.now(timezone.utc).isoformat(),
        'status': response.status_code})
    return response.json()


def dmi_pages(s, url, params, raw, name):
    visited = set()
    for i in range(1, 41):
        request_url = requests.Request('GET', url, params=params).prepare().url
        if request_url in visited:
            raise ValueError('DMI pagination loop')
        visited.add(request_url)
        payload = fetch(s, url, params, raw / f'{name}_{i:02d}.json')
        if payload.get('type') != 'FeatureCollection' or not isinstance(payload.get('features'), list):
            raise ValueError('Unexpected DMI response schema')
        if payload.get('numberReturned', len(payload['features'])) != len(payload['features']):
            raise ValueError('DMI response count mismatch')
        if not payload['features']:
            return
        next_url = next((x['href'] for x in payload.get('links', []) if x.get('rel') == 'next'), None)
        if not next_url:
            return
        parsed = urlparse(next_url)
        if parsed.scheme != 'https' or parsed.hostname != 'opendataapi.dmi.dk' or not parsed.path.startswith('/v2/metObs/collections/'):
            raise ValueError('Unexpected DMI next-page URL')
        url, params = next_url, None
    raise ValueError('DMI page limit reached; narrow the period')


def download(start, end, raw):
    a, b = bounds(start, end)
    interval = f'{a:%Y-%m-%dT%H:%M:%SZ}/{b:%Y-%m-%dT%H:%M:%SZ}'
    with session() as s:
        fetch(s, ENERGY_URL, {'start': start, 'end': end, 'filter': json.dumps({'PriceArea': list(STATIONS)}),
              'sort': 'TimeUTC,PriceArea', 'limit': 0}, raw / 'energy.json')
        for area, station in STATIONS.items():
            dmi_pages(s, f'{DMI_URL}/station/items', {'stationId': station, 'limit': 100}, raw, f'station_{area}')
            for parameter in PARAMETERS:
                dmi_pages(s, f'{DMI_URL}/observation/items', {
                    'stationId': station, 'parameterId': parameter, 'datetime': interval,
                    'limit': 1000, 'sortorder': 'observed,ASC'}, raw, f'weather_{area}_{parameter}')


def demo_data(start, end, raw):
    a, b = bounds(start, end)
    rng = np.random.default_rng(42)
    slots = pd.date_range(a, b, freq='15min', inclusive='left')
    times = pd.date_range(a, b, freq='10min')
    energy = []
    for index, (area, station) in enumerate(STATIONS.items()):
        t = np.arange(len(times))
        wind = np.maximum(0, 7 + 4*np.sin(t/180 + index) + rng.normal(0, 0.7, len(t)))
        temp = 11 + 3*np.sin(t*2*np.pi/144 - 2) + 2*np.cos(t/420) + rng.normal(0, .35, len(t))
        w = np.interp(np.arange(len(slots))*1.5, t, wind)
        h = slots.tz_convert(ZONE).hour.to_numpy()
        price = 530 + 370*np.exp(-((h-18)/3)**2) + 220*np.exp(-((h-8)/2)**2) - 78*w + 45*index + rng.normal(0, 95, len(slots))
        energy.extend({'TimeUTC': x.strftime('%Y-%m-%dT%H:%M:%S'), 'PriceArea': area,
                       'DayAheadPriceDKK': round(float(y), 4)} for x, y in zip(slots, price))
        save_json(raw / f'station_{area}_01.json', {'type':'FeatureCollection', 'features':[
            {'properties': {'stationId': station, 'name': 'SYNTHETIC station fixture'}}]})
        for parameter, values in [('temp_dry', temp), ('wind_speed', wind)]:
            features = [{'type': 'Feature', 'id': f'{area}-{parameter}-{i}', 'properties': {
                'stationId': station, 'parameterId': parameter, 'observed': ts.isoformat(),
                'value': round(float(v), 3)}} for i, (ts, v) in enumerate(zip(times, values))]
            if area == 'DK1' and parameter == 'temp_dry':
                del features[12:18]
                features.append(features[30].copy())
                features[40]['properties']['value'] = 999
            save_json(raw / f'weather_{area}_{parameter}_01.json', {'type':'FeatureCollection', 'features': features})
    save_json(raw / 'energy.json', {'dataset':'SYNTHETIC fixture', 'records': energy})


def load_raw(raw):
    energy = pd.DataFrame(json.loads((raw / 'energy.json').read_text(encoding="utf-8"))['records'])
    rows = []
    for area, station in STATIONS.items():
        station_rows = [f['properties'] for p in raw.glob(f'station_{area}_[0-9][0-9].json')
                        for f in json.loads(p.read_text(encoding="utf-8"))['features']]
        if not any(str(x['stationId']) == station for x in station_rows):
            raise ValueError(f'Station metadata missing: {station}')
        for parameter in PARAMETERS:
            files = sorted(raw.glob(f'weather_{area}_{parameter}_[0-9][0-9].json'))
            if not files:
                raise ValueError(f'Missing source files: {area}/{parameter}')
            for path in files:
                for feature in json.loads(path.read_text(encoding="utf-8"))['features']:
                    p = feature['properties']
                    if str(p['stationId']) != station or p['parameterId'] != parameter:
                        raise ValueError(f'Unexpected DMI station/parameter in {path.name}')
                    rows.append({'area':area, 'station_id':station, 'parameter':parameter,
                                 'observed':p['observed'], 'value':p['value']})
    return energy, pd.DataFrame(rows, columns=['area','station_id','parameter','observed','value'])
