import csv
import os
import shutil
import sys
import time
import random
import urllib.parse
from datetime import datetime

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchWindowException,
    WebDriverException,
)

# Only these mean the browser is truly gone — bail and save checkpoint.
# Generic WebDriverException / TimeoutException must NOT trigger bailout, since
# TimeoutException is what fires when Google serves a CAPTCHA page.
DEAD_BROWSER = (InvalidSessionIdException, NoSuchWindowException)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import src.extract_candidate_information as extract


CHECKPOINT_FIELDS = ["name", "headline", "company", "location", "extra", "linkedin_url", "search_query"]


def _checkpoint_path(tag: str = "") -> str:
    os.makedirs("scraped_data", exist_ok=True)
    return f"scraped_data/_checkpoint_{tag}.csv" if tag else "scraped_data/_checkpoint.csv"


def _write_checkpoint(candidates: list[dict], tag: str = "") -> None:
    """Atomically rewrite the checkpoint CSV with everything scraped so far."""
    path = _checkpoint_path(tag)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CHECKPOINT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(candidates)
    os.replace(tmp, path)


def load_checkpoint(tag: str = "") -> list[dict]:
    """Load the previous run's checkpoint if it exists (for resuming after a crash)."""
    path = _checkpoint_path(tag)
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def clear_checkpoint(tag: str = "") -> None:
    path = _checkpoint_path(tag)
    if os.path.exists(path):
        os.remove(path)


# ─── Chrome / ChromeDriver resolution ─────────────────────────────────────────
# Defaults to env vars, then falls back to common locations on macOS / Linux.
# Set CHROME_BINARY and/or CHROMEDRIVER_PATH to override.

_DEFAULT_CHROME_BINARIES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Google Chrome Beta.app/Contents/MacOS/Google Chrome Beta",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
]


def _resolve_chrome_binary() -> str | None:
    env = os.environ.get("CHROME_BINARY")
    if env and os.path.isfile(env):
        return env
    for p in _DEFAULT_CHROME_BINARIES:
        if os.path.isfile(p):
            return p
    return None  # Selenium will fall back to system default


def _resolve_chromedriver() -> str:
    env = os.environ.get("CHROMEDRIVER_PATH")
    if env and os.path.isfile(env):
        return env
    found = shutil.which("chromedriver")
    if found:
        return found
    sys.exit(
        "chromedriver not found.\n"
        "Install it (e.g. `brew install --cask chromedriver`) "
        "or set CHROMEDRIVER_PATH to its location."
    )


