import src.scrape_google as scrape
import src.save_candidates as save


if __name__ == "__main__":
    lang = '("Deutsch" OR "German C1" OR "German C2")'

    search_queries = [
        # Einkauf + Maschinenbau
        f'site:linkedin.com/in LinkedIn "Einkauf" "Maschinenbau" {lang}',
        f'site:linkedin.com/in LinkedIn "Einkauf" "Schwerpunkt Maschinenbau" {lang}',
        # Beschaffung + Maschinenbau
        f'site:linkedin.com/in LinkedIn "Beschaffung" "Maschinenbau" {lang}',
        f'site:linkedin.com/in LinkedIn "Strategische Beschaffung" "Maschinenbau" {lang}',
        # Procurement + Engineering
        f'site:linkedin.com/in LinkedIn "Procurement" "Maschinenbau" {lang}',
        f'site:linkedin.com/in LinkedIn "Procurement" "Industrial Engineering" {lang}',
        # Einkauf + Wirtschaftsingenieurswesen
        f'site:linkedin.com/in LinkedIn "Einkauf" "Wirtschaftsingenieurswesen" {lang}',
        f'site:linkedin.com/in LinkedIn "Beschaffung" "Wirtschaftsingenieurswesen" {lang}',
        # Einkauf + Elektrotechnik
        f'site:linkedin.com/in LinkedIn "Einkauf" "Elektrotechnik" {lang}',
        f'site:linkedin.com/in LinkedIn "Beschaffung" "Elektrotechnik" {lang}',
        # Einkauf + Physik
        f'site:linkedin.com/in LinkedIn "Einkauf" "Physik" {lang}',
        f'site:linkedin.com/in LinkedIn "Beschaffung" "Physik" {lang}',
    ]

    # Scrape up to 10 Google result pages per query (= up to 100 results per query)
    candidate_information = scrape.scrape_google(search_queries, max_pages=10)

    # Export results to CSV in scraped_data/
    save.save_candidates(candidate_information)
