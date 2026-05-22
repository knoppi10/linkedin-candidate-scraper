#!/usr/bin/env python3
"""
Account Executive pipeline — Berlin (Alpas profile):
  Target: 2-3y experience, German Muttersprache/zweisprachig/fließend/verhandlungssicher (HARD requirement),
  B2B SaaS / startup / consulting / finance background.
  Procurement / supply-chain background = bonus.

  1. Scrape Google with AE-tuned queries
  2. Save full CSV (prefix: candidates_ae_*)
  3. Filter → GOOD_FIT / MAYBE
  4. Export Excel with colour-coded signals

Run with:
    python run_account_executive.py
"""

ROLE_TAG = 'ae'                  # short prefix for filenames
ROLE_DIR = 'account_executive'   # human-readable subfolder under scraped_data/

import csv
import re
from pathlib import Path

import src.scrape_google as scrape
import src.save_candidates as save


# ─── SEARCH QUERIES ───────────────────────────────────────────────────────────

location = '("Berlin, Deutschland" OR "Berlin, Berlin, Deutschland" OR "Berlin, Germany" OR "Berlin Area, Germany" OR "Greater Berlin Area")'

# Tier-1 universities — same top ~30 list as SPM (sales orgs love structured candidates)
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
    # IT/ES/Nordics
    '"Bocconi" OR "IE Business School" OR "IESE" OR '
    '"Copenhagen Business School" OR "Stockholm School of Economics" OR '
    # US
    '"Stanford" OR "Harvard" OR "MIT" OR "Wharton"'
    ')'
)

# Small Seed / Series A B2B SaaS / AI startups (~10–80 employees, mostly <50).
# Realistic poaching pool — Big-Tech / large-scaleup AEs rarely move to a Seed
# procurement startup (cf. PM/MLE pipelines: same logic applied here).
small_saas = (
    '('
    # Berlin small B2B SaaS / AI (Seed → Series A)
    '"Tacto" OR "Klar" OR "Bunch" OR "Cycle" OR "Langdock" OR "Levity" OR '
    '"deepset" OR "Black Forest Labs" OR "Brainbase" OR "Twin AI" OR '
    '"Spread AI" OR "Sereact" OR "Voize" OR "Delphai" OR "Kertos" OR '
    '"Quantpi" OR "Y42" OR "HiveMQ" OR "Pitch" OR "Quantilope" OR "Workpath"'
    ')'
)

# Procurement / supply-chain B2B SaaS — most relevant adjacent space for Alpas.
# Kept independent of `small_saas` because procurement is a domain bonus even
# for slightly larger companies (Coupa, Ivalua, Jaggaer are 1k+ but the domain
# fit is so strong it's still worth surfacing).
procurement_co = (
    '('
    '"Tacto" OR "Scoutbee" OR "Coupa" OR "Ivalua" OR "Jaggaer" OR '
    '"SAP Ariba" OR "Mercateo" OR "Unite" OR "Onventis" OR '
    '"Sievo" OR "GEP" OR "Kloepfel" OR "Procureship"'
    ')'
)

# Consulting / finance feeders (the spec mentions consulting/finance as alt background)
consulting_co = (
    '('
    '"McKinsey" OR "BCG" OR "Boston Consulting" OR "Bain" OR '
    '"Roland Berger" OR "Strategy&" OR "Oliver Wyman" OR "A.T. Kearney" OR '
    '"Goldman Sachs" OR "JP Morgan" OR "Morgan Stanley" OR "Rothschild" OR '
    '"Lazard" OR "Deutsche Bank"'
    ')'
)

