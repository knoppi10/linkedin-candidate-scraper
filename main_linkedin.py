import src.scrape_google as scrape
import src.save_candidates as save


if __name__ == "__main__":
    location = '("Berlin, Deutschland" OR "Berlin, Berlin, Deutschland" OR "Berlin, Germany" OR "Berlin Area, Germany" OR "Greater Berlin Area")'

    search_queries = [
        # 1) B2B SaaS Enterprise Product Management
        f'site:linkedin.com/in LinkedIn "Product Manager" "B2B SaaS" "Enterprise" {location}',
        f'site:linkedin.com/in LinkedIn "Product Manager" "B2B SaaS" "Enterprise Software" "Deutsch" {location}',
        # 2) Agentic Workflows / AI Products
        f'site:linkedin.com/in LinkedIn "Product Manager" ("Agentic" OR "AI Agents" OR "LLM") "AI" {location}',
        f'site:linkedin.com/in LinkedIn "Product Manager" ("AI-Produkte" OR "KI-Produkte" OR "Agentic Workflows") {location}',
        # 3) Founding Product Manager / Startup Ecosystem Berlin
        f'site:linkedin.com/in LinkedIn "Founding Product Manager" ("Startup" OR "Early Stage") {location}',
        f'site:linkedin.com/in LinkedIn ("Founding Product Manager" OR "Erster Product Manager") "Startup" {location}',
        # 4) Agile / Tech Product Management
        f'site:linkedin.com/in LinkedIn "Product Manager" "Agile" ("Tech" OR "Software") {location}',
        f'site:linkedin.com/in LinkedIn "Product Manager" "Agile" ("Tech-Produkt" OR "Softwareprodukt") "Deutsch" {location}',
        # 5) 2-3 Years Product Management Experience
        f'site:linkedin.com/in LinkedIn "Product Manager" ("2 years" OR "3 years") "SaaS" {location}',
        f'site:linkedin.com/in LinkedIn "Product Manager" ("2 Jahre" OR "3 Jahre") "Produktmanagement" {location}',
    ]

    # Scrape up to 10 Google result pages per query (= up to 100 results per query)
    candidate_information = scrape.scrape_google(search_queries, max_pages=10)

    # Export results to CSV in scraped_data/
    save.save_candidates(candidate_information)
