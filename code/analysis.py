import pandas as pd


def cheapest_window(day):
    day = day.sort_values('timestamp_utc').reset_index(drop=True)
    rolling = day.price_dkk_kwh.rolling(8).mean()
    if rolling.isna().all():
        raise ValueError('No complete two-hour window')
    last = rolling.idxmin()
    window = day.iloc[last - 7:last + 1]
    if not window.timestamp_utc.diff().dropna().eq(pd.Timedelta(minutes=15)).all():
        raise ValueError('Non-contiguous scenario window')
    return 100 * window.price_dkk_kwh.mean(), window.local.iloc[0].isoformat()


def scenario(energy):
    df = energy.copy()
    df['local'] = df.timestamp_utc.dt.tz_convert('Europe/Copenhagen')
    df['date'] = df.local.dt.date
    df['hour'] = df.local.dt.hour
    rows = []
    for (area, day), group in df.groupby(['area', 'date']):
        baseline = group[group.hour.between(17, 18)]
        if len(baseline) != 8:
            raise ValueError('Incomplete baseline window')
        base_cost = 100 * baseline.price_dkk_kwh.mean()
        operating_hours = group[group.hour.between(6, 21)]
        shifted_cost, shifted_start = cheapest_window(operating_hours)
        unrestricted_cost, unrestricted_start = cheapest_window(group)
        rows.append({
            'area': area, 'date': str(day), 'energy_kwh': 100,
            'baseline_dkk': base_cost, 'shifted_dkk': shifted_cost,
            'saving_dkk': base_cost - shifted_cost, 'shift_start_local': shifted_start,
            'unrestricted_dkk': unrestricted_cost,
            'unrestricted_saving_dkk': base_cost - unrestricted_cost,
            'unrestricted_start_local': unrestricted_start
        })
    return pd.DataFrame(rows)


def calculate(gold, energy):
    rows = []
    for area, part in gold.groupby('area'):
        q = energy[energy.area == area].price_dkk_kwh
        profile = part.groupby('local_hour').price_dkk_kwh.mean()
        rows.append({
            'area': area, 'mean_dkk_kwh': q.mean(), 'p05_dkk_kwh': q.quantile(.05),
            'p95_dkk_kwh': q.quantile(.95), 'negative_slot_pct': 100 * q.lt(0).mean(),
            'above_1_dkk_slot_pct': 100 * q.gt(1).mean(),
            'cheapest_hour': profile.idxmin(), 'dearest_hour': profile.idxmax(),
            'wind_spearman': part[['wind_mps', 'price_dkk_kwh']].corr(method='spearman').iloc[0, 1],
            'wind_pairs': part.wind_mps.notna().sum(),
            'temperature_spearman': part[['temperature_c', 'price_dkk_kwh']].corr(method='spearman').iloc[0, 1],
            'temperature_pairs': part.temperature_c.notna().sum()
        })
    return pd.DataFrame(rows), scenario(energy)
