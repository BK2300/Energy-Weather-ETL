# BLAKEDATA | Energy & Weather Intelligence

**Case ID:** BLAKE-001  
**Document:** Master project specification and implementation record  
**Revision:** 3.1 · 8 December 2026  
**Status:** Portfolio placeholder · AI-assisted starter implementation; independent development and live-data acceptance pending

---

## Executive overview

Electricity-intensive businesses cannot control wholesale prices, but some can choose when flexible processes operate. This project builds a trustworthy data foundation for identifying candidate low-cost periods and quantifying a hypothetical flexibility opportunity. It combines market prices with weather observations to explore associations, not to predict prices or assert causation.

The deliverable is an inspectable Python batch pipeline, a local analytical database, source and quality evidence, and two executable notebooks. Its architecture applies professional engineering principles—separation of concerns, a documented data catalog, traceable transformations, controlled failure and reproducible analysis—without enterprise infrastructure that would be unjustified at this volume.

**Release gate:** do not publish results or describe the case as a validated market study until the live seven-day pilot and full-month run have passed. The locally generated demo is synthetic. No numerical results are included in the repository.

## Phase 01 — Business understanding

### Business requirements specification

| ID | Requirement | Acceptance evidence |
|---|---|---|
| BR-01 | Identify recurring low- and high-price delivery periods. | Q1: hourly/weekday heatmap and lowest/highest mean hour. |
| BR-02 | Compare western and eastern Denmark. | Q2: matched DK1/DK2 time series and regional spread. |
| BR-03 | Explore weather-price relationships. | Q3–Q4: area-specific Spearman correlation, paired sample sizes and scatterplots. |
| BR-04 | Quantify exposure to negative and high prices. | Q5: original 15-minute distribution, quantiles and frequency. |
| BR-05 | Demonstrate a flexibility screening scenario. | Q6: equal-energy baseline, operating-hours alternative and unrestricted benchmark. |
| BR-06 | Supply decision-makers with trustworthy evidence. | Source attribution, quality audit, stated assumptions and decision framework. |

**Stakeholders:** an operations manager evaluates rescheduling opportunities; a finance manager validates all-in savings; a data engineer owns the refresh and evidence; an analyst reviews the notebook. These are hypothetical roles, not actual client participants.

**Scope:** DK1 and DK2, October 2026, 15-minute electricity prices and ten-minute weather observations, with hourly analysis. Pilot: 1–7 October 2026. All periods use start-inclusive/end-exclusive Danish calendar days. One airport station per area is a starting proxy.

**Out of scope:** production optimization, forecasting, customer-specific billing, smart-meter ingestion, emissions estimates, full regional meteorology and cloud deployment. No actual client data is used. One month is not representative of a year.

### Technical and non-functional requirements

| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR-01 | Retrieve both APIs with bounded requests and pagination where needed. | Raw responses and request metadata; mock HTTP and pagination tests. |
| FR-02 | Preserve raw inputs before transformation. | Bronze files, run manifest and SHA-256 checksums. |
| FR-03 | Enforce time, unit, key and coverage contracts. | `quality.csv`, quarantine file, fail-closed behavior. |
| FR-04 | Publish a single row per area and UTC hour. | Gold CSV and SQLite unique index. |
| FR-05 | Produce repeatable insights. | Executable discovery and EDA notebooks; deterministic replay. |
| NFR-01 | Reproducibility | Identical Gold CSV after replay of the same raw inputs. |
| NFR-02 | Maintainability | Four focused Python scripts; explicit stage boundaries and no hidden services. |
| NFR-03 | Reliability | Timeouts, retries, validation, failure manifest and retained previous successful run. |
| NFR-04 | Security | Public read-only APIs; no credentials; bounded request volume; HTTPS. |
| NFR-05 | Traceability | Source → request → snapshot → Silver/Gold → notebook; mode/period shown in outputs. |
| NFR-06 | Cost and scope fit | Local Python and SQLite; no required server or paid cloud infrastructure. |

### KPI definitions

| KPI | Definition | Unit |
|---|---|---|
| Mean spot price | Arithmetic mean of equally long quarter-hour delivery prices. | DKK/kWh |
| Regional spread | DK2 hourly mean minus DK1 hourly mean at the same UTC hour. | DKK/kWh |
| Negative price exposure | Negative quarter-hour intervals / all intervals × 100. | % |
| High price exposure | Intervals above the illustrative 1 DKK/kWh threshold / all intervals × 100. | % |
| Weather association | Spearman rank correlation for non-null price/weather pairs, separately by area. | −1 to +1 |
| Flexibility opportunity | Baseline spot cost minus shifted spot cost for the same 100 kWh. | DKK/day or period |

