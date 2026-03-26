# Lessons Learned — LinkedIn Candidate Scraper

Dokumentation der wichtigsten Erkenntnisse aus dem Aufbau dieses Projekts.
Ziel war es, 50+ LinkedIn-Kandidaten für eine Operations-Manager-Stelle (Startup, technischer Hintergrund + Einkauf) datengetrieben zu finden.
Endergebnis: 52 relevante Kandidaten aus ~900 gescrapten Profilen.

---

## 1. Technisches Setup

### ChromeDriver muss exakt zur Chrome-Version passen
- Fehler: ChromeDriver 142 mit Chrome 146 → sofortiger Absturz
- Fix: `brew install --cask chromedriver` installiert automatisch die passende Version
- Merke: vor jedem Lauf `chromedriver --version` vs `Google Chrome --version` prüfen

### Chrome-Pfad muss explizit gesetzt werden
- Chrome lag auf dem Desktop (`~/Desktop/Google Chrome.app`), nicht in `/Applications`
- Selenium findet Chrome nur via `chrome_options.binary_location = "<absoluter Pfad>"`
- Merke: bei ungewöhnlichem Installations-Pfad immer explizit angeben

### undetected-chromedriver funktioniert nicht auf Apple Silicon (M1/M2)
- Paket lädt automatisch eine x64-Binary herunter → `bad CPU type` Fehler auf ARM
- Fix: Normales Selenium + manuelles Anti-Detection via CDP-Befehl reicht aus:
  ```python
  driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
      "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
  })
  ```

### Google ändert HTML-Struktur — selectors müssen regelmäßig geprüft werden
- `div.g` (klassischer Google-Result-Container) wird von Google nicht mehr konsistent gesetzt
- Stabiler Selektor: `h3.LC20lb` (Ergebnis-Titel) → 7 Ebenen `.parent` nach oben → Container
- Strukturierte Daten stecken in `div.YrbPuc` (Location · Titel · Firma als einzelne `<span>`-Elemente)
- Zusatztext steht in `div.VwiC3b`

### Regionale Subdomains abfangen
- Google liefert LinkedIn-URLs mit Länder-Subdomain: `de.linkedin.com/in/...`
- Regex muss `[\w-]+\.linkedin\.com` statt `www\.linkedin\.com` matchen
- Danach immer auf `https://www.linkedin.com` normalisieren (für saubere Deduplication)

---

## 2. Suchstrategie (Google X-Ray)

### Keyword "LinkedIn" zur Query hinzufügen
- Ohne "LinkedIn" als Pflichtbegriff schleichen sich andere Seiten in die Ergebnisse
- Format: `site:linkedin.com/in LinkedIn "Einkauf" "Maschinenbau" ...`

### Phrases in Anführungszeichen für präzisere Treffer
- `"Strategischer Einkäufer"` findet nur Profile mit genau diesem Begriff
- Ohne Anführungszeichen matcht Google auch entfernt verwandte Inhalte

### Sprachfilter als OR-Gruppe
- `("Deutsch" OR "German C1" OR "German C2")` filtert zuverlässig nach deutschsprachigen Profilen
- Bei regionalen Queries (Berlin, Hamburg, Sachsen...) kann der Sprachfilter weggelassen werden — Ort impliziert Sprache

### Regionaler Filter erhöht geografische Präzision erheblich
- Round 1 (deutschlandweit): 0 Berlin-Kandidaten in GOOD_FIT
- Round 2 (mit `("Berlin" OR "Brandenburg" OR ...)` in jeder Query): signifikant mehr regionale Treffer
- Merke: für geographischen Fokus immer eine dedizierte zweite Runde einplanen

### Branchen-Diversifikation bringt neue Kandidaten
- Über die Kern-Suche (Maschinenbau + Einkauf) hinaus relevante Verticals:
  - Automotive (VW Zwickau, BMW Leipzig, Porsche Leipzig in Sachsen)
  - Luft- und Raumfahrt (Airbus Hamburg, ILR Berlin)
  - Medizintechnik (Berlin, Hamburg)
  - Lieferantenmanagement als eigenständiger Suchbegriff
  - Verfahrenstechnik / Chemie (Hamburg, Sachsen)

