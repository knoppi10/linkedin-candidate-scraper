#!/usr/bin/env python3
"""
Senior Product Manager pipeline — Berlin:
  1. Scrape Google (PM + B2B SaaS / AI / Tier-1 Uni / Tier-1 Tech)
  2. Save full CSV (prefix: candidates_spm_*)
  3. Filter → GOOD_FIT / MAYBE (German speaker as indicator)
  4. Export Excel with colour-coded signals

Run with:
    python run_senior_product_manager.py
"""

ROLE_TAG = 'spm'                       # short prefix for filenames
ROLE_DIR = 'senior_product_manager'    # human-readable subfolder under scraped_data/

import csv
import glob
import os
import re
from pathlib import Path

import src.scrape_google as scrape
import src.save_candidates as save


# ─── SEARCH QUERIES ───────────────────────────────────────────────────────────

location = '("Berlin, Deutschland" OR "Berlin, Berlin, Deutschland" OR "Berlin, Germany" OR "Berlin Area, Germany" OR "Greater Berlin Area")'

# Tier-1 universities — top ~30 (DACH, EU, US business + tech)
tier1_uni = (
    '('
    # DACH
    '"TUM" OR "Technische Universität München" OR "LMU" OR "RWTH Aachen" OR "KIT" OR '
    '"Universität Mannheim" OR "WHU" OR "ESMT Berlin" OR "HHL Leipzig" OR '
    '"Frankfurt School" OR "Hertie School" OR "Humboldt-Universität" OR '
    '"Freie Universität Berlin" OR "TU Berlin" OR "Hasso Plattner Institute" OR '
    '"Bucerius" OR "WU Wien" OR '
    # Switzerland
    '"HSG" OR "St. Gallen" OR "ETH Zürich" OR "ETH Zurich" OR "EPFL" OR '
    # UK
    '"Oxford" OR "Cambridge" OR "LSE" OR "London School of Economics" OR '
    '"Imperial College" OR "UCL" OR "Warwick" OR '
    # France
    '"HEC Paris" OR "INSEAD" OR "ESSEC" OR "ESCP" OR '
    # Italy / Spain / Nordics
    '"Bocconi" OR "IE Business School" OR "IESE" OR '
    '"Copenhagen Business School" OR "Stockholm School of Economics" OR '
    # US
    '"Stanford" OR "Harvard" OR "MIT" OR "Wharton"'
    ')'
)

# Small Seed / Series A Berlin startups (~10–80 employees, mostly <50).
# Strictly the realistic poaching pool — no Big Tech, no large scaleups.
small_startups = (
    '('
    # Berlin small B2B SaaS / AI (Seed / Series A, <~80 employees)
    '"Black Forest Labs" OR "deepset" OR "Langdock" OR "Levity" OR '
    '"Brainbase" OR "Twin AI" OR "Spread AI" OR "Sereact" OR "Voize" OR '
    '"Delphai" OR "Kertos" OR "Quantpi" OR "Bunch" OR "Cycle" OR '
    '"Klar" OR "Nyonic" OR "Jina AI" OR "Merantix" OR '
    # Berlin procurement / supply-chain (Alpas-adjacent)
    '"Tacto" OR "Scoutbee" OR '
    # Berlin Seed/Series-A scaleups still close to <100 MA
    '"HiveMQ" OR "Y42" OR "Pitch" OR "Quantilope" OR "Workpath"'
    ')'
)

