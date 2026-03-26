import time
import random
import urllib.parse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import src.extract_candidate_information as extract


def scrape_google(search_queries: list[str], max_pages: int = 5) -> list[dict]:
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
    chrome_options.binary_location = "/Users/paulkonopka/Desktop/Google Chrome.app/Contents/MacOS/Google Chrome"

    driver = webdriver.Chrome(service=Service("/opt/homebrew/bin/chromedriver"), options=chrome_options)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })

    all_candidates = []
    seen_urls = set()  # deduplication across queries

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
            except Exception as e:
                print(f"  Browser closed unexpectedly: {e}")
                break

            # Wait for Google results — pause if CAPTCHA appears
            page_loaded = False
            while True:
                try:
                    WebDriverWait(driver, 8).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, "div#search"))
                    )
                    page_loaded = True
                    break
                except Exception:
                    page_text = driver.page_source.lower()
                    if "captcha" in page_text or "unusual traffic" in page_text:
                        print(f"\n  ⚠️  CAPTCHA! Bitte im Browser lösen, dann Enter drücken...")
                        input("  Weiter mit Enter: ")
                    else:
                        print(f"  Keine Ergebnisse auf Seite {page_count + 1} — nächste Query")
                        next_side = False
                        break

            if not page_loaded:
                page_count += 1
                continue

            html = driver.page_source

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

        # Human-like pause between queries
        time.sleep(random.uniform(1.5, 3.5))

    driver.quit()

    print(f"\nTotal unique candidates found: {len(all_candidates)}")
    return all_candidates