def scrape_google(search_queries: list[str], max_pages: int = 5, checkpoint_tag: str = "") -> list[dict]:
    """
    Search Google for LinkedIn profiles using X-Ray search queries.

    Parameters
    ----------
    search_queries : list[str]
        List of Google search queries (e.g. 'site:linkedin.com/in "Operations Manager" ...').
    max_pages : int, optional
        Maximum number of Google result pages to scrape per query (default 5 = 50 results).

    Returns
    -------
    list[dict]
        Deduplicated list of candidate dictionaries.
    """

    # --- Chrome Setup (anti-detection via JS) ---
    chrome_options = Options()
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option("useAutomationExtension", False)
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Macintosh; ARM Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36")
    chrome_options.add_argument("--lang=en-US")
    chrome_options.add_argument("--disable-notifications")
    chrome_binary = _resolve_chrome_binary()
    if chrome_binary:
        chrome_options.binary_location = chrome_binary

    driver = webdriver.Chrome(service=Service(_resolve_chromedriver()), options=chrome_options)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })

    all_candidates: list[dict] = []
    seen_urls: set[str] = set()

    # Resume from checkpoint if a prior run crashed
    prior = load_checkpoint(checkpoint_tag)
    if prior:
        for c in prior:
            u = c.get("linkedin_url", "")
            if u and u not in seen_urls:
                seen_urls.add(u)
                all_candidates.append(c)
        print(f"[Resume] Loaded {len(all_candidates)} candidates from previous checkpoint.")

    def _safe_quit():
        try:
            driver.quit()
        except Exception:
            pass

    try:
        for query in search_queries:
            print(f"\nSearching: {query}")
            page_count = 0
            next_side = True

            while next_side:
                start_time = time.time()

                if (page_count != 0) and (page_count == max_pages):
                    break

                start = page_count * 10
                encoded_query = urllib.parse.quote_plus(query)
                url = f"https://www.google.com/search?q={encoded_query}&hl=en&num=10&start={start}"

                try:
                    driver.get(url)
                except DEAD_BROWSER as e:
                    print(f"  ⚠️  Browser session lost ({type(e).__name__}). Saving checkpoint and stopping.")
                    _write_checkpoint(all_candidates, checkpoint_tag)
                    _safe_quit()
                    print(f"\nReturning {len(all_candidates)} candidates collected so far.")
                    return all_candidates

                # Wait for Google results — pause if CAPTCHA appears
                page_loaded = False
                while True:
                    try:
                        WebDriverWait(driver, 8).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, "div#search"))
                        )
                        page_loaded = True
                        break
                    except DEAD_BROWSER:
                        print(f"  ⚠️  Browser closed during wait. Saving checkpoint and stopping.")
                        _write_checkpoint(all_candidates, checkpoint_tag)
                        _safe_quit()
                        return all_candidates
                    except Exception:
                        try:
                            page_text = driver.page_source.lower()
                        except DEAD_BROWSER:
                            print(f"  ⚠️  Browser closed. Saving checkpoint and stopping.")
                            _write_checkpoint(all_candidates, checkpoint_tag)
                            _safe_quit()
                            return all_candidates
                        try:
                            current_url = driver.current_url.lower()
                        except DEAD_BROWSER:
                            current_url = ""
                        is_captcha = (
                            "captcha" in page_text
                            or "unusual traffic" in page_text
                            or "/sorry/" in current_url
                            or "ipv4.google.com/sorry" in current_url
                        )
                        if is_captcha:
                            print(f"\n  ⚠️  CAPTCHA! Bitte im Browser lösen, dann Enter drücken...")
                            print(f"  (Bisher {len(all_candidates)} Kandidaten gespeichert in checkpoint)")
                            _write_checkpoint(all_candidates, checkpoint_tag)  # save before blocking on input
                            try:
                                input("  Weiter mit Enter (oder Ctrl+C zum Abbrechen): ")
                            except KeyboardInterrupt:
                                print("\n  Abgebrochen — Checkpoint behalten.")
                                _safe_quit()
                                return all_candidates
                        else:
                            print(f"  Keine Ergebnisse auf Seite {page_count + 1} — nächste Query")
                            next_side = False
                            break

                if not page_loaded:
                    page_count += 1
                    continue

                try:
                    html = driver.page_source
                except DEAD_BROWSER:
                    print(f"  ⚠️  Browser closed. Saving checkpoint and stopping.")
                    _write_checkpoint(all_candidates, checkpoint_tag)
                    _safe_quit()
                    return all_candidates

                # Save first page HTML for debugging
                if page_count == 0 and query == search_queries[0]:
                    with open("scraped_data/debug_page.html", "w", encoding="utf-8") as f:
                        f.write(html)
                    print("  [Debug] Saved page HTML to scraped_data/debug_page.html")

                soup = BeautifulSoup(html, "html.parser")

                # Check for next-page button before extracting
                next_button = soup.find("a", id="pnnext")
                if next_button is None:
                    next_side = False  # last page — still process current results

                # Extract candidates (URL + name + headline + company + location)
                results = extract.extract_candidate_information(soup, query)
                print(f"  Page {page_count + 1}: found {len(results)} candidates")

                # Deduplicate by linkedin_url
                for candidate in results:
                    url = candidate["linkedin_url"]
                    if url not in seen_urls:
                        seen_urls.add(url)
                        all_candidates.append(candidate)

                # Anti-blocking delay (same logic as scrape_yelp.py)
                end_time = time.time()
                execution_time = end_time - start_time
                if execution_time < 4:
                    time.sleep(random.randint(4, 10))

                page_count += 1

            # Persist after each query so a later crash never wastes finished queries
            _write_checkpoint(all_candidates, checkpoint_tag)

            # Human-like pause between queries
            time.sleep(random.uniform(1.5, 3.5))
    except KeyboardInterrupt:
        print(f"\n  Abgebrochen — {len(all_candidates)} Kandidaten gespeichert in checkpoint.")
        _write_checkpoint(all_candidates, checkpoint_tag)
    finally:
        _safe_quit()

    print(f"\nTotal unique candidates found: {len(all_candidates)}")
    return all_candidates