# 8 focused queries — Berlin-only, mostly English with one German query.
# Targets small Seed/Series-A startups (<~50 MA). Big Tech / large scaleup
# queries removed entirely — those PMs rarely move to a Seed startup.
SEARCH_QUERIES = [
    # 1. PM at small Berlin Seed/Series-A startup
    f'site:linkedin.com/in LinkedIn "Product Manager" {small_startups} {location}',
    # 2. PM with explicit B2B SaaS focus at a small Berlin startup
    f'site:linkedin.com/in LinkedIn "Product Manager" "B2B SaaS" {small_startups} {location}',
    # 3. Product Owner at a small Berlin startup — developable into PM at Alpas
    f'site:linkedin.com/in LinkedIn "Product Owner" {small_startups} {location}',
    # 4. Junior / Associate / Founding PM at any Berlin startup (developable)
    f'site:linkedin.com/in LinkedIn ("Associate Product Manager" OR "Junior Product Manager" OR "Founding Product Manager") {location}',
    # 5. PM at tier-1 university (Berlin alumni — broad alumni net)
    f'site:linkedin.com/in LinkedIn "Product Manager" {tier1_uni} {location}',
    # 6. PM with B2B SaaS background at tier-1 university (Berlin)
    f'site:linkedin.com/in LinkedIn "Product Manager" "B2B SaaS" {tier1_uni} {location}',
    # 7. German-language PM at a small startup — directly targets German speakers
    f'site:linkedin.com/in LinkedIn "Produktmanager" "B2B SaaS" {location}',
    # 8. German Product Owner — Produktinhaber/Produkt Owner in Berlin
    f'site:linkedin.com/in LinkedIn ("Produktinhaber" OR "Produkt Owner" OR "Product Owner") "B2B SaaS" {location}',
]


# ─── FILTER HELPERS ───────────────────────────────────────────────────────────

def norm(text):
    if not text:
        return ""
    t = text.lower().replace('&amp;', '&').replace('ß', 'ss')
    return re.sub(r'\s+', ' ', t).strip()


def has(text, patterns):
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


# Exclude too-senior, too-junior, and non-PM roles
HARD_EXCLUDE_HEADLINE = [
    r'\bvp\b', r'\bvice president\b',
    r'\bcpo\b', r'\bcto\b', r'\bceo\b', r'\bcoo\b', r'\bcfo\b', r'\bchief\b',
    r'\bdirector\b', r'\bhead of\b',
    r'\bgeschäftsführer', r'\bgeschäftsleitung\b', r'\bgeschäftsinhaber\b',
    r'\bgründer\b', r'\bfounder\b', r'\bco.founder\b',
    r'\bprofessor\b', r'\bdozent\b', r'\bdozentin\b',
    r'\bstudent\b', r'\bstudentin\b',
    r'\bpraktikant\b', r'\bpraktikantin\b',
    r'\bazubi\b', r'\bwerkstudent\b', r'\bwerkstudentin\b',
    r'\bintern\b', r'\binternship\b',
    r'\binterim\b', r'\binterims\b',
    r'\bberater\b', r'\bberaterin\b', r'\bconsultant\b',
    r'\bself.employed\b', r'\bfreelance\b', r'\bfreelancer\b', r'\bselbstständig\b',
    r'\binhaber\b',
    # Non-product roles
    r'\bsoftware engineer\b', r'\bbackend\b', r'\bfrontend\b', r'\bfull.stack\b',
    r'\bdesigner\b', r'\bux designer\b', r'\bui designer\b',
    r'\bmarketing manager\b', r'\bsales manager\b', r'\baccount manager\b',
    r'\bdata scientist\b', r'\bdata engineer\b', r'\brecruiter\b',
    r'\bproject manager\b', r'\bprojektmanager\b',
    r'\bprogram manager\b',
    r'\bproduct marketing\b',
]

# Product Management role signals (must be in headline)
PM_HEADLINE_KW = [
    r'\bproduct manager\b', r'\bproduktmanager\b', r'\bproduktmanagerin\b',
    r'\bproduct owner\b', r'\bproduct lead\b',
    r'\bsenior product manager\b', r'\bjunior product manager\b',
    r'\bassociate product manager\b', r'\bapm\b',
    r'\btechnical product manager\b', r'\btpm\b',
    r'\bai product manager\b', r'\bgrowth product manager\b',
    r'\bfounding product manager\b',
    r'\bproduct management\b', r'\bproduktmanagement\b',
]

# Must-have #1: B2B SaaS / Enterprise
B2B_SAAS_KW = [
    r'\bb2b\s*saas\b', r'\bsaas\b', r'\benterprise software\b',
    r'\benterprise saas\b', r'\benterprise\b',
    r'\bb2b\b',
]

