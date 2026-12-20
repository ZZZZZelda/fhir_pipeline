from extract import get_all_patients, save_json

if __name__ == "__main__":
    patients = get_all_patients(count=50, max_pages=3)
    print(f"Fetched {len(patients)} patients")
    save_json(patients, "data/raw/patients.json")