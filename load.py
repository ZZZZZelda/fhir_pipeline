import logging
from pathlib import Path

import duckdb
import pandas as pd

from transform import COLUMNS, flatten_patients, load_patients

logger = logging.getLogger(__name__)

TABLE = "raw_patients"
STAGE = "patients_stage"
KEY = "patient_id"

# Plain SQL types that mean the same thing in DuckDB and Snowflake.
CREATE_TABLE_SQL = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    patient_id   VARCHAR,
    family_name  VARCHAR,
    given_name   VARCHAR,
    gender       VARCHAR,
    birth_date   DATE,
    city         VARCHAR,
    state        VARCHAR,
    postal_code  VARCHAR,
    last_updated TIMESTAMPTZ,
    loaded_at    TIMESTAMPTZ
)
"""


def prepare(df):
    """Clean a flattened DataFrame so it is safe to MERGE.

    - keep only the expected columns
    - drop rows with no patient_id (nothing to match on)
    - parse last_updated as a UTC timestamp
    - keep one row per patient_id (the newest), because MERGE can fail or behave
      unpredictably if the same key appears twice in the source
    """
    out = df[COLUMNS].copy()
    out = out[out[KEY].notna()]
    out["last_updated"] = pd.to_datetime(out["last_updated"], utc=True, errors="coerce")
    # NaT sorts first, so a row with a real timestamp always wins over one without
    out = out.sort_values("last_updated", na_position="first")
    out = out.drop_duplicates(subset=KEY, keep="last")
    return out.reset_index(drop=True)


def stage_dataframe(con, df):
    """Make the DataFrame visible to SQL as a table called patients_stage.

    This is the only DuckDB-specific step. For Snowflake you will replace it
    with write_pandas() into a temporary table of the same name.
    """
    con.register(STAGE, df)


def merge_sql():
    """Build the MERGE statement from COLUMNS, so it never drifts from transform.py."""
    update_set = ", ".join(f"{c} = s.{c}" for c in COLUMNS if c != KEY)
    insert_cols = ", ".join(COLUMNS + ["loaded_at"])
    insert_vals = ", ".join([f"s.{c}" for c in COLUMNS] + ["current_timestamp"])
    return f"""
    MERGE INTO {TABLE} AS t
    USING {STAGE} AS s
    ON t.{KEY} = s.{KEY}
    WHEN MATCHED AND (t.last_updated IS NULL OR s.last_updated > t.last_updated) THEN
        UPDATE SET {update_set}, loaded_at = current_timestamp
    WHEN NOT MATCHED THEN
        INSERT ({insert_cols}) VALUES ({insert_vals})
    """


def count_rows(con):
    return con.execute(f"SELECT count(*) FROM {TABLE}").fetchall()[0][0]


def load(con, df):
    """Create the raw table if needed, then upsert the DataFrame into it."""
    batch = prepare(df)
    con.execute(CREATE_TABLE_SQL)
    before = count_rows(con)

    stage_dataframe(con, batch)
    con.execute(merge_sql())
    con.unregister(STAGE)

    after = count_rows(con)
    logger.info(
        "Merged %d rows into %s: %d new, %d already existed (table now has %d rows)",
        len(batch), TABLE, after - before, len(batch) - (after - before), after,
    )
    return after - before


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    patients = load_patients("data/raw/patients.json")
    df = flatten_patients(patients)

    db_path = Path("data/warehouse.duckdb")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        load(con, df)
    finally:
        con.close()