# Must-have #2: AI / Agentic / LLM
AI_KW = [
    r'\bai\b', r'\bartificial intelligence\b',
    r'\bki-produkte\b', r'\bki produkte\b', r'\bkünstliche intelligenz\b',
    r'\bllm\b', r'\bllms\b', r'\blarge language model',
    r'\bagentic\b', r'\bai agents?\b', r'\bki.agents?\b',
    r'\bgenai\b', r'\bgenerative ai\b', r'\bgenerative ki\b',
    r'\bmachine learning\b', r'\bml\b', r'\bdeep learning\b',
    r'\bprompt engineering\b',
]

# Tier-1 universities (top ~30) — DACH/EU/US business + tech
TIER1_UNI_KW = [
    # DACH
    r'\btum\b', r'\btechnische universität münchen\b', r'\btechnical university of munich\b',
    r'\blmu\b', r'\bludwig.maximilians.universität\b',
    r'\brwth aachen\b', r'\bkarlsruher? institut\b', r'\bkit\b',
    r'\buniversität mannheim\b', r'\bwhu\b', r'\botto beisheim\b',
    r'\besmt berlin\b', r'\bhhl leipzig\b',
    r'\bfrankfurt school\b', r'\bhertie school\b',
    r'\bhumboldt.universität\b', r'\bhu berlin\b',
    r'\bfreie universität berlin\b', r'\bfu berlin\b',
    r'\btu berlin\b', r'\btechnische universität berlin\b',
    r'\bhasso plattner\b', r'\bhpi\b',
    r'\bbucerius\b', r'\bwu wien\b', r'\bwirtschaftsuniversität wien\b',
    # Switzerland
    r'\bhsg\b', r'\buniversity of st\.? gallen\b', r'\buniversität st\.? gallen\b',
    r'\beth zürich\b', r'\beth zurich\b', r'\bepfl\b',
    # UK
    r'\boxford\b', r'\bcambridge\b',
    r'\blse\b', r'\blondon school of economics\b',
    r'\bimperial college\b', r'\bucl\b', r'\buniversity college london\b',
    r'\bwarwick\b',
    # France
    r'\bhec paris\b', r'\binsead\b', r'\bessec\b', r'\bescp\b',
    # IT/ES/Nordics
    r'\bbocconi\b', r'\bie business school\b', r'\biese\b',
    r'\bcopenhagen business school\b', r'\bstockholm school of economics\b',
    # US
    r'\bstanford\b', r'\bharvard\b', r'\bmit\b', r'\bwharton\b',
]

# Small Seed / Series A startups (mirror of `small_startups` in queries) —
# realistic poaching pool, ~10–80 employees, mostly <50.
SMALL_STARTUP_KW = [
    # Berlin small B2B SaaS / AI
    r'\bblack forest labs\b', r'\bdeepset\b', r'\blangdock\b', r'\blevity\b',
    r'\bbrainbase\b', r'\btwin\s*ai\b', r'\bspread\s*ai\b', r'\bsereact\b',
    r'\bvoize\b', r'\bdelphai\b', r'\bkertos\b', r'\bquantpi\b',
    r'\bbunch\b', r'\bcycle\b', r'\bklar\b', r'\bnyonic\b',
    r'\bjina\s*ai\b', r'\bmerantix\b',
    # Berlin procurement / supply-chain (Alpas-adjacent)
    r'\btacto\b', r'\bscoutbee\b',
    # Berlin Seed / Series-A still close to <100 MA
    r'\bhivemq\b', r'\by42\b', r'\bpitch\b', r'\bquantilope\b', r'\bworkpath\b',
]