# 8 focused queries — every query carries the "Berlin" phrase as a hard token
# (Google treats it as required, not just a ranking hint), AND the OR-list
# {location} for residual matching. AE role keywords now include "AE",
# "Manager Sales DACH", "New Business" etc. (caught via filter, not query).
SEARCH_QUERIES = [
    # 1. AE at small Berlin B2B SaaS / AI startup
    f'site:linkedin.com/in LinkedIn "Account Executive" "Berlin" {small_saas} {location}',
    # 2. AE in procurement / supply-chain B2B SaaS (Alpas-adjacent)
    f'site:linkedin.com/in LinkedIn "Account Executive" "Berlin" {procurement_co} {location}',
    # 3. Junior / Associate AE / SDR / BDR — developable hires at small startups
    f'site:linkedin.com/in LinkedIn ("Junior Account Executive" OR "Associate Account Executive" OR "SDR" OR "BDR") "Berlin" {small_saas} {location}',
    # 4. German Sales Executive / Vertrieb at B2B SaaS in Berlin
    f'site:linkedin.com/in LinkedIn ("Sales Executive" OR "Vertriebsmitarbeiter" OR "Vertriebsmanager") "B2B SaaS" "Berlin" {location}',
    # 5. Consultant / finance background switching to sales (career switchers)
    f'site:linkedin.com/in LinkedIn "Account Executive" "Berlin" {consulting_co} {location}',
    # 6. AE at tier-1 university alumnus pool — Berlin
    f'site:linkedin.com/in LinkedIn "Account Executive" "Berlin" {tier1_uni} {location}',
    # 7. Sales Manager / Manager Sales DACH (AE-level in DACH terminology) at B2B SaaS
    f'site:linkedin.com/in LinkedIn ("Sales Manager" OR "Manager Sales") "B2B SaaS" "Berlin" {location}',
    # 8. New Business / Enterprise Sales — different titles, same role
    f'site:linkedin.com/in LinkedIn ("New Business Manager" OR "Enterprise Sales" OR "New Business Sales") "B2B SaaS" "Berlin" {location}',
]


# ─── FILTER HELPERS ───────────────────────────────────────────────────────────

def norm(text):
    if not text:
        return ""
    t = text.lower().replace('&amp;', '&').replace('ß', 'ss')
    return re.sub(r'\s+', ' ', t).strip()


def has(text, patterns):
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


# Hard exclusions — too senior, founders, students, wrong sales role
HARD_EXCLUDE_HEADLINE = [
    # Too senior
    r'\bvp\b', r'\bvice president\b', r'\bcro\b', r'\bcso\b', r'\bcoo\b', r'\bceo\b', r'\bcfo\b', r'\bchief\b',
    r'\bdirector\b', r'\bhead of\b',
    r'\bgeschäftsführer', r'\bgeschäftsleitung\b',
    # Founders
    r'\bgründer\b', r'\bfounder\b', r'\bco.founder\b',
    # Academia
    r'\bprofessor\b', r'\bdozent\b', r'\bdozentin\b',
    # Students / juniors-too-junior
    r'\bstudent\b', r'\bstudentin\b',
    r'\bpraktikant\b', r'\bpraktikantin\b',
    r'\bwerkstudent\b', r'\bwerkstudentin\b',
    r'\bintern\b', r'\binternship\b', r'\bazubi\b',
    # Contractors / interim
    r'\binterim\b', r'\bfreelance\b', r'\bfreelancer\b', r'\bselbstständig\b', r'\bself.employed\b',
    # Wrong role: technical pre-sales, marketing, customer success
    r'\bsales engineer\b', r'\bsolution(s)? engineer\b', r'\bpre.sales\b', r'\bsolution architect\b',
    r'\bmarketing manager\b', r'\bproduct manager\b', r'\bproduktmanager\b',
    r'\bcustomer success\b', r'\baccount manager\b',  # ⚠ Account MANAGER ≠ Account EXECUTIVE
    r'\brecruiter\b', r'\bdata scientist\b', r'\bsoftware engineer\b',
]

# AE role signals
AE_HEADLINE_KW = [
    r'\baccount executive\b', r'\benterprise account executive\b',
    r'\bsmb account executive\b', r'\bmid.market account executive\b',
    r'\bsales executive\b', r'\bsales manager\b', r'\bmanager sales\b',
    r'\bbusiness development manager\b', r'\bbdm\b',
    r'\bvertriebsmitarbeiter(in)?\b', r'\bvertriebsmanager(in)?\b',
    r'\bvertrieb\b',
    # New / additional sales-role variants caught in the AE Round-1 audit
    r'\bae\b',                                     # "AE @ Personio"
    r'\bnew business\b', r'\bnew business manager\b',
    r'\benterprise sales\b', r'\bsales rep(resentative)?\b',
    r'\bsales (consultant|specialist|professional)\b',
    r'\bsenior sales\b',                           # generic but valid AE-equivalent
    # Pipeline roles (SDR/BDR → AE) — junior-but-promising
    r'\bsdr\b', r'\bbdr\b',
    r'\bsales development representative\b',
    r'\bbusiness development representative\b',
]

# Senior signals
SENIOR_HEADLINE = [
    r'\bsenior\b', r'\bsr\.?\b', r'\bstaff\b', r'\bprincipal\b',
    r'\blead\b', r'\bhead\b',
]

# Junior / Associate / SDR-BDR — the developable bucket
JUNIOR_HEADLINE = [
    r'\bjunior\b', r'\bassociate\b',
    r'\bsdr\b', r'\bbdr\b',
    r'\bsales development representative\b',
    r'\bbusiness development representative\b',
]

