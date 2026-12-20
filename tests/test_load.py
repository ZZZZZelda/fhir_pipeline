import duckdb
import pandas as pd
import pytest

from load import TABLE, count_rows, load, prepare
from transform import COLUMNS


def make_df(rows):
    """Build a DataFrame shaped like flatten_patients() output."""
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["birth_date"] = pd.to_datetime(df["birth_date"], errors="coerce")
    return df

def patient(pid, family="Doe", updated="2026-09-25T11:00:00.000-04:00"):
    return [pid, family, "Jane", "female", "1980-01-01", None, None, None, updated]


@pytest.fixture
def con():
    connection = duckdb.connect(":memory:")
    yield connection
    connection.close()


def test_first_load_inserts_all_rows(con):
    new = load(con, make_df([patient("a"), patient("b")]))
    assert new == 2
    assert count_rows(con) == 2


def test_rerunning_the_same_load_does_not_duplicate(con):
    df = make_df([patient("a"), patient("b")])
    load(con, df)
    new = load(con, df)
    assert new == 0
    assert count_rows(con) == 2


def test_newer_version_updates_existing_row(con):
    load(con, make_df([patient("a", family="Old", updated="2026-09-25T11:00:00.000-04:00")]))
    load(con, make_df([patient("a", family="New", updated="2026-10-01T11:00:00.000-04:00")]))
    assert con.execute(f"SELECT family_name FROM {TABLE} WHERE patient_id = 'a'").fetchall()[0][0] == "New"
    assert count_rows(con) == 1


def test_older_version_does_not_overwrite_newer(con):
    load(con, make_df([patient("a", family="New", updated="2026-10-01T11:00:00.000-04:00")]))
    load(con, make_df([patient("a", family="Old", updated="2026-09-25T11:00:00.000-04:00")]))
    assert con.execute(f"SELECT family_name FROM {TABLE} WHERE patient_id = 'a'").fetchall()[0][0] == "New"


def test_duplicate_ids_in_one_batch_keep_the_newest():
    df = make_df([
        patient("a", family="Old", updated="2026-09-25T11:00:00.000-04:00"),
        patient("a", family="New", updated="2026-10-01T11:00:00.000-04:00"),
    ])
    out = prepare(df)
    assert len(out) == 1
    assert out.loc[0, "family_name"] == "New"


def test_rows_without_patient_id_are_dropped():
    df = make_df([patient("a"), patient(None)])
    assert len(prepare(df)) == 1


def test_missing_birth_date_loads_as_null(con):
    row = patient("a")
    row[4] = None
    load(con, make_df([row]))
    assert con.execute(f"SELECT birth_date FROM {TABLE}").fetchall()[0][0] is None