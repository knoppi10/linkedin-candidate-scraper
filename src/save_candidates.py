import csv
from datetime import datetime
import os

FIELDNAMES = ["name", "headline", "company", "location", "extra", "linkedin_url", "search_query"]


def save_candidates(candidates: list[dict], prefix: str = "", subdir: str = ""):
    """
    Save enriched candidate data to a timestamped CSV file.

    Parameters
    ----------
    candidates : list[dict]
        List of dicts with keys: name, headline, company, location, linkedin_url, search_query
    prefix : str, optional
        Filename prefix — kept short for compact filenames
        (e.g. 'spm' → candidates_spm_20260428-130916.csv).
    subdir : str, optional
        Subdirectory under scraped_data/ — typically the human-readable role name
        (e.g. 'senior_product_manager').
        Defaults to `prefix` if not given. Empty string keeps files in scraped_data/.
    """
    folder = subdir if subdir else prefix
    base = os.path.join("scraped_data", folder) if folder else "scraped_data"
    os.makedirs(base, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tag = f"{prefix}_" if prefix else ""
    file_name = os.path.join(base, f"candidates_{tag}{timestamp}.csv")

    with open(file_name, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(candidates)

    print(f"Saved {len(candidates)} candidates to {file_name}")
