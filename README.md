# fhir_pipeline

A small data pipeline that pulls Patient resources from the public HAPI FHIR test server, flattens them with pandas, and loads them into a raw table with an idempotent `MERGE`. It runs on DuckDB now, and the load step is written so it can move to Snowflake later.

Synthetic and public test data only. No real member data (PHI) is used.

## What it does

1. **Extract** (`extract.py`, `run_pipeline.py`): calls the FHIR API with paging and retries, and saves the raw Patient resources to `data/raw/patients.json`.
2. **Transform** (`transform.py`): flattens each Patient into one row (id, name, gender, birth date, address, last updated) as a pandas DataFrame. Missing fields become empty values instead of errors.
3. **Load** (`load.py`): loads the DataFrame into a `raw_patients` table in a local DuckDB file using `MERGE`.

## Design notes

- **Safe to rerun.** The `MERGE` is keyed on `patient_id`. New patients are inserted, and an existing row is updated only when the incoming `last_updated` is newer. Running the load twice gives the same table.
- **Raw data stays complete.** Records with missing values, such as a missing birth date, are loaded as `NULL` and are not dropped. Filtering belongs in a later layer (a view or dbt staging).
- **Duplicates in one batch.** If the same `patient_id` appears twice in a batch, the newest version is kept. Rows with no `patient_id` are dropped.
- **Logging.** Each step logs counts, such as rows flattened and rows newly merged.

## Setup

Requires Python 3.12 (a conda environment is used here).

```
conda create -n de-python python=3.12 -y
conda activate de-python
python -m pip install requests pandas duckdb pytest
```

## Run

From the project folder:

```
python run_pipeline.py     # fetch patients, save data/raw/patients.json
python load.py             # flatten and merge into data/warehouse.duckdb
```

Check the result:

```
duckdb -readonly data/warehouse.duckdb "select count(*) from raw_patients;"
```

## Tests

```
python -m pytest -v
```

- `tests/test_transform.py`: flattening, missing fields, empty input, bad dates.
- `tests/test_load.py`: first load, rerun without duplicates, newer and older versions, duplicates in a batch, missing IDs, missing birth dates. These use an in-memory DuckDB, so your real database file is never touched.

## Project layout

```
extract.py        API calls, paging, retries
run_pipeline.py   runs the extract step
transform.py      flatten Patient resources into a DataFrame
load.py           create table, stage, MERGE into raw_patients
tests/            pytest tests
data/             generated files (not committed)
```

## Next

Switch `load.py` from DuckDB to Snowflake. Only the connection and the staging step change, and the `MERGE` SQL stays the same.