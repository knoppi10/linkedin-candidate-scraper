import csv
from datetime import datetime
import os

FIELDNAMES = ["name", "headline", "company", "location", "extra", "linkedin_url", "search_query"]


def save_candidates(candidates: list[dict]):
    """
    Save enriched candidate data to a CSV file.

    Parameters
    ----------
    candidates : list[dict]
        List of dicts with keys: name, headline, company, location, linkedin_url, search_query
    """
    if not os.path.exists("scraped_data"):
        os.mkdir("scraped_data")

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    file_name = f"scraped_data/candidates_{timestamp}.csv"

    with open(file_name, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(candidates)

    print(f"Saved {len(candidates)} candidates to {file_name}")