# Companies we explicitly DON'T credit — too large to be a realistic poaching
# pool for a Seed/Series-A Berlin company. Flagged as `Too-Large` (sorted to
# the bottom, not hard-excluded — but never counts as a quality signal).
TOO_LARGE_KW = [
    # Big Tech / global enterprise
    r'\bsap\b', r'\bsalesforce\b', r'\bmicrosoft\b', r'\bgoogle\b', r'\bamazon\b',
    r'\boracle\b', r'\bibm\b', r'\bmeta\b', r'\bapple\b', r'\badobe\b',
    # Large Berlin scaleups (>~200 MA) — too big for our poaching profile
    r'\bcelonis\b', r'\bpersonio\b', r'\bcontentful\b', r'\bzalando\b',
    r'\bdelivery hero\b', r'\bn26\b', r'\btrade republic\b', r'\bsolaris(bank)?\b',
    r'\braisin\b', r'\bbillie\b', r'\bmambu\b',
    r'\badjust\b', r'\bforto\b', r'\bsennder\b', r'\bchoco\b',
    r'\bstaffbase\b', r'\bamboss\b', r'\bxentral\b', r'\bdealfront\b',
    # Large EU AI / scaleups
    r'\bdeepl\b', r'\baleph alpha\b', r'\bhelsing\b', r'\bmistral\b',
    r'\bparloa\b', r'\bcohere\b', r'\bhugging\s*face\b', r'\bsynthesia\b',
]

# Nice-to-have: Procurement / Supply Chain
PROCUREMENT_KW = [
    r'\bprocurement\b', r'\bsupply chain\b', r'\beinkauf\b',
    r'\bsourcing\b', r'\bbeschaffung\b',
]

# DACH-region universities — strong proxy for German speaker
DACH_UNI_KW = [
    r'\btum\b', r'\btechnische universität münchen\b',
    r'\blmu\b', r'\bludwig.maximilians\b',
    r'\brwth aachen\b', r'\bkit\b', r'\bkarlsruher? institut\b',
    r'\buniversität mannheim\b', r'\bwhu\b',
    r'\besmt berlin\b', r'\bhhl leipzig\b',
    r'\bfrankfurt school\b', r'\bhertie school\b',
    r'\bhumboldt.universität\b', r'\bfreie universität berlin\b',
    r'\btu berlin\b', r'\btechnische universität berlin\b',
    r'\bhasso plattner\b', r'\bbucerius\b',
    r'\bhsg\b', r'\bst\.? gallen\b', r'\beth zürich\b', r'\beth zurich\b',
    r'\bwu wien\b', r'\bwirtschaftsuniversität wien\b',
    r'\buniversität\s+\w+\b', r'\btechnische hochschule\b',
    r'\bhochschule\b',
]

# German-speaker signals — only the ones that actually discriminate
# (LinkedIn UI words like "Follower:innen" appear on every German-locale snippet,
#  so they're useless as a signal).
GERMAN_HEADLINE_KW = [
    r'\bproduktmanager(in)?\b',          # German PM title in headline
    r'\bproduktmanagement\b',
    r'\bproduktinhaber(in)?\b',
]

# German legal forms in the company field — strong signal company is DE/AT
GERMAN_COMPANY_KW = [
    r'\bgmbh\b', r'\bag\b', r'\bse\b', r'\bkg\b', r'\bohg\b',
]

# Hard skills
HARD_SKILLS_KW = [
    r'\bagile\b', r'\bscrum\b', r'\bjira\b', r'\bconfluence\b',
    r'\bprompt engineering\b', r'\bapi\b', r'\bsql\b',
    r'\banalytics\b', r'\bdata literacy\b',
]

# Senior signals — used to derive seniority level
SENIOR_HEADLINE = [
    r'\bsenior\b', r'\bsr\.?\b', r'\bstaff\b', r'\bprincipal\b',
    r'\blead product manager\b', r'\bgroup product manager\b',
    r'\bhead\b',
]

# Junior / Associate / APM signals — these are the "developable" ones
JUNIOR_HEADLINE = [
    r'\bjunior\b', r'\bassociate product manager\b', r'\bapm\b',
    r'\bproduct owner\b',  # often a step before PM
    r'\bproduktmanager.in\b\s+(junior|associate)',
]

BERLIN_KW = [
    r'\bberlin,?\s+(deutschland|germany)\b',
    r'\bgreater berlin\b', r'\bberlin area\b',
    r'\bberlin\b',
]


