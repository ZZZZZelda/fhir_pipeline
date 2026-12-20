import pandas as pd

from transform import COLUMNS, flatten_patients, patient_to_row

FULL_PATIENT = {
    "resourceType": "Patient",
    "id": "nhanes-1",
    "name": [{"use": "official", "family": "Pemberton", "given": ["Jerome"]}],
    "gender": "male",
    "birthDate": "1964-07-15",
    "meta": {"lastUpdated": "2026-09-25T11:17:19.682-04:00"},
}

# Mirrors the TestDaniel records: a name, but no gender or birth date
MINIMAL_PATIENT = {
    "resourceType": "Patient",
    "id": "3015",
    "name": [{"family": "TestDaniel", "given": ["AMARI"]}],
}


def test_patient_to_row_full_record():
    row = patient_to_row(FULL_PATIENT)
    assert row["patient_id"] == "nhanes-1"
    assert row["family_name"] == "Pemberton"
    assert row["given_name"] == "Jerome"
    assert row["gender"] == "male"
    assert row["birth_date"] == "1964-07-15"


def test_patient_to_row_missing_fields_become_none():
    row = patient_to_row(MINIMAL_PATIENT)
    assert row["gender"] is None
    assert row["birth_date"] is None
    assert row["city"] is None


def test_patient_to_row_with_no_name_does_not_crash():
    row = patient_to_row({"resourceType": "Patient", "id": "x"})
    assert row["family_name"] is None
    assert row["given_name"] is None


def test_flatten_returns_expected_columns_and_rows():
    df = flatten_patients([FULL_PATIENT, MINIMAL_PATIENT])
    assert list(df.columns) == COLUMNS
    assert len(df) == 2


def test_flatten_skips_non_patient_resources():
    df = flatten_patients([FULL_PATIENT, {"resourceType": "Observation", "id": "o1"}])
    assert len(df) == 1


def test_flatten_empty_input_keeps_columns():
    df = flatten_patients([])
    assert df.empty
    assert list(df.columns) == COLUMNS


def test_unparseable_birth_date_becomes_missing():
    bad = {**FULL_PATIENT, "birthDate": "not-a-date"}
    df = flatten_patients([bad])
    assert pd.isna(df.loc[0, "birth_date"])