**Exit criterion:** clear business questions, measurable outputs and signed-off analytical boundaries. The scope and assumptions are documented; no external client sign-off is claimed.

## Phase 02 — Data discovery and feasibility

### Source catalog

| Provider | Endpoint and fields | Grain / units | Constraints |
|---|---|---|---|
| Energinet | `https://api.energidataservice.dk/dataset/DayAheadPrices` — `TimeUTC`, `PriceArea`, `DayAheadPriceDKK` | Area × 15 minutes; DKK/MWh | Dates supplied in Danish local time; end excluded. Negative prices valid. |
| DMI | `https://opendataapi.dmi.dk/v2/metObs/collections/observation/items` — `properties.stationId`, `parameterId`, `observed`, `value` | Station × parameter × observation; UTC | Inclusive API range; crop after interpreting interval semantics. Follow pagination. |
| DMI | `.../metObs/collections/station/items` — station identity and metadata | Station metadata | Validate identity; inspect operating periods and available parameters. |

| Price area | Station | Weather variables |
|---|---|---|
| DK1 | 06104, Billund Airport | `temp_dry` (°C); `wind_speed` (m/s) |
| DK2 | 06180, Copenhagen Airport | Same variables |

The current station selection is a design assumption. Airports are not area-wide weather estimates. A future study should use multiple geographically distributed stations or regional weather fields and generation data.

### Discovery actions and expected shape

1. Read the API documentation and source terms; confirm station identity and parameter definitions.
2. Run a seven-day pilot using the real connectors. Inspect raw JSON, metadata, source profile and quality results in `code/01_Discovery.ipynb`.
3. Confirm date boundaries and measured cadence. For 1–7 October there are 168 hours, 672 prices per area and 336 combined hourly Gold rows. Each usable weather hour normally contains six ten-minute observations per parameter.
4. Review missingness, duplicate keys, invalid values and actual observation coverage. If a contract differs, fix it explicitly and rerun the pilot.
5. Only after a successful pilot, approve the full-month extraction.

