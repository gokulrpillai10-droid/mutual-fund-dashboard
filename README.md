# Mutual Fund Performance Dashboard

A Streamlit dashboard that compares Indian mutual funds (Direct plan, Growth option) on returns, risk and SIP
outcomes. It is an educational portfolio project. **It is not investment advice.**

Live demo: https://mutualfund-performance-dashboard-12.streamlit.app

This repository is a code-only snapshot of commit `300f0ca`.

## The database is not included

The dashboard reads one SQLite file, `mf/data/dash.db`, that this repository does **not** contain. You build it
yourself from NAV data published by AMFI (the Association of Mutual Funds in India), using the pipeline code in
`mf/src/`. Until you do, the app starts and shows "data/dash.db not found". Check AMFI's terms of use before you
download, store or republish its data. The data comes from AMFI's scheme list and a public NAV-history mirror; this
project does not ship or redistribute any of it.

## What it shows

Six pages:

- **Overview**: median returns, drawdown and Calmar ratio by category, a return-versus-drawdown view, and a category table.
- **Rolling returns**: rolling 1-, 3- and 5-year returns per fund, with the category median and the middle 50% band.
- **Drawdown**: fall from the previous peak over the full history, with peak, trough and recovery dates.
- **Scheme explorer**: volatility against 5-year return for every fund, a top-10 table by Calmar ratio, and a per-fund detail view.
- **SIP returns**: XIRR of monthly SIPs for a chosen amount, day of month and horizon; a rolling SIP distribution by end month; and a fund-by-fund SIP journey of invested amount against value.
- **Data notes**: sources, universe, cleaning rules, metric definitions, caveats and the cleaning log.

Metrics are computed from NAVs only (before tax and exit load). No risk-free rate is used, so there is no Sharpe ratio.
Figures cover only schemes that still exist, so they are likely biased (returns overstated, drawdowns understated).

## Stack

Python 3, Streamlit, pandas, NumPy, Plotly and SQLite. Pinned versions are in `mf/requirements.txt`; test tools are
in `mf/requirements-dev.txt`.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r mf/requirements.txt

cd mf
mkdir -p data out
# 1. download the AMFI scheme list (read AMFI's terms of use first), then build the database
curl -sSL -o data/NAVAll.txt https://www.amfiindia.com/spages/NAVAll.txt
python3 src/universe.py data/NAVAll.txt data/universe.csv
python3 src/fetch_nav.py data/universe.csv data/raw
python3 src/load.py data/universe.csv data/raw data/mf.db data/dq_report.csv
python3 src/metrics.py data/mf.db out
python3 src/sip.py out
python3 src/build_dash_db.py out data/dash.db
# 2. start the app
streamlit run app.py
```

Each pipeline step is described at the top of its script.

## Rebuilding the data

- **The database is not included.** To rebuild it you download the AMFI scheme list (`data/NAVAll.txt`) and each
  scheme's NAV history yourself, then run the pipeline steps in this order: `src/universe.py` (writes
  `data/universe.csv`), `src/fetch_nav.py` (downloads one JSON file per scheme into `data/raw`, from a free public
  feed that mirrors AMFI), `src/load.py` (writes `data/mf.db` and `data/dq_report.csv`), `src/metrics.py` (writes
  the metric tables into `out/`), `src/sip.py` (adds the SIP tables to `out/`) and `src/build_dash_db.py` (writes
  `data/dash.db`). Read AMFI's terms of use before you download anything, and do not republish AMFI data.
- **One correction is missing from a rebuild.** The maintainer's live database applies a correction for a single
  fund on a single day, where the free NAV feed differed from AMFI. The correction file is not in this repository, so
  a rebuilt database will not have it and a figure for that fund can differ slightly.
- **Benchmark figures stay hidden.** The pipeline does not create the benchmark metadata table, so a rebuilt
  database hides benchmark figures. This is intended.
- **Not fully tested from this repository alone.** The load step (`src/load.py`) has not been run end to end from
  this repository by itself.
- **Some tests stay skipped.** Tests that need the maintainer's data files stay skipped even after you rebuild.

## Tests

```bash
pip install -r mf/requirements-dev.txt
python3 -m pytest mf/tests/
```

This repository does not include the database, so the tests that need it are **skipped** here, with a message that
says why. In this repository the suite gives **347 passed, 300 skipped, 0 failed** (at the snapshot commit above).
The full suite runs against the maintainer's own database and project data files: 1301 passed, 0 skipped. Those
tests are skipped unless `mf/data/dash.db` and a few other small data files (`universe.csv`, `dq_report.csv`,
`nav_overrides.csv`, `plan_type_unverified.csv`, `release_record.json`) are all present, and the last two are not
part of this repository, so they also stay skipped on a database you build yourself. The skipped tests are listed in
`mf/tests/needs_data_files.txt` and `mf/tests/needs_repo_docs.txt`.

## Licence

The code is MIT licensed (see `LICENSE`). The licence covers the code only, not AMFI data or any data you download.