# B2B SaaS keywords (must-have signal in combined text)
B2B_SAAS_KW = [
    r'\bb2b\s*saas\b', r'\bsaas\b', r'\benterprise software\b',
    r'\benterprise saas\b', r'\bb2b\b',
]

# Small Seed / Series A B2B SaaS / AI startups (mirror of `small_saas` queries) —
# realistic poaching pool, ~10–80 employees, mostly <50.
SMALL_SAAS_KW = [
    # Berlin small B2B SaaS / AI
    r'\btacto\b', r'\bklar\b', r'\bbunch\b', r'\bcycle\b',
    r'\blangdock\b', r'\blevity\b', r'\bdeepset\b', r'\bblack forest labs\b',
    r'\bbrainbase\b', r'\btwin\s*ai\b', r'\bspread\s*ai\b', r'\bsereact\b',
    r'\bvoize\b', r'\bdelphai\b', r'\bkertos\b', r'\bquantpi\b',
    r'\by42\b', r'\bhivemq\b', r'\bpitch\b', r'\bquantilope\b', r'\bworkpath\b',
]

# Companies we explicitly DON'T credit as a positive signal — too large for our
# poaching profile. AEs at SAP / Salesforce / Personio rarely move to a Seed
# procurement startup. Flagged as `Too-Large` (sorted to bottom, not excluded).
TOO_LARGE_KW = [
    # Big Tech / global enterprise B2B sales schools
    r'\bsalesforce\b', r'\bhubspot\b', r'\bmicrosoft\b', r'\boracle\b',
    r'\bsap\b', r'\bibm\b', r'\bzendesk\b', r'\bworkday\b',
    r'\bsnowflake\b', r'\bdatabricks\b', r'\bmongodb\b', r'\bdatadog\b',
    r'\bservicenow\b', r'\badobe\b', r'\bgoogle\b', r'\bamazon\b', r'\bmeta\b',
    # Large Berlin / DACH scaleups (>~200 MA)
    r'\bcelonis\b', r'\bpersonio\b', r'\bn26\b', r'\btrade republic\b',
    r'\bmambu\b', r'\bbillie\b', r'\bcontentful\b', r'\bstaffbase\b',
    r'\badjust\b', r'\bforto\b', r'\bsennder\b', r'\bchoco\b',
    r'\bamboss\b', r'\bxentral\b', r'\bdealfront\b',
    r'\bpleo\b', r'\bspendesk\b',
]

# Procurement / supply-chain — Alpas-adjacent background = strong bonus
PROCUREMENT_KW = [
    r'\btacto\b', r'\bscoutbee\b', r'\bcoupa\b', r'\bivalua\b', r'\bjaggaer\b',
    r'\bsap ariba\b', r'\bmercateo\b', r'\bunite\b', r'\bbeeline\b',
    r'\bonventis\b', r'\bsievo\b', r'\bgep\b', r'\bkloepfel\b',
    r'\bprocurement\b', r'\bsupply chain\b', r'\beinkauf\b',
    r'\bsourcing\b', r'\bbeschaffung\b',
]

# Consulting / finance feeders — alt background per spec
CONSULTING_KW = [
    r'\bmckinsey\b', r'\bbcg\b', r'\bboston consulting\b', r'\bbain\b',
    r'\broland berger\b', r'\bstrategy&\b', r'\boliver wyman\b', r'\ba\.?t\.? kearney\b',
    r'\bgoldman sachs\b', r'\bjp morgan\b', r'\bjpmorgan\b', r'\bmorgan stanley\b',
    r'\brothschild\b', r'\blazard\b', r'\bdeutsche bank\b',
]

# Tier-1 universities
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
    r'\buniversität\s+\w+\b', r'\btechnische hochschule\b', r'\bhochschule\b',
]

# Strong German-speaker headline signals (role titles)
GERMAN_HEADLINE_KW = [
    r'\bvertriebsmitarbeiter(in)?\b',
    r'\bvertriebsmanager(in)?\b',
    r'\bvertrieb\b',
    r'\bkundenbetreuer(in)?\b',
]

