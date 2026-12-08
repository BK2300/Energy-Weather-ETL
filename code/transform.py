import numpy as np
import pandas as pd
from ingestion import STATIONS, PARAMETERS, ZONE


def require_columns(df, columns):
    missing = set(columns) - set(df.columns)
    if missing:
        raise ValueError(f'Missing source columns: {sorted(missing)}')


def remove_duplicates(df, keys, value):
    conflicts = df.groupby(keys, dropna=False)[value].nunique(dropna=False).gt(1).sum()
    if conflicts:
        raise ValueError(f'{conflicts} conflicting duplicate keys: {keys}')
    return df.drop_duplicates(keys).copy(), int(df.duplicated(keys).sum())


def clean_energy(raw, start, end):
    require_columns(raw, ['TimeUTC', 'PriceArea', 'DayAheadPriceDKK'])
    df = raw.rename(columns={'PriceArea':'area', 'DayAheadPriceDKK':'price_dkk_mwh'}).copy()
    df['timestamp_utc'] = pd.to_datetime(df['TimeUTC'], utc=True, errors='coerce', format='mixed')
    df['price_dkk_mwh'] = pd.to_numeric(df['price_dkk_mwh'], errors='coerce')
    if df['timestamp_utc'].isna().any() or not df.area.isin(STATIONS).all():
        raise ValueError('Invalid energy timestamp or area')
    df = df.loc[(df.timestamp_utc >= start) & (df.timestamp_utc < end), ['timestamp_utc','area','price_dkk_mwh']]
    if not np.isfinite(df.price_dkk_mwh).all():
        raise ValueError('Non-finite or missing energy price')
    df, duplicates = remove_duplicates(df, ['timestamp_utc','area'], 'price_dkk_mwh')
    expected = pd.date_range(start, end, freq='15min', inclusive='left')
    report = []
    for area in STATIONS:
        times = pd.DatetimeIndex(df.loc[df.area == area, 'timestamp_utc'])
        missing, extra = len(expected.difference(times)), len(times.difference(expected))
        report.append({'dataset':'energy', 'area':area, 'parameter':'price', 'expected':len(expected),
                       'valid':len(expected)-missing, 'missing':missing, 'unexpected':extra,
                       'coverage_pct':100*(len(expected)-missing)/len(expected), 'passed':missing == extra == 0})
    df['price_dkk_kwh'] = df.price_dkk_mwh/1000
    return df.sort_values(['timestamp_utc','area']), report, duplicates


def clean_weather(raw, start, end):
    require_columns(raw, ['area','station_id','parameter','observed','value'])
    df = raw.copy().reset_index(drop=True)
    df['timestamp_utc'] = pd.to_datetime(df.observed, utc=True, errors='coerce', format='mixed')
    df['value'] = pd.to_numeric(df.value, errors='coerce')
    valid_keys = df.area.isin(STATIONS) & df.parameter.isin(PARAMETERS) & df.area.map(STATIONS).eq(df.station_id)
    if not valid_keys.all() or df.timestamp_utc.isna().any():
        raise ValueError('Invalid weather timestamp, station or parameter')
    # DMI wind observations describe the ten minutes ending at observed time.
    df['interval_utc'] = df.timestamp_utc.where(df.parameter != 'wind_speed', df.timestamp_utc - pd.Timedelta(minutes=10))
    df = df.loc[(df.interval_utc >= start) & (df.interval_utc < end)].copy()
    aligned = df.interval_utc.eq(df.interval_utc.dt.floor('10min'))
    valid_range = ((df.parameter.eq('temp_dry') & df.value.between(-40, 50)) |
                   (df.parameter.eq('wind_speed') & df.value.between(0, 80)))
    df, duplicates = remove_duplicates(df, ['area','parameter','timestamp_utc'], 'value')
    good = aligned.reindex(df.index) & valid_range.reindex(df.index)
    rejected = df.loc[~good].copy()
    rejected['reason'] = np.where(~aligned.reindex(rejected.index), 'off-grid timestamp', 'non-finite or outside sanity range')
    df = df.loc[good].copy()
    df['hour_utc'] = df.interval_utc.dt.floor('h')
    hours = pd.date_range(start, end, freq='h', inclusive='left')
    grid = pd.MultiIndex.from_product([list(STATIONS), PARAMETERS, hours], names=['area','parameter','hour_utc'])
    hourly = df.groupby(['area','parameter','hour_utc']).value.agg(['mean','count']).reindex(grid)
    hourly['count'] = hourly['count'].fillna(0).astype(int)
    hourly['mean'] = hourly['mean'].where(hourly['count'] >= 4)
    report = []
    for (area, parameter), part in hourly.groupby(level=['area','parameter']):
        valid = int(part['mean'].notna().sum())
        coverage = 100*valid/len(hours)
        report.append({'dataset':'weather', 'area':area, 'parameter':parameter, 'expected':len(hours),
                       'valid':valid,'missing':len(hours)-valid,'unexpected':0,'coverage_pct':coverage,'passed':coverage >= 95})
    return df, hourly.reset_index(), rejected, report, duplicates


def build_gold(energy, weather):
    prices = (energy.assign(hour_utc=energy.timestamp_utc.dt.floor('h'))
              .groupby(['area','hour_utc']).price_dkk_kwh.agg(['mean','count']).reset_index()
              .rename(columns={'mean':'price_dkk_kwh','count':'price_slots'}))
    if not prices.price_slots.eq(4).all():
        raise ValueError('Incomplete hour reached Gold')
    wide = weather.pivot(index=['area','hour_utc'], columns='parameter', values=['mean','count'])
    wide = wide.reindex(columns=[('mean','temp_dry'), ('mean','wind_speed'),
                                 ('count','temp_dry'), ('count','wind_speed')])
    wide.columns = ['temperature_c','wind_mps','temperature_count','wind_count']
    wide = wide.reset_index()
    gold = prices.merge(wide, on=['area','hour_utc'], how='left', validate='one_to_one')
    local = gold.hour_utc.dt.tz_convert(ZONE)
    gold['local_date'] = local.dt.strftime('%Y-%m-%d')
    gold['local_hour'] = local.dt.hour
    gold['weekday'] = local.dt.day_name()
    gold['weather_complete'] = gold[['temperature_c','wind_mps']].notna().all(axis=1)
    return gold.sort_values(['hour_utc','area'])