### Spezifische Titel direkt suchen
- Queries wie `"Strategischer Einkäufer"`, `"Projekteinkäufer"`, `"Einkaufsreferent"` liefern präzise Mid-Level-Profile
- Besser als allgemeines "Einkauf" wenn man einen bestimmten Senioritätslevel anpeilt

### max_pages=10 lohnt sich
- 10 Seiten (= 100 Ergebnisse) statt 5 verdoppelt den Output ohne proportional mehr Zeit zu kosten
- Ab Seite 8-10 nimmt die Qualität leicht ab, aber der Aufwand ist gering

---

## 3. Datenqualität & Filterung

### Headline ist das primäre Filtersignal — nicht das Extra-Feld
- Das `extra`-Feld enthält den gesamten Profil-Text inkl. historischer Jobs → viele False Positives
- Wenn "Einkauf" nur in `extra` auftaucht: nur werten wenn `extra` damit *beginnt* (= aktuelle Stelle)
- Primärfilter immer auf `headline` (= aktuelle LinkedIn-Position)

### Hard-Exclude-Liste spart viel manuelle Arbeit
- Zuverlässige Ausschluss-Signale im Titel: `Leiter`, `Head of`, `Director`, `VP`, `Intern`, `Azubi`, `Werkstudent`, `Berater`, `Selbstständig`, `Inhaber`, `Professor`
- Diese Gruppe macht ~75% aller Profile aus und kann sicher automatisch ausgeschlossen werden

### Typische Fehlkandidaten (aus manuellem Review)
- **Zu jung:** Berufsschul-Abschluss ohne Hochschulstudium → kein Startup-Niveau
- **Zu alt/senior:** Leiter, Head of → wollen kein IC-Rolle mehr
- **Zu lange bei einem Unternehmen:** 12+ Jahre selber Arbeitgeber → Wechselbereitschaft zum Startup fraglich
- **Fehlendes direktes Einkauf-Involvement:** technischer Hintergrund vorhanden, aber Einkauf nur tangential (z.B. Projektleiter der auch mal mit Lieferanten spricht)

### Trefferquote realistisch einschätzen
- Von ~900 gescrapten Profilen blieben nach manuellem Review 52 übrig ≈ 6%
- Automatischer Filter (GOOD_FIT + MAYBE) wählt ~25% aus → manuelle Nachbearbeitung immer nötig
- Automatisierung spart trotzdem ~75% des Review-Aufwands

---

## 4. Prozess & Architektur

### URL-Discovery und Enrichment in einem Schritt zusammenziehen
- Ursprünglicher Plan: erst URLs sammeln, dann einzeln Profile enrichen (813 separate Requests)
- Bessere Lösung: Direkt aus den Google-Suchergebnissen extrahieren (Name, Headline, Firma, Ort, Extra)
- Spart hunderte Google-Requests und ist deutlich schneller

### Zwei-Runden-Ansatz für bessere Coverage
- Round 1: Breite nationale Suche → guter Überblick, deckt weniger städtische Regionen auf
- Round 2: Gezielter regionaler Deep-Dive → füllt geografische Lücken
- Deduplication zwischen den Runden (via URL-Set) verhindert doppelten Aufwand

### CAPTCHA-Handling einplanen
- Google triggert CAPTCHAs bei automatisierten Suchanfragen
- Lösung: Script pausiert, User löst CAPTCHA manuell im geöffneten Browser, dann Enter → weiter
- Anti-Detection-Maßnahmen (kein headless-Mode, realer User-Agent, Zufalls-Delays) reduzieren Häufigkeit

### Excel mit Farb-Coding spart Zeit bei manuellem Review
- Zeilen farbig markieren nach Region (grün = Berlin, blau = Hamburg, gelb = Ost/Nord)
- Ermöglicht schnelles visuelles Filtern nach geografischer Präferenz

---

## 5. Was beim nächsten Mal anders machen

- **Round 2 von Anfang an einplanen** — regionale Queries gehören zur initialen Strategie
- **Berlin-spezifische Queries von Anfang an** — Stadt ist groß genug für eigene Abfragen
- **Threshold für manuellen Review festlegen** — z.B. nur GOOD_FIT reviewen, MAYBE nur bei Bedarf
- **Kandidaten-Datenbank statt CSV** — bei mehreren Runden wird Dedup und Tracking komplexer; eine SQLite-Datenbank wäre robuster als CSV-Vergleich
