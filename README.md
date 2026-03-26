# LinkedIn Candidate Scraper

Data-driven candidate sourcing via **Google X-Ray search** (`site:linkedin.com/in ...`).
No LinkedIn login required. Extracts name, headline, company, location, and profile snippet directly from Google search results, then filters candidates automatically into a shortlist.

## What it does

1. Searches Google for LinkedIn profiles matching your criteria (role, background, language, region)
2. Extracts structured candidate data from each result page (name, headline, company, location, extra text)
3. Saves all candidates to a timestamped CSV
4. Classifies candidates as **GOOD_FIT**, **MAYBE**, or **EXCLUDE** based on configurable keyword rules
5. Exports a colour-coded Excel shortlist (green = Berlin, blue = Hamburg, yellow = East Germany)

**Result from this project:** ~900 profiles scraped → 52 candidates shortlisted for an Operations Manager role (startup, technical procurement background, German-speaking).

## Project structure

```
.
├── main_linkedin.py          # Round 1: broad national search
├── run_round2.py             # Round 2: regional deep-dive (all-in-one: scrape + filter + export)
├── filter_candidates.py      # Standalone filter for Round 1 CSV output
├── src/
│   ├── scrape_google.py              # Selenium + Chrome automation for Google search
│   ├── extract_candidate_information.py  # BeautifulSoup parser for LinkedIn profile data
│   └── save_candidates.py            # Saves candidates to timestamped CSV
├── scraped_data/             # Output folder (gitignored — contains personal data)
├── requirements.txt
├── lessons_learned.md        # What we learned building this
└── README.md
```

## Requirements

- Python 3.10+
- Google Chrome installed
- ChromeDriver matching your Chrome version — install via Homebrew:
  ```bash
  brew install --cask chromedriver
  ```
  Verify versions match: `chromedriver --version` and `Google Chrome --version`

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

Before running, set your Chrome binary path in `src/scrape_google.py`:

```python
chrome_options.binary_location = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

And your ChromeDriver path:

```python
driver = webdriver.Chrome(service=Service("/opt/homebrew/bin/chromedriver"), ...)
```

## Running

### Round 1 — broad national search

Edit the search queries in `main_linkedin.py`, then run:

```bash
python main_linkedin.py
```

This scrapes up to 1,200 profiles (12 queries × 10 pages × 10 results).
Output: `scraped_data/candidates_YYYYMMDD-HHMMSS.csv`

Then filter:

```bash
python filter_candidates.py
```

Output: `scraped_data/candidates_filtered.xlsx` (2 sheets: GOOD_FIT, MAYBE)

### Round 2 — regional deep-dive (recommended)

Edit queries and region list in `run_round2.py`, then run:

```bash
python run_round2.py
```

This does everything in one step: scrape → dedup against Round 1 → filter → export Excel.
Output: `scraped_data/candidates_r2_filtered.xlsx`

## Customising the search queries

Queries follow the Google X-Ray format:

```
site:linkedin.com/in LinkedIn "<role>" "<background>" (<region>) (<language>)
```

Example:
```python
'site:linkedin.com/in LinkedIn "Einkauf" "Maschinenbau" ("Berlin" OR "Hamburg") ("Deutsch" OR "German C1")'
```

- Add your target role, technical background, and language as quoted phrases
- Use `OR` groups for synonyms and regions
- More terms = fewer but more precise results

## CAPTCHA handling

Google will occasionally show a CAPTCHA. The script detects this automatically, pauses, and asks you to solve it manually in the open browser window — then press Enter to continue.

## Filtering logic

Candidates are classified based on their LinkedIn **headline** (current job title):

| Classification | Criteria |
|---|---|
| **GOOD_FIT** | Procurement title (Einkäufer, Buyer, Strategischer Einkauf…) + technical background signal, no senior/junior exclusion flags |
| **MAYBE** | One signal only, or senior-leaning title (Manager, Senior…) |
| **EXCLUDE** | Leiter/Head of/Director, Intern/Student/Azubi, Consultant/Freelance, no procurement signal |

Edit `HARD_EXCLUDE_HEADLINE`, `PROCUREMENT_KW`, and `TECHNICAL_KW` in `filter_candidates.py` to adjust.

## Notes

- The scraper uses random delays (4–10 s per page) and disables WebDriver detection signals to reduce blocking
- All output CSVs and Excel files are gitignored — they may contain personal data
- Google's HTML structure changes occasionally; if extraction stops working, check CSS selectors in `src/extract_candidate_information.py`
- See `lessons_learned.md` for detailed notes on what worked and what didn't
