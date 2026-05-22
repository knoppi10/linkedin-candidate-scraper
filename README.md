# LinkedIn Candidate Scraper

Candidate sourcing via **Google X-Ray search** (`site:linkedin.com/in ...`) — no LinkedIn login required. Extracts name, headline, company, location, and profile snippet from Google's result pages, then classifies candidates per role into a colour-coded Excel shortlist.

Built around a per-role pipeline: each role lives in its own `run_<role>.py` file with its own queries, filter rules, and signal weighting.

## How it works

1. **Scrape** — runs a list of Google X-Ray queries via Selenium, paginates each query, and parses every result block.
2. **Save** — full raw scrape goes to a timestamped CSV under `scraped_data/<role>/`.
3. **Filter** — every profile is classified `GOOD_FIT` / `MAYBE` / `EXCLUDE` against role-specific rules (hard-exclude headlines, must-have role keywords, region, language, etc.).
4. **Export** — colour-coded Excel with `GOOD_FIT` and `MAYBE` sheets, sorted by signal strength.

## Project structure

```
.
├── run_account_executive.py        # AE pipeline (Berlin, B2B SaaS, German required)
├── run_senior_ml_engineer.py       # Senior ML Engineer pipeline
├── run_senior_product_manager.py   # Senior Product Manager pipeline
├── main_linkedin.py                # legacy: round-1 broad national scrape
├── run_round2.py                   # legacy: round-2 regional deep-dive
├── filter_candidates.py            # legacy: standalone filter for round-1 CSV
├── src/
│   ├── scrape_google.py                  # Selenium + Chrome driver, pagination, CAPTCHA pause
│   ├── extract_candidate_information.py  # BeautifulSoup parser for Google result blocks
│   └── save_candidates.py                # writes timestamped CSV
├── scraped_data/                   # output (gitignored — may contain personal data)
├── requirements.txt
├── lessons_learned.md
└── README.md
```

## Requirements

- Python 3.10+
- Google Chrome
- ChromeDriver matching your Chrome version (`brew install --cask chromedriver`)

Check the versions match: `chromedriver --version` and `Google Chrome --version`.

## Setup

```bash
pip install -r requirements.txt
```

Chrome and ChromeDriver are auto-detected. On macOS the scraper looks for Chrome in `/Applications/` and resolves `chromedriver` via `PATH` (Homebrew's default location works). To override, set environment variables:

```bash
export CHROME_BINARY="/path/to/Google Chrome"
export CHROMEDRIVER_PATH="/path/to/chromedriver"
```

## Running a role pipeline

Each `run_<role>.py` is self-contained — it scrapes, dedupes against prior raw CSVs in its `scraped_data/<role>/` folder, filters, and writes the Excel.

```bash
python run_account_executive.py
python run_senior_ml_engineer.py
python run_senior_product_manager.py
```

Outputs:
- Raw scrape: `scraped_data/<role>/candidates_<tag>_<timestamp>.csv`
- Filtered shortlist: `scraped_data/<role>/candidates_<tag>_filtered.xlsx`

To skip already-contacted candidates, drop their LinkedIn URLs into `scraped_data/candidates_contacted.csv` (column header: `linkedin_url`). The pipelines read it automatically.

## Adding a new role

Copy one of the existing `run_<role>.py` files and edit:

1. `ROLE_TAG` and `ROLE_DIR` at the top (filename prefix + subfolder under `scraped_data/`).
2. `SEARCH_QUERIES` — the Google X-Ray queries. Format:
   ```
   site:linkedin.com/in LinkedIn "<role>" "<background>" {region_or} {language_or}
   ```
3. The keyword lists in the "FILTER HELPERS" section:
   - `HARD_EXCLUDE_HEADLINE` — titles that disqualify (too senior, founders, students, wrong role).
   - Role-specific must-have keywords (`AE_HEADLINE_KW`, etc.).
   - Region keywords, language keywords, signal keywords (universities, target companies, etc.).
4. `classify()` — adjust the decision tree if needed.
5. `SIGNAL_COLORS` and `row_color()` — Excel colour coding.

## Google query tips

- `site:linkedin.com/in` restricts to public profile pages.
- `"LinkedIn"` forces Google to surface profile-style results (vs. articles, posts).
- Quoted phrases must appear verbatim; unquoted words are interpreted loosely.
- `OR` groups inside parentheses act as alternatives: `("Berlin" OR "München")`.
- More terms → fewer but more precise results. 10 queries × 10 pages × 10 results ≈ 1,000 raw profiles per run.

To force a German-language signal into the snippet (rather than guessing later), include language terms in the query itself:

```python
german_lang = '("Muttersprache" OR "fließend" OR "verhandlungssicher" OR "Deutsch")'
```

Google then only returns pages where one of those terms appears and highlights it in the snippet.

## CAPTCHA handling

Google occasionally shows a CAPTCHA. The scraper detects this, pauses, and asks you to solve it manually in the open browser — then press Enter to continue.

## Checkpointing

`scrape_google.py` checkpoints progress per role tag, so if a run crashes (CAPTCHA, network, manual interrupt) you can re-run and it resumes where it stopped. Checkpoints are cleared automatically on successful completion.

## Privacy

`scraped_data/` is gitignored. CSVs and Excel files contain personal data (names, profile URLs, current employers) — never commit them.

## Notes

- The scraper uses random delays (4–10 s per page) and removes obvious WebDriver fingerprints to reduce blocking.
- Google's HTML structure changes occasionally; if extraction stops working, check the selectors in [src/extract_candidate_information.py](src/extract_candidate_information.py).
- The legacy round-1 / round-2 scripts (`main_linkedin.py`, `run_round2.py`, `filter_candidates.py`) predate the per-role architecture and stay for reference. `filter_candidates.py` auto-discovers the most recent `candidates_*.csv` under `scraped_data/` (or accepts a path as CLI argument). For new work, copy a `run_<role>.py` instead.
- See [lessons_learned.md](lessons_learned.md) for build notes.