# Explicit German-language proficiency terms — checked in extra / combined.
# Covers all levels the AE spec requires: Muttersprache, fließend, verhandlungssicher.
GERMAN_LANGUAGE_KW = [
    # Muttersprache / native / bilingual
    r'\bmuttersprache\b', r'\bmuttersprachler(in)?\b',
    r'\bnative\s+german\b', r'\bgerman.*\bnative\b', r'\bnative.*\bgerman\b',
    r'\bzweisprachig\b',
    r'\bbilingual\b',
    r'\bdeutsch.*\bnative\b', r'\bnative.*\bdeutsch\b',
    # Fließend / fluent
    r'\bflie[sß]end\b',
    r'\bfluent\s+(in\s+)?german\b', r'\bgerman.*\bfluent\b',
    # Verhandlungssicher
    r'\bverhandlungssicher\b',
    # CEFR C1/C2 for German
    r'\bdeutsch\s+(c1|c2)\b', r'\bgerman\s+(c1|c2)\b',
]

# German legal forms in the company name → company is DACH-based
GERMAN_COMPANY_KW = [
    r'\bgmbh\b', r'\bag\b', r'\bse\b', r'\bkg\b', r'\bohg\b',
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

    # 2. Must be an AE-flavoured role.
    #    Headline-empty-fallback: if Google's snippet has only the company name
    #    in the headline (e.g. "Personio", "Salesforce"), look at company+extra
    #    so we still catch real AEs.
    headline_has_role = has(hl, AE_HEADLINE_KW)
    fallback_has_role = (not hl or len(hl) < 12) and has(combined, AE_HEADLINE_KW)
    if not (headline_has_role or fallback_has_role):
        return 'EXCLUDE', region, []

    # 3. Must be Berlin
    if not in_berlin:
        return 'EXCLUDE', region, []

    # 3b. Must speak German (Muttersprache / zweisprachig / fließend / verhandlungssicher)
    # Check this after collecting has_dach_uni and has_german below — so we do a
    # quick pre-pass on the combined text first.
    _pre_german = (
        has(hl, GERMAN_HEADLINE_KW)
        or has(combined, DACH_UNI_KW)
        or has(co, GERMAN_COMPANY_KW)
        or has(ex, GERMAN_LANGUAGE_KW)
        or has(combined, GERMAN_LANGUAGE_KW)
        or 'deutschland' in loc
    )
    if not _pre_german:
        return 'EXCLUDE', region, []

    # 4. Collect signals
    has_b2b       = has(combined, B2B_SAAS_KW)
    has_uni       = has(ex, TIER1_UNI_KW) or has(combined, TIER1_UNI_KW)
    has_startup   = has(co, SMALL_SAAS_KW) or has(ex, SMALL_SAAS_KW)
    has_too_large = has(co, TOO_LARGE_KW)  or has(ex, TOO_LARGE_KW)
    has_proc      = has(combined, PROCUREMENT_KW)
    has_consult   = has(co, CONSULTING_KW) or has(ex, CONSULTING_KW)
    has_dach_uni  = has(combined, DACH_UNI_KW)

    # German speaker — explicit language mentions OR strong structural proxies
    has_german = (
        has(hl, GERMAN_HEADLINE_KW)                  # German job title
        or has_dach_uni                               # studied at DACH university
        or has(co, GERMAN_COMPANY_KW)                 # GmbH / AG / SE etc.
        or has(ex, GERMAN_LANGUAGE_KW)               # language section in snippet
        or has(combined, GERMAN_LANGUAGE_KW)
        or 'deutschland' in loc                       # German-locale LinkedIn profile
    )

    is_senior = has(hl, SENIOR_HEADLINE)
    is_junior = has(hl, JUNIOR_HEADLINE)

    signals = []
    if has_german:    signals.append('German')
    if has_b2b:       signals.append('B2B/SaaS')
    if has_uni:       signals.append('Tier1-Uni')
    if has_startup:   signals.append('Small-Startup')
    if has_too_large: signals.append('Too-Large')   # informational — drop in sort
    if has_proc:      signals.append('Procurement')
    if has_consult:   signals.append('Consulting/Finance')

    if is_senior:
        signals.append('Senior')
    elif is_junior:
        signals.append('Junior')
    else:
        signals.append('Mid')

    # Developable: junior/mid + small startup or tier-1 uni or consulting/finance
    # background. Big-Tech / large-scaleup AEs do NOT count as developable —
    # those candidates rarely move to a Seed/Series-A startup.
    if (has_startup or has_uni or has_consult) and not is_senior:
        signals.append('Developable')

    # 5. Decision: AE + Berlin is still enough for GOOD_FIT — we surface the
    #    full pool and use signals to sort. Too-Large gets pushed to the bottom.
    return 'GOOD_FIT', region, signals


# ─── EXCEL EXPORT ─────────────────────────────────────────────────────────────

EXCEL_COLS = ['name', 'headline', 'company', 'location', 'signals', 'extra', 'linkedin_url']
SIGNAL_COLORS = {
    'Procurement':         '81C784',   # strong green — Alpas-adjacent background
    'German+Developable':  'A5D6A7',   # mint
    'Developable':         'C5E1A5',   # lime — junior/mid + small startup / tier-1
    'German':              'C8E6C9',   # light green
    'Small-Startup':       'BBDEFB',   # blue
    'Tier1-Uni':           'D1C4E9',   # purple
    'Consulting/Finance':  'FFF9C4',   # yellow
    'B2B/SaaS':            'FFE0B2',   # orange
    'Too-Large':           'EEEEEE',   # grey — flagged as too-big company
    '':                    'FFFFFF',
}


def row_color(signals):
    if 'Procurement' in signals:
        return SIGNAL_COLORS['Procurement']
    if 'German' in signals and 'Developable' in signals:
        return SIGNAL_COLORS['German+Developable']
    for key in ['Developable', 'German', 'Small-Startup', 'Tier1-Uni',
                'Consulting/Finance', 'B2B/SaaS']:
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
    print(f"ACCOUNT EXECUTIVE — Berlin (Alpas) — {len(SEARCH_QUERIES)} Queries × max. 10 Seiten")
    print('='*64)
    new_candidates = scrape.scrape_google(SEARCH_QUERIES, max_pages=10, checkpoint_tag=ROLE_TAG)

    # ── 2. Save full CSV of THIS run ──────────────────────────────────────────
    if new_candidates:
        save.save_candidates(new_candidates, prefix=ROLE_TAG, subdir=ROLE_DIR)
    scrape.clear_checkpoint(ROLE_TAG)

    # ── 3. Build the AE candidate pool from role-specific raw scrapes ────────
    role_dir = BASE / ROLE_DIR
    role_dir.mkdir(exist_ok=True)
    pool: dict[str, dict] = {}
    raw_csvs = (
        sorted(role_dir.glob(f'candidates_{ROLE_TAG}_2*.csv'))
        + sorted(BASE.glob(f'candidates_{ROLE_TAG}_2*.csv'))
    )
    for csv_path in raw_csvs:
        with open(csv_path, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                url = (row.get('linkedin_url') or '').strip()
                if url and url not in pool:
                    pool[url] = row
    for row in new_candidates:
        url = (row.get('linkedin_url') or '').strip()
        if url and url not in pool:
            pool[url] = row
    print(f"\nGesamter AE-Kandidaten-Pool: {len(pool)} unique URLs")

    # Optional manual dedup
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

    # Sort: Too-Large pushed to bottom; otherwise Procurement → German →
    # Developable small-startup → rest.
    def sort_key(r):
        s = r.get('signals', '')
        return (
            'Too-Large'          in s,       # too-large companies pushed to bottom
            'Procurement'        not in s,   # Alpas-adjacent background first
            'German'             not in s,
            'Developable'        not in s,
            'Small-Startup'      not in s,
            'Tier1-Uni'          not in s,
            'Consulting/Finance' not in s,
            'Senior'             in s,
            'B2B/SaaS'           not in s,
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
    de_good      = sum(1 for r in good_fits if 'German'             in r.get('signals', ''))
    dev_good     = sum(1 for r in good_fits if 'Developable'        in r.get('signals', ''))
    proc_good    = sum(1 for r in good_fits if 'Procurement'        in r.get('signals', ''))
    startup_good = sum(1 for r in good_fits if 'Small-Startup'      in r.get('signals', ''))
    uni_good     = sum(1 for r in good_fits if 'Tier1-Uni'          in r.get('signals', ''))
    consult_good = sum(1 for r in good_fits if 'Consulting/Finance' in r.get('signals', ''))
    large_good   = sum(1 for r in good_fits if 'Too-Large'          in r.get('signals', ''))
    total        = len(good_fits) + len(maybes) + len(excludes)

    print(f"\n{'='*64}")
    print("ERGEBNIS — Account Executive Berlin (Alpas)")
    print('='*64)
    print(f"Übersprungen (Duplikate)         : {skipped}")
    print(f"Profile analysiert               : {total}")
    print(f"GOOD_FIT  : {len(good_fits):3d}  (Procurement: {proc_good}, German: {de_good}, "
          f"Developable: {dev_good}, Small-Startup: {startup_good}, Tier1-Uni: {uni_good}, "
          f"Consulting/Finance: {consult_good}, Too-Large: {large_good})")
    print(f"MAYBE     : {len(maybes):3d}")
    print(f"EXCLUDE   : {len(excludes):3d}")

    print(f"\n{'='*64}")
    print("GOOD_FIT KANDIDATEN — ACCOUNT EXECUTIVE")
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
