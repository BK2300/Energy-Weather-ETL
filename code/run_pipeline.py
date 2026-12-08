import argparse
import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from ingestion import bounds, download, demo_data, load_raw, save_json, ZONE
from transform import clean_energy, clean_weather, build_gold
from analysis import calculate

ROOT = Path(__file__).resolve().parents[1]


def run(start, end, mode, output, raw_source=None):
    a, b = bounds(start, end)
    if mode == 'live' and b > pd.Timestamp.now(tz='UTC'):
        raise ValueError('Live analysis requires a completed historical period.')
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder = Path(output) / mode / run_id
    raw = folder / 'bronze'
    raw.mkdir(parents=True)
    logger = logging.getLogger(run_id)
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(folder / 'run.log', encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logger.addHandler(handler)
    manifest = {'run_id':run_id,'mode':mode,'start':start,'end':end,'status':'running',
                'timezone':ZONE,'pipeline_version':'3.0','replay_of':str(raw_source) if raw_source else None,
                'pandas_version':pd.__version__}
    save_json(folder/'manifest.json',manifest)
    try:
        logger.info('Ingestion: %s %s to %s',mode,start,end)
        if raw_source:
            import shutil
            source = Path(raw_source)
            original = json.loads((source / 'manifest.json').read_text(encoding="utf-8"))
            if any(original[k] != manifest[k] for k in ['mode','start','end']):
                raise ValueError('Replay must match original mode and period.')
            if not original.get('raw_sha256'):
                raise ValueError('Replay requires a complete raw manifest.')
            files = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (source/'bronze').glob('*.json')}
            if files != original['raw_sha256']:
                raise ValueError('Raw snapshot checksum mismatch.')
            for name in files:
                shutil.copy2(source/'bronze'/name,raw/name)
        elif mode == 'demo':
            demo_data(start,end,raw)
        else:
            download(start,end,raw)
        manifest['raw_sha256'] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(raw.glob('*.json'))}
        energy_raw, weather_raw = load_raw(raw)
        profiles = []
        for name, frame in [('energy', energy_raw), ('weather', weather_raw)]:
            for column in frame.columns:
                profiles.append({'source': name, 'column': column, 'dtype': str(frame[column].dtype),
                                 'rows': len(frame), 'nulls': int(frame[column].isna().sum()),
                                 'distinct': int(frame[column].nunique())})
        pd.DataFrame(profiles).to_csv(folder / 'source_profile.csv', index=False)
        manifest['source_rows'] = {'energy':len(energy_raw),'weather':len(weather_raw)}
        logger.info('Validate and transform source records')
        energy, eq, ed = clean_energy(energy_raw,a,b)
        weather, hourly, rejected, wq, wd = clean_weather(weather_raw,a,b)
        quality = pd.DataFrame(eq+wq)
        quality.to_csv(folder/'quality.csv',index=False)
        rejected.to_csv(folder/'rejected_weather.csv',index=False)
        manifest['quality'] = {'exact_energy_duplicates_removed':ed,'exact_weather_duplicates_removed':wd,
                               'rejected_weather_rows':len(rejected),'passed':bool(quality.passed.all())}
        if not quality.passed.all():
            raise ValueError('Coverage gate failed; inspect quality.csv. No analytical tables published.')
        logger.info('Build Silver and Gold analytical tables')
        gold = build_gold(energy,hourly)
        if len(gold) != 2*len(pd.date_range(a,b,freq='h',inclusive='left')):
            raise ValueError('Gold grain/row count mismatch')
        silver = folder/'silver'; silver.mkdir()
        energy.to_csv(silver/'energy_15min.csv',index=False)
        weather.to_csv(silver/'weather_10min.csv',index=False)
        hourly.to_csv(silver/'weather_hourly.csv',index=False)
        metrics, sim = calculate(gold,energy)
        target = folder/'gold'; target.mkdir()
        tables = {'energy_15min':energy,'weather_10min':weather,'weather_hourly':hourly,
                  'energy_weather_hourly':gold,'area_metrics':metrics,'flexibility_daily':sim,'data_quality':quality}
        with sqlite3.connect(target/'blakedata.sqlite') as conn:
            for name, df in tables.items():
                df.to_sql(name,conn,index=False,if_exists='fail')
            conn.execute('CREATE UNIQUE INDEX energy_key ON energy_15min(area,timestamp_utc)')
            conn.execute('CREATE UNIQUE INDEX weather_key ON weather_10min(area,parameter,timestamp_utc)')
            conn.execute('CREATE UNIQUE INDEX gold_key ON energy_weather_hourly(area,hour_utc)')
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('SQLite integrity check failed')
        for name, df in [('energy_weather_hourly',gold),('area_metrics',metrics),('flexibility_daily',sim)]:
            df.to_csv(target/f'{name}.csv',index=False)
        logger.info('Analytical tables written; ready for notebook analysis')
        manifest['gold_rows'] = len(gold)
        manifest['status'] = 'success'
        save_json(folder/'manifest.json',manifest)
        pointer = folder.parent/'latest.json'
        temp = folder.parent/f'{run_id}.tmp'
        save_json(temp,{'run_id':run_id,'mode':mode})
        temp.replace(pointer)
        logger.info('Success: %s',folder)
        print(f'{mode.upper()} SUCCESS: {folder}\nNext: open code/01_Discovery.ipynb and code/02_EDA.ipynb')
        return folder
    except Exception as exc:
        manifest['status'] = 'failed'; manifest['error'] = str(exc)
        save_json(folder/'manifest.json',manifest)
        logger.exception('Run failed')
        raise
    finally:
        handler.close(); logger.removeHandler(handler)


def main():
    parser = argparse.ArgumentParser(description='Blakedata energy and weather pipeline')
    parser.add_argument('--mode',choices=['live','demo'],required=True)
    parser.add_argument('--start',default='2026-10-01')
    parser.add_argument('--end',default='2026-11-01')
    parser.add_argument('--previous-month',action='store_true')
    parser.add_argument('--output',type=Path,default=ROOT/'data')
    parser.add_argument('--replay',type=Path,help='Existing run directory with raw manifest')
    args = parser.parse_args()
    if args.previous_month:
        first = pd.Timestamp.now(tz=ZONE).date().replace(day=1)
        args.end = str(first); args.start = str(first - pd.DateOffset(months=1))[:10]
    run(args.start,args.end,args.mode,args.output,args.replay)


if __name__ == '__main__':
    main()