def classify(row):
    hl  = norm(row.get('headline', '') or '')
    co  = norm(row.get('company',  '') or '')
    loc = norm(row.get('location', '') or '')
    ex  = norm(row.get('extra',    '') or '')

    combined = f"{hl} {co} {ex}"

    # Region
    in_berlin = has(loc, BERLIN_KW)
    region = 'Berlin' if in_berlin else ''

    # 1. Hard exclusions on headline
    if has(hl, HARD_EXCLUDE_HEADLINE):
        return 'EXCLUDE', region, []

    # 2. Must be a Product Manager
    if not has(hl, PM_HEADLINE_KW):
        return 'EXCLUDE', region, []

    # 3. Must be Berlin
    if not in_berlin:
        return 'EXCLUDE', region, []

    # 4. Collect signals — only the ones that actually drive decisions
    has_b2b       = has(combined, B2B_SAAS_KW)
    has_ai        = has(combined, AI_KW)              # informational only
    has_uni       = has(ex, TIER1_UNI_KW) or has(combined, TIER1_UNI_KW)
    has_startup   = has(co, SMALL_STARTUP_KW) or has(ex, SMALL_STARTUP_KW)
    has_too_large = has(co, TOO_LARGE_KW)     or has(ex, TOO_LARGE_KW)
    has_dach_uni  = has(combined, DACH_UNI_KW)

    # German speaker: any one of the discriminating signals
    #   - German PM title in the headline ("Produktmanager(in)")
    #   - studied at a DACH university (TUM, HSG, ETH, ...)
    #   - works at a company with a German/Austrian legal form (GmbH, AG, SE, KG, ...)
    has_german = (
        has(hl, GERMAN_HEADLINE_KW)
        or has_dach_uni
        or has(co, GERMAN_COMPANY_KW)
    )

    is_senior = has(hl, SENIOR_HEADLINE)
    is_junior = has(hl, JUNIOR_HEADLINE)

    signals = []
    if has_german:    signals.append('German')
    if has_b2b:       signals.append('B2B/SaaS')
    if has_uni:       signals.append('Tier1-Uni')
    if has_startup:   signals.append('Small-Startup')
    if has_too_large: signals.append('Too-Large')   # informational — drop in sort
    if has_ai:        signals.append('AI')

    # Seniority level: Junior < Mid < Senior. Mid is the default when no marker.
    # Note: Product Owner is mapped to JUNIOR_HEADLINE → developable into PM at Alpas.
    if is_senior:
        signals.append('Senior')
    elif is_junior:
        signals.append('Junior')
    else:
        signals.append('Mid')

    # Developable: junior/mid (incl. Product Owner) + small startup or tier-1 uni.
    # Big-Tech / large-scaleup background does NOT count as developable here —
    # those PMs rarely move to a Seed/Series-A startup.
    if (has_startup or has_uni) and not is_senior:
        signals.append('Developable')

    # 5. Decision: GOOD_FIT requires PM + Berlin + ≥1 quality signal
    #    (B2B/SaaS, Tier-1 Uni, or Small-Startup).
    #    Too-Large alone is NOT a quality signal — those candidates rarely move.
    #    German speaker is an INDICATOR (highlighted + sorted up), not a gate.
    quality = has_b2b or has_uni or has_startup

    if quality:
        return 'GOOD_FIT', region, signals
    return 'MAYBE', region, signals


# ─── EXCEL EXPORT ─────────────────────────────────────────────────────────────

EXCEL_COLS = ['name', 'headline', 'company', 'location', 'signals', 'extra', 'linkedin_url']
# Color by strongest signal — Developable (junior/mid/PO + small startup) is the bullseye
SIGNAL_COLORS = {
    'Developable':   '81C784',  # strong green — junior/mid/PO at small startup
    'German':        'A5D6A7',  # mint — German-speaking PM
    'Small-Startup': 'C8E6C9',  # light green
    'Tier1-Uni':     'D1C4E9',  # purple
    'AI':            'FFF9C4',  # yellow
    'B2B/SaaS':      'FFE0B2',  # orange
    'Too-Large':     'EEEEEE',  # grey — flagged as too-big company
    '':              'FFFFFF',
}


