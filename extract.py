import json
from pathlib import Path
import logging
import time
import requests

BASE_URL = "https://hapi.fhir.org/baseR4"

logger = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}

def get_patients(count=10):
    """Fetch a page of Patient resources from the FHIR server.
    Returns the parsed JSON (a FHIR 'Bundle') as a Python dict.
    """
    response = requests.get(
        f"{BASE_URL}/Patient",
        params={"_count": count},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()

def get_with_retry(url, params=None, retries=3, backoff=2, timeout=30):
    """GET with retries for temporary failures. Raises on permanent ones."""
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, params=params, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout) as exc:
            error = repr(exc)
        else:
            if response.status_code not in RETRY_STATUS:
                response.raise_for_status()  # 4xx raises here, no retry
                return response
            error = f"HTTP {response.status_code}"

        if attempt == retries:
            raise RuntimeError(f"Giving up on {url} after {retries} attempts: {error}")

        wait = backoff ** attempt  # 2s, then 4s
        logger.warning("Attempt %d/%d failed (%s). Retrying in %ds", attempt, retries, error, wait)
        time.sleep(wait)


def save_json(data, path):
    """Write a Python object to a JSON file, creating folders if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def get_all_patients(count=50, max_pages=3):
    """Follow the Bundle's 'next' links and return a flat list of Patient resources."""
    url = f"{BASE_URL}/Patient"
    params = {"_count": count}
    patients = []

    for _ in range(max_pages):
        response = get_with_retry(url, params=params)
        bundle = response.json()

        patients.extend(e["resource"] for e in bundle.get("entry", []))

        next_url = next(
            (l["url"] for l in bundle.get("link", []) if l["relation"] == "next"),
            None,
        )
        if not next_url:
            break
        url, params = next_url, None  # the next URL already contains the parameters

    return patients
