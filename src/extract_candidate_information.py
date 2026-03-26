import re
import urllib.parse


def extract_candidate_information(soup, query: str) -> list[dict]:
    """
    Extract LinkedIn candidate data from a Google search results page.

    Google shows LinkedIn profiles with titles like:
    "Name – Headline bei Firma | LinkedIn"

    Parameters
    ----------
    soup : BeautifulSoup
        Parsed Google search results page.
    query : str
        The search query (stored in output for traceability).

    Returns
    -------
    list[dict]
        Keys: name, headline, company, location, linkedin_url, search_query
    """
    results = []
    seen = set()

    for h3 in soup.select("h3.LC20lb"):
        # --- URL from parent anchor ---
        a_tag = h3.find_parent("a")
        if not a_tag:
            continue
        linkedin_url = _normalize_linkedin_url(a_tag.get("href", ""))
        if not linkedin_url or linkedin_url in seen:
            continue
        seen.add(linkedin_url)

        # --- Name + Headline from h3 title ---
        title = re.sub(r"\s*\|\s*LinkedIn\s*$", "", h3.get_text(strip=True), flags=re.IGNORECASE)
        parts = re.split(r"\s[–-]\s", title, maxsplit=1)
        name = parts[0].strip() if parts else ""
        headline = parts[1].strip() if len(parts) > 1 else ""

        # --- Structured data from YrbPuc (location · current_title · company) ---
        location = ""
        company = ""
        current_title = ""
        container = h3
        for _ in range(7):
            container = container.parent
        yrbpuc = container.select_one("div.YrbPuc")
        if yrbpuc:
            spans = [s.get_text(strip=True) for s in yrbpuc.find_all("span") if s.get_text(strip=True) != "·"]
            if len(spans) >= 1:
                location = spans[0]
            if len(spans) >= 2:
                current_title = spans[1]
            if len(spans) >= 3:
                company = spans[2]
            # Use current_title if headline is truncated
            if current_title and headline.endswith("..."):
                headline = current_title

        # --- Extra text from VwiC3b snippet ---
        extra = ""
        vwic3b = container.select_one("div.VwiC3b")
        if vwic3b:
            extra = vwic3b.get_text(strip=True)[:200]

        results.append({
            "name": name,
            "headline": headline,
            "company": company,
            "location": location,
            "extra": extra,
            "linkedin_url": linkedin_url,
            "search_query": query,
        })

    return results


def _normalize_linkedin_url(raw_href: str) -> str:
    """Extract and normalize a LinkedIn profile URL from any href format."""
    # Handle Google redirect: /url?q=https://de.linkedin.com/in/...
    q_match = re.search(r"[?&]q=(https?://[\w-]+\.linkedin\.com/in/[^&]+)", raw_href)
    if q_match:
        raw_href = urllib.parse.unquote(q_match.group(1))

    match = re.search(r"(https?://[\w-]+\.linkedin\.com/in/[^/?#\s]+)", raw_href)
    if match:
        return re.sub(r"https?://[\w-]+\.linkedin\.com", "https://www.linkedin.com", match.group(1))
    return ""