def row_color(signals):
    for key in ['Developable', 'German', 'Small-Startup', 'Tier1-Uni', 'AI', 'B2B/SaaS']:
        if key in signals:
            return SIGNAL_COLORS[key]
    if 'Too-Large' in signals:
        return SIGNAL_COLORS['Too-Large']
    return 'FFFFFF'


def write_excel(good_fits, maybes, output_path):
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        wb = openpyxl.Workbook()
        for sheet_name, rows in [('GOOD_FIT', good_fits), ('MAYBE', maybes)]:
            ws      = wb.create_sheet(title=sheet_name)
            hdr_clr = '2E4057' if sheet_name == 'GOOD_FIT' else '5C6E7E'
            hfont   = Font(bold=True, color='FFFFFF')
            hfill   = PatternFill('solid', fgColor=hdr_clr)
            for ci, cn in enumerate(EXCEL_COLS, 1):
                c = ws.cell(row=1, column=ci, value=cn)
                c.font = hfont; c.fill = hfill
                c.alignment = Alignment(horizontal='center')
            for ri, row in enumerate(rows, 2):
                signals = row.get('signals', '')
                fill = PatternFill('solid', fgColor=row_color(signals))
                for ci, cn in enumerate(EXCEL_COLS, 1):
                    cell = ws.cell(row=ri, column=ci, value=row.get(cn, ''))
                    cell.fill = fill
            for ci, cn in enumerate(EXCEL_COLS, 1):
                maxw = max((len(str(r.get(cn, ''))) for r in rows), default=len(cn))
                ws.column_dimensions[get_column_letter(ci)].width = min(max(maxw, len(cn)) + 2, 60)
        if 'Sheet' in wb.sheetnames:
            del wb['Sheet']
        wb.save(output_path)
        print(f"Excel gespeichert: {output_path}")
        return True
    except ImportError:
        print("openpyxl nicht gefunden — nur CSV-Output. Installieren mit: pip install openpyxl")
        return False