**Official references:** [Energinet dataset](https://www.energidataservice.dk/dataset/dayaheadprices) · [API guide](https://energidataservice.dk/guides/api-guides) · [Energinet terms](https://energidataservice.dk/terms-and-conditions) · [DMI MetObs API](https://www.dmi.dk/friedata/dokumentation/meteorological-observation-api) · [DMI parameters](https://www.dmi.dk/friedata/dokumentation/meteorological-observations-data) · [station history](https://www.dmi.dk/friedata/dokumentation/data/met-obs-data-stations-historical-availability) · [DMI terms](https://www.dmi.dk/friedata/dokumentation/terms-of-use). Live data attribution: Energinet and DMI, adapted and aggregated by Blakedata, under CC BY 4.0; recheck current terms before publication.

**Exit criterion:** live pilot confirms the documented fields, units and coverage. Official documentation and synthetic schema tests are available; actual live response validation is still pending because both API hosts failed DNS resolution in the build environment. The rest of the implementation was developed against test fixtures in the meantime, not approved on real data.

## Phase 03 — Architecture design

![Architecture overview](docs/architecture.png)

The diagram is editable through `docs/architecture.dot`. It is stored as a normal project asset; no separate PDF or web page is required.

### Architectural decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| Batch ELT | Archive raw data, then transform and analyze. Monthly and seven-day requests are small. | No real-time streaming. |
| Plain Python + pandas | Transparent, learnable transformations and reusable functions. | Manual orchestration instead of a framework's pipeline registry. |
| JSON + CSV | Preserve source shape and make intermediate tables easy to inspect. | Larger storage than Parquet. |
| SQLite | Local relational storage, SQL access, keys and integrity checking without a server. | Limited concurrency and distributed scale. |
| Jupyter | Visible analysis code, charts and narrative in one place. | Not a production orchestrator. |
| pytest + GitHub Actions | Repeatable tests and manual CI execution. | Remote workflow must be enabled and verified separately. |

This borrows the modular/reproducible principles of [Kedro](https://docs.kedro.org/en/stable/getting-started/kedro_concepts/) without requiring Kedro itself. Neither a consulting-firm certification nor a claim of equivalent production maturity is implied.

**Execution boundary:** `run_pipeline.py` is the historical batch entry point and `collect.py` orchestrates daily refreshes; notebooks read data but do not modify Bronze or Silver. Gold is only made available as the latest snapshot after a successful run. The same run ID connects all artifacts.

**Exit criterion:** source-to-insight flow, quality gates, storage, execution boundaries and trade-offs are documented and consistent with code.

## Phase 04 — Data ingestion

`code/ingestion.py` builds a bounded request for both price areas and four station/parameter combinations. Energinet uses `limit=0` for the small date-bounded price response; DMI follows HTTPS next-page links, with loop detection and a page cap. Station metadata is retrieved separately. A session applies timeouts and retries for temporary HTTP failures. There are no API keys in the repository.

`code/run_pipeline.py` selects either `--mode live` or `--mode demo`. The two modes have separate directories, manifests and pointers. Demo fixtures deliberately contain known quality problems and are generated using a fixed random seed. They are not fallback market values.

**Exit criterion:** requests complete, all required responses are present and raw rows are recorded. Mock HTTP and pagination tests pass; live connectivity remains unverified.

## Phase 05 — Raw storage (Bronze)

Each run stores its original JSON response bytes under `data/<mode>/<run_id>/bronze/`. Live calls also save URL, HTTP status and retrieval time in `.meta.json` files. The manifest contains the date range, mode, source counts and raw SHA-256 checksums. `--replay` reads a previous snapshot only after checksum verification; a new run is created instead of modifying the original.

**Operational rule:** snapshots are append-only by convention, not enforced by a storage service. Checksums detect accidental modification on replay; they are not access control or cryptographic proof of provider authenticity. Git ignores generated datasets; back them up if long-term retention is required.

**Exit criterion:** all required raw files preserved, manifest checksums present, identical replay tested and modified inputs rejected.

## Phase 06 — Data quality

`code/transform.py` validates required columns, keys, timestamps and units before downstream publication. The selected thresholds are explicit project policies, not provider guarantees.

| Rule | Threshold | Action |
|---|---|---|
| Required fields and valid keys | All mandatory fields and allowed area/station/parameter IDs | Fail the run on schema/key errors. |
| Price completeness | 100% of expected 15-minute UTC keys in each area | Fail; never fill missing prices. |
| Price values | Finite numbers; negative valid | Fail on missing or non-finite prices. |
| Duplicates | One value per logical key | Remove exact same-value repeats and count them; fail conflicting values. |
| Weather sanity | Temperature −40 to 50 °C; wind 0 to 80 m/s; exact ten-minute grid | Quarantine questionable records; review audit. |
| Weather hourly usability | At least four distinct valid observations of six | Otherwise leave hourly value null. |
| Weather overall coverage | At least 95% usable hours for each area/parameter | Fail on insufficient coverage. |
| Gold key integrity | Exactly one row per area × UTC hour, four price slots | Fail on mismatch. |

The quality report and rejected-weather file preserve evidence. Missing weather stays missing. Failure logs and the manifest are retained. The successful-run pointer is updated only after all checks and outputs complete.

**Exit criterion:** all mandatory checks pass; quality exceptions are visible; failed run does not replace last successful run. Synthetic failure and duplicate tests pass.

## Phase 07 — Data transformation (Silver)

1. Parse energy `TimeUTC` and DMI `observed` as timezone-aware UTC. Retain UTC as the canonical join key.
2. Filter the requested local-day boundaries in UTC. A month with an autumn clock change contains one extra UTC hour, not a duplicate.
3. Normalize price from DKK/MWh to DKK/kWh (divide by 1,000). Preserve both values.
4. For `wind_speed`, shift the observation timestamp back ten minutes to identify the interval it measures. For instantaneous `temp_dry`, retain the observation timestamp. Filter boundaries after this step.
5. Aggregate weather to hourly mean and sample count per area and parameter. Aggregate four quarter-hour prices to an equally weighted hourly price.
6. Export clean energy, ten-minute weather, and hourly weather CSVs. No predictive feature engineering or imputation is required for this EDA.

**Exit criterion:** units and timestamp semantics preserved, UTC grids complete, clock-change tests pass, missing weather remains explicit.

## Phase 08 — Data modeling (Gold)

The central analytical fact table has grain `area + hour_utc`. Price hours are the left side of a one-to-one join to weather, so missing weather cannot silently remove price observations. SQLite unique indexes enforce the energy, weather and Gold keys. `PRAGMA integrity_check` verifies the written database. CSV mirrors allow quick inspection in PyCharm.

### Data dictionary

| Table / file | Grain | Principal columns |
|---|---|---|
| `energy_15min` | area × 15-minute UTC delivery start | `timestamp_utc`, `area`, `price_dkk_mwh`, `price_dkk_kwh` |
| `weather_10min` | area × parameter × observation | `station_id`, `parameter`, `observed`, `timestamp_utc`, `interval_utc`, `hour_utc`, `value` |
| `weather_hourly` | area × parameter × UTC hour | `hour_utc`, `parameter`, `mean`, `count` |
| `energy_weather_hourly` | area × UTC hour | `price_dkk_kwh`, `price_slots`, `temperature_c`, `wind_mps`, `temperature_count`, `wind_count`, `local_date`, `local_hour`, `weekday`, `weather_complete` |
| `area_metrics` | area × selected run | Mean/quantiles, negative/high frequency, cheapest/dearest hour, weather correlations and sample counts |
| `flexibility_daily` | area × local date | `energy_kwh`, `baseline_dkk`, `shifted_dkk`, `saving_dkk`, `shift_start_local`, unrestricted cost/saving/start |
| `data_quality` | source × area × parameter | Expected/valid/missing/unexpected counts, coverage percentage and pass flag |

### Example analytical query

```sql
SELECT area, local_hour, AVG(price_dkk_kwh) AS mean_price
FROM energy_weather_hourly
GROUP BY area, local_hour
ORDER BY area, mean_price;
```

A production data warehouse could use a separate price-area and time dimension, but a small analytical fact table is sufficient for this two-area case. No redundant warehouse layer is added for appearance.

**Exit criterion:** Gold key is unique, required price coverage preserved and database integrity passes. For October 2026 expect 745 hours per area, 5,960 price rows and 1,490 hourly Gold rows.

## Phase 09 — EDA and business insights

`code/02_EDA.ipynb` reads SQLite with SQL, calculates its own analytical results and produces its own six charts. It does not merely display previously generated figures. The notebook is an executable narrative: question → data → method → evidence → decision limits.

| Question | Analytical approach | Decision supported |
|---|---|---|
| Q1. Low/high price periods? | Weekday/hour heatmap, average-hour ranking. | Screen candidate operating windows. |
| Q2. DK1 vs DK2? | Paired-hour regional spread, daily time series. | Understand geographic differences. |
| Q3. Wind and price? | Scatter and area-specific Spearman coefficient. | Prioritize further explanatory data. |
| Q4. Temperature and price? | Same approach with temperature. | Assess whether further demand analysis is justified. |
| Q5. Price extremes? | Original quarter-hour distribution, P05/P95 and threshold frequency. | Understand exposure and variation. |
| Q6. Flexibility value? | Cost comparison with constant energy and continuous operating windows. | Screen a possible customer pilot. |

### Scenario contract

A hypothetical process uses 100 kWh each day at 50 kW for two hours. Compare 17:00–19:00 against the cheapest continuous two-hour window within 06:00–22:00, and against the cheapest two-hour window across the entire same local day. Evaluate the original quarter-hour prices, not hourly means. The unrestricted option is an upper-bound opportunity for this assumed baseline and scope; operating-hours savings are a more constrained illustration. Neither is a customer forecast.

Spot cost = 12.5 kWh × sum of the eight delivery prices. A real decision needs meter data, actual tariffs and contract, operational availability, labor cost, production restrictions and service-level requirements. Do not extrapolate the October sample to annual savings. Day-ahead prices reflect forecast expectations and market conditions; realized station weather cannot establish causality or forecast accuracy.

**Exit criterion:** notebook runs top-to-bottom, charts have units and provenance labels, calculations are reproducible and conclusions distinguish observations from assumptions. Synthetic outputs are generated locally to demonstrate methodology; notebook outputs are cleared for publication and live interpretation is pending.

## Phase 10 — Automation, monitoring and delivery

`.github/workflows/pipeline.yml` installs dependencies, runs tests, executes a demo and runs both notebooks on push/pull request. CI runs only the synthetic demonstration. Local scheduled collection is available through `code/collect.py`; it is opt-in, not deployed. Remote live requests and artifact publication remain disabled for this placeholder. The GitHub workflow has not yet been executed in a remote repository.

### Scheduled collection

`collect.py` runs immediately on start and checks for completed Danish calendar days every 60 minutes. The first run starts with yesterday; subsequent runs resume after the last committed day. It reuses the full-day quality gates and writes accepted records to `data/collector/<mode>/history.sqlite` in a single transaction per day, with unique observation keys and a checkpoint in `collected_days`. Daily snapshots remain in `data/collector/runs/<mode>/`. Failed days are not checkpointed and are retried before later dates. Previously accepted days are not refreshed for source revisions. Demo and live data never share a database. Stop the process in PyCharm or with Ctrl+C; it resumes on the next launch. Run one instance at a time. This is local scheduled batch collection, not continuous intraday ingestion, and requires an awake computer and internet. The EDA notebook can read the cumulative database; its daily coverage audit retains the day as a column. Real provider behavior and remote deployment remain pending.

### Operating procedure

| Event | Action | Evidence / owner |
|---|---|---|
| New data period | Start the collector, or run the historical `--previous-month` option. | Run ID, manifest, raw metadata; engineer. |
| Schema or connection failure | Inspect run log and provider changes; fix connector; retry. | Failed manifest; engineer. |
| Quality threshold failure | Review coverage and rejected observations; resolve source issue; do not lower rules without a documented reason. | Quality audit; engineer/analyst. |
| Successful run | Review discovery and EDA notebooks; confirm mode/date and completeness. | Notebook outputs; analyst. |
| Website publication | Review business claims, attribution, scope and release decision. | Approved live results; owner. |

### Monitoring and release checklist

- Freshness: inspect the latest collected day and collector log; a failed or missing day remains pending.
- Completeness: 100% energy keys, at least 95% weather hourly coverage per series.
- Exceptions: inspect run logs, rejected rows and duplicates before accepting a new period.
- Reproducibility: preserve Bronze, manifest, package versions and code revision; run replay when investigating a result.
- Security: do not commit credentials; public APIs only; no personal data ingested.
- Retention: local runs persist until removed. No GitHub artifacts are retained by the placeholder workflow. Long-term production retention and alerting are not implemented.
- Publication: no synthetic numerical results, no real customer savings claim, no automatic website deployment.

**Exit criterion:** locally executable tests and demo-only workflow configuration are present; local scheduling is tested with synthetic data; remote CI and live refresh require separate validation.

---

## Verification record and phase acceptance

| Phase | Implementation | Evidence status |
|---|---|---|
| 1 · Business understanding | MASTER, six questions and KPIs | Defined; hypothetical stakeholders |
| 2 · Discovery | Source catalog, profile, notebook, live pilot command | Docs + fixture verified; live pilot pending |
| 3 · Architecture | Diagram and technical decisions | Implemented and reviewed |
| 4 · Ingestion | Connectors, timeouts, retry, pagination | Mock HTTP verified; live pending |
| 5 · Bronze | JSON, metadata, checksums, replay | Offline tested |
| 6 · Quality | Fail-closed validation, quarantine and audit | Offline tested |
| 7 · Silver | Time/units, hourly aggregation | Offline tested including DST |
| 8 · Gold | Unique keys, SQL database, integrity check | Offline tested |
| 9 · EDA | Directly calculated notebook, six figures | Executed on synthetic snapshot; live findings pending |
| 10 · Operations | Local collector, cumulative SQLite, tests, demo-only CI, logs | Offline tested; live and remote workflow pending |

### Test evidence

**Local verification: 18/18 pytest tests passed; both notebooks executed without errors; six EDA figures rendered.** Tested with Python 3.13.5. Direct dependency versions are pinned in `requirements.txt` (not a complete transitive lockfile).

A freshly generated October synthetic run contains 5,960 price observations and 1,490 Gold rows. The intentionally injected weather duplicate and suspicious value are handled, one hourly temperature value remains missing, and all six coverage checks pass. The automated test suite covers date boundaries, both daylight-saving transitions, unit conversion, key and schema validation, exact/conflicting duplicates, weather rejection and coverage, joins, wind timestamp semantics, scenario constraints, pagination, replay/checksum failure, last-successful pointer protection and mocked HTTP connector execution, scheduled restart/catch-up, duplicate prevention and failure retry. These are tests of the implementation, not confirmation of provider data quality.

**Release status: placeholder.** The prototype can be demonstrated in PyCharm now. The repository is a starting point for independent development, not a completed personal implementation. Before describing the project as an evidence-based consulting case, validate the real seven-day pilot, run the full month, rerun both notebooks against live data and review the resulting findings. A more mature engagement would also include customer-specific tariffs and operational data, multi-season validation, distributed weather coverage, remote monitoring and a durable data-retention policy.


## Independent development backlog

- [ ] Review and explain every pipeline function and notebook calculation.
- [ ] Validate the seven-day live pilot and record provider response contracts.
- [ ] Independently implement or revise the connectors and transformations as required.
- [ ] Run the monthly live analysis and critically interpret the findings.
- [ ] Verify GitHub CI and decide whether live refresh is needed.
- [ ] Review attribution, data quality and business claims before publishing a portfolio case.

The prototype is provided as an AI-assisted starting point. No independent completion, client delivery or consulting-firm affiliation is claimed.
