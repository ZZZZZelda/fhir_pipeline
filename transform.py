import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

COLUMNS = [
    "patient_id", "family_name", "given_name", "gender",
    "birth_date", "city", "state", "postal_code", "last_updated",
]


def load_patients(path):
    """Read saved FHIR data: a list of Patient resources, or a Bundle of them."""
    with open(path) as f:
        data = json.load(f)
    if isinstance(data, dict) and data.get("resourceType") == "Bundle":
        data = [e["resource"] for e in data.get("entry", [])]
    return data


def _first(items, default=None):
    """First element of a list, or default if the list is missing or empty."""
    return items[0] if items else default


def patient_to_row(patient):
    """Pick the fields we want from one Patient resource. Missing fields become None."""
    name = _first(patient.get("name"), {})
    address = _first(patient.get("address"), {})
    return {
        "patient_id": patient.get("id"),
        "family_name": name.get("family"),
        "given_name": _first(name.get("given")),
        "gender": patient.get("gender"),
        "birth_date": patient.get("birthDate"),
        "city": address.get("city"),
        "state": address.get("state"),
        "postal_code": address.get("postalCode"),
        "last_updated": patient.get("meta", {}).get("lastUpdated"),
    }


def flatten_patients(patients):
    """Turn a list of Patient resources into a flat DataFrame."""
    rows = [patient_to_row(p) for p in patients if p.get("resourceType") == "Patient"]
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["birth_date"] = pd.to_datetime(df["birth_date"], errors="coerce")
    logger.info("Flattened %d patients (%d missing birth date)", len(df), df["birth_date"].isna().sum())
    return df


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    patients = load_patients("data/raw/patients.json")
    df = flatten_patients(patients)

    logger.info("patient_id unique: %s", df["patient_id"].is_unique)
    logger.info("Missing values:\n%s", df.isna().sum())

    out = Path("data/processed/patients.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    logger.info("Saved %d rows to %s", len(df), out)