# ─── MAIN ─────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    BASE = Path('scraped_data')

    # ── 1. Scrape ──────────────────────────────────────────────────────────────
    print(f"\n{'='*64}")
    print(f"SENIOR PRODUCT MANAGER — Berlin — {len(SEARCH_QUERIES)} Queries × max. 10 Seiten")
    print('='*64)
    new_candidates = scrape.scrape_google(SEARCH_QUERIES, max_pages=10, checkpoint_tag=ROLE_TAG)

    # ── 2. Save full CSV of THIS run ──────────────────────────────────────────
    if new_candidates:
        save.save_candidates(new_candidates, prefix=ROLE_TAG, subdir=ROLE_DIR)
    # Scrape finished cleanly (or returned a partial result we now own) → drop checkpoint
    scrape.clear_checkpoint(ROLE_TAG)

    # ── 3. Build the full candidate pool ──────────────────────────────────────
    #     Re-classify EVERY SPM candidate ever scraped (union of role-specific CSVs).
    #     Old PM scrapes (candidates_2*.csv without prefix in the legacy root)
    #     are also pulled in — they were collected with the same Product-Manager queries.
    role_dir = BASE / ROLE_DIR
    role_dir.mkdir(exist_ok=True)
    pool: dict[str, dict] = {}
    raw_csvs = (
        sorted(role_dir.glob(f'candidates_{ROLE_TAG}_2*.csv'))
        + sorted(role_dir.glob('candidates_2*.csv'))            # legacy unprefixed PM scrapes
        + sorted(BASE.glob(f'candidates_{ROLE_TAG}_2*.csv'))
        + sorted(BASE.glob('candidates_2*.csv'))
    )
    for csv_path in raw_csvs:
        with open(csv_path, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                url = (row.get('linkedin_url') or '').strip()
                if url and url not in pool:
                    pool[url] = row
    # Add this run's candidates (overrides nothing since we already loaded the just-saved CSV)
    for row in new_candidates:
        url = (row.get('linkedin_url') or '').strip()
        if url and url not in pool:
            pool[url] = row
    print(f"\nGesamter Kandidaten-Pool (alle Scrapes): {len(pool)} unique URLs")

    # Optional manual dedup: candidates the user has already contacted.
    contacted_path = BASE / 'candidates_contacted.csv'
    contacted = set()
    if contacted_path.exists():
        with open(contacted_path, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                u = (row.get('linkedin_url') or '').strip()
                if u:
                    contacted.add(u)
        print(f"Bereits kontaktiert (übersprungen): {len(contacted)}")

    # ── 4. Filter ──────────────────────────────────────────────────────────────
    good_fits, maybes, excludes, skipped = [], [], [], 0

    for url, row in pool.items():
        if url in contacted:
            skipped += 1
            continue
        fit, region, signals = classify(row)
        row['fit']     = fit
        row['region']  = region
        row['signals'] = ', '.join(signals)
        if fit == 'GOOD_FIT':
            good_fits.append(row)
        elif fit == 'MAYBE':
            maybes.append(row)
        else:
            excludes.append(row)

    # Sort: Too-Large pushed to the bottom; otherwise German + Developable
    # small-startup PMs first, then rest.
    def sort_key(r):
        s = r.get('signals', '')
        return (
            'Too-Large'     in s,       # too-large companies pushed to bottom
            'German'        not in s,   # German speakers first
            'Developable'   not in s,   # junior/mid/PO at small startup → growth pick
            'Small-Startup' not in s,
            'Tier1-Uni'     not in s,
            'Senior'        in s,       # within bucket, prefer non-Senior
            'B2B/SaaS'      not in s,
        )
    good_fits.sort(key=sort_key)
    maybes.sort(key=sort_key)

    # ── 5. Save filtered Excel (CSVs no longer written — Excel is enough) ────
    out_excel = role_dir / f'candidates_{ROLE_TAG}_filtered.xlsx'

    if not good_fits and not maybes:
        print("\n⚠️  Keine Kandidaten klassifiziert — bestehendes Excel wird NICHT überschrieben.")
    else:
        write_excel(good_fits, maybes, out_excel)

    # ── 6. Summary ────────────────────────────────────────────────────────────
    uni_good     = sum(1 for r in good_fits if 'Tier1-Uni'     in r.get('signals', ''))
    startup_good = sum(1 for r in good_fits if 'Small-Startup' in r.get('signals', ''))
    b2b_good     = sum(1 for r in good_fits if 'B2B/SaaS'      in r.get('signals', ''))
    dev_good     = sum(1 for r in good_fits if 'Developable'   in r.get('signals', ''))
    de_good      = sum(1 for r in good_fits if 'German'        in r.get('signals', ''))
    large_good   = sum(1 for r in good_fits if 'Too-Large'     in r.get('signals', ''))
    total        = len(good_fits) + len(maybes) + len(excludes)

    print(f"\n{'='*64}")
    print("ERGEBNIS — Senior Product Manager Berlin")
    print('='*64)
    print(f"Übersprungen (Duplikate)         : {skipped}")
    print(f"Neue Profile analysiert          : {total}")
    print(f"GOOD_FIT  : {len(good_fits):3d}  (German: {de_good}, Developable: {dev_good}, "
          f"Small-Startup: {startup_good}, Tier1-Uni: {uni_good}, "
          f"B2B/SaaS: {b2b_good}, Too-Large: {large_good})")
    print(f"MAYBE     : {len(maybes):3d}")
    print(f"EXCLUDE   : {len(excludes):3d}")

    print(f"\n{'='*64}")
    print("GOOD_FIT KANDIDATEN — SENIOR PRODUCT MANAGER")
    print('='*64)
    for i, r in enumerate(good_fits, 1):
        sig = f"  [{r['signals']}]" if r.get('signals') else ""
        print(f"\n{i:3d}. {r['name']}{sig}")
        print(f"     Headline : {r['headline']}")
        print(f"     Company  : {r['company']}")
        print(f"     Location : {r['location']}")
        print(f"     URL      : {r['linkedin_url']}")

    print(f"\nDateien:")
    print(f"  Excel  : {out_excel}")
