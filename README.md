# Blakedata | Energy & Weather Intelligence

`BLAKE-001` · Portfolio prototype · Denmark (DK1 / DK2)

![Status](https://img.shields.io/badge/status-portfolio%20placeholder-64748b) ![Python](https://img.shields.io/badge/Python-3.13-3776AB) ![Storage](https://img.shields.io/badge/storage-SQLite-2563eb)

A data engineering and analytics prototype for exploring the relationship between Danish day-ahead electricity prices and local weather observations, with a business case for flexible electricity consumption.

> **Project status:** This is an AI-assisted starter implementation for future independent development. The pipeline has been exercised with synthetic fixtures; the real API pilot, live business findings and production deployment are pending. No client engagement or completed independent implementation is claimed.

## Business objective

Identify candidate low-cost operating periods for energy-intensive businesses, examine the association between weather and electricity prices, and screen the potential spot-cost savings from shifting a hypothetical flexible process. The project does not forecast prices, establish causality or estimate a real customer's total electricity bill.

## Architecture

![Source-to-insight architecture](docs/architecture.png)

**Stack:** Python, pandas, requests, JSON, CSV, SQLite, Jupyter, matplotlib, pytest and GitHub Actions. The batch pipeline uses Bronze, Silver and Gold layers with explicit quality gates and run-level provenance. No cloud services or credentials are required for demo mode.

See **[MASTER.md](MASTER.md)** for the ten-phase roadmap, business requirements, data contracts, technical decisions, quality checks and acceptance criteria.

## Quick start

Open this directory in PyCharm. Create/select a Python 3.13 virtual environment, then run these commands from the project root:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python code/run_pipeline.py --mode demo
```

Open `code/01_Discovery.ipynb`, then `code/02_EDA.ipynb`. Select the project interpreter and run all cells. If your PyCharm edition cannot execute notebooks, launch `python -m notebook` from the project root.

The demo generates deterministic **synthetic** input data and creates an isolated run under `data/demo/`. Notebooks are shipped with clean outputs. No source responses, SQLite database, logs or analytical results are committed to Git. The default October 2026 demo includes the daylight-saving transition.

## Live data — future validation

When ready to begin independent development, review the official [Energinet dataset](https://www.energidataservice.dk/dataset/dayaheadprices) and [DMI MetObs API](https://www.dmi.dk/friedata/dokumentation/meteorological-observation-api), then run a seven-day pilot:

```bash
python code/run_pipeline.py --mode live --start 2026-10-01 --end 2026-10-08
```

Dates are Danish local calendar days; the end date is exclusive. Inspect `manifest.json`, `run.log`, `source_profile.csv` and `quality.csv` in the run folder, when available. Change `MODE` to `"live"` in the discovery notebook, and inspect real source fields and coverage. If a run fails, resolve the source or quality issue before proceeding. No synthetic data substitutes for a failed live run.

Once the pilot is accepted, run the full month:

```bash
python code/run_pipeline.py --mode live --start 2026-10-01 --end 2026-11-01
```

Select live mode in the EDA notebook and rerun all cells. Only publish conclusions after reviewing data quality, representativeness and business assumptions. Live connectivity and provider payloads have not yet been verified in this environment.

## Automatic collection — ON / OFF

After installing dependencies, run `code/collect.py` in PyCharm (green Run button) to start live collection. Stop using the red Stop button or Ctrl+C. No dates are required. The collector processes yesterday on the first start, checks for new completed Danish calendar days every 60 minutes and catches up on missed days after a restart. It is not intraday streaming: a new day is added once complete and accepted by the existing quality gates. Failed days are retried; later days wait until the failure is resolved. Run one collector instance at a time.

```bash
python code/collect.py --mode demo --once   # one synthetic collection check
python code/collect.py                     # ON: live mode, hourly checks
```

Accepted records accumulate in `data/collector/live/history.sqlite`; demo data uses a separate database. A transaction and unique keys prevent partial commits and duplicate observations. Original API responses and validation reports are retained under `data/collector/runs/live/`. Inspect `data/collector/live/collector.log` for errors. The computer must remain on with internet access; no service or cloud deployment is configured.

For cumulative EDA, set `COLLECTION = True` and `MODE = "live"` in `02_EDA.ipynb`. For the latest collected snapshot, set `COLLECTION = True` in `01_Discovery.ipynb`. The original historical batch remains available for backtests and pilot validation. Live API execution remains unverified.

## Repository map

```text
.
├── README.md
├── MASTER.md                    # Requirements and ten-phase implementation plan
├── requirements.txt
├── code/
│   ├── collect.py               # Local on/off scheduled collector
│   ├── ingestion.py             # API connectors and synthetic fixtures
│   ├── transform.py             # Quality rules and analytical transformations
│   ├── analysis.py              # KPIs and flexibility scenario
│   ├── run_pipeline.py          # Batch entry point
│   ├── 01_Discovery.ipynb        # Source profile and quality audit
│   └── 02_EDA.ipynb              # Six analytical questions
├── data/README.md               # Generated-data policy
├── docs/
│   ├── architecture.png
│   └── architecture.dot         # Editable diagram source
├── tests/test_pipeline.py
├── .github/workflows/pipeline.yml
└── .gitignore
```

## Development and release

GitHub Actions is configured to run tests, a synthetic batch and both notebooks on pushes and pull requests. Local live scheduling is opt-in via collect.py; remote live scheduling remains disabled. Remote CI has not yet been executed.

The next milestone is independent review and implementation of the live discovery pilot. See the [phase acceptance record](MASTER.md#verification-record-and-phase-acceptance) before extending or publishing the project.
