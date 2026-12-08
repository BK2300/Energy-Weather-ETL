import argparse
import logging
import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from run_pipeline import run, ROOT
from ingestion import ZONE

TABLE_KEYS = {
    'energy_15min': 'area, timestamp_utc',
    'weather_10min': 'area, parameter, timestamp_utc',
    'weather_hourly': 'area, parameter, hour_utc',
    'energy_weather_hourly': 'area, hour_utc',
    'flexibility_daily': 'area, date',
}


def history_database(folder):
    folder.mkdir(parents=True, exist_ok=True)
    database = folder / 'history.sqlite'
    with sqlite3.connect(database) as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS collected_days (day TEXT PRIMARY KEY, run_id TEXT NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS collection_state (id INTEGER PRIMARY KEY, first_day TEXT NOT NULL)')
    return database


def pending_days(database, today):
    with sqlite3.connect(database) as conn:
        conn.execute('INSERT OR IGNORE INTO collection_state VALUES (1, ?)', (str(today - timedelta(days=1)),))
        first = conn.execute('SELECT first_day FROM collection_state WHERE id = 1').fetchone()[0]
        last = conn.execute('SELECT MAX(day) FROM collected_days').fetchone()[0]
    day = date.fromisoformat(last) + timedelta(days=1) if last else date.fromisoformat(first)
    while day < today:
        yield day
        day += timedelta(days=1)


def store_day(database, snapshot, day):
    source = snapshot / 'gold' / 'blakedata.sqlite'
    if not source.is_file():
        raise FileNotFoundError(source)
    with sqlite3.connect(database) as conn:
        conn.execute('ATTACH DATABASE ? AS batch', (str(source),))
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM collected_days WHERE day = ?', (str(day),)).fetchone():
            return
        for table, keys in TABLE_KEYS.items():
            conn.execute(f'CREATE TABLE IF NOT EXISTS main.{table} AS SELECT * FROM batch.{table} WHERE 0')
            conn.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS {table}_key ON {table} ({keys})')
            conn.execute(f'INSERT INTO main.{table} SELECT * FROM batch.{table}')
        conn.execute('CREATE TABLE IF NOT EXISTS main.data_quality AS SELECT CAST(NULL AS TEXT) AS day, * FROM batch.data_quality WHERE 0')
        conn.execute('INSERT INTO main.data_quality SELECT ?, * FROM batch.data_quality', (str(day),))
        conn.execute('INSERT INTO collected_days VALUES (?, ?)', (str(day), snapshot.name))


def collect_once(output, mode, today=None):
    today = today or datetime.now(ZoneInfo(ZONE)).date()
    folder = Path(output) / mode
    database = history_database(folder)
    for day in pending_days(database, today):
        logging.info('Collecting completed Danish day %s', day)
        snapshot = run(str(day), str(day + timedelta(days=1)), mode, Path(output) / 'runs')
        store_day(database, snapshot, day)
        logging.info('Stored %s in %s', day, database)
    return database


def main():
    parser = argparse.ArgumentParser(description='Start or stop local scheduled data collection')
    parser.add_argument('--mode', choices=['live', 'demo'], default='live')
    parser.add_argument('--interval', type=int, default=60, help='Minutes between checks')
    parser.add_argument('--once', action='store_true', help='Check once, then stop')
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'collector')
    args = parser.parse_args()
    if args.interval < 1:
        parser.error('Interval must be at least one minute')
    folder = args.output / args.mode
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(), logging.FileHandler(folder / 'collector.log', encoding='utf-8')])
    logging.info('Collector ON (%s); Ctrl+C or PyCharm Stop to turn off', args.mode)
    try:
        while True:
            try:
                database = collect_once(args.output, args.mode)
                logging.info('Check complete. Database: %s', database)
            except Exception:
                logging.exception('Collection failed; the incomplete day will be retried')
                if args.once:
                    raise
            if args.once:
                break
            logging.info('Next check in %s minutes', args.interval)
            time.sleep(args.interval * 60)
    except KeyboardInterrupt:
        pass
    finally:
        logging.info('Collector OFF')


if __name__ == '__main__':
    main()
