#!/usr/bin/env python3
"""
Senior Machine Learning Engineer pipeline — Berlin (Alpas profile):
  Target: ML / AI Engineer, ideally at a top Seed / Series A AI startup,
  Berlin preferred but not required, English working language (no German needed).
  Mid-level MLEs at top startups are explicitly in scope — they grow into Senior at Alpas.

  1. Scrape Google with MLE-tuned queries
  2. Save full CSV (prefix: candidates_smle_*)
  3. Filter → GOOD_FIT / MAYBE
  4. Export Excel with colour-coded signals

Run with:
    python run_senior_ml_engineer.py
"""

ROLE_TAG = 'smle'                  # short prefix for filenames
ROLE_DIR = 'senior_ml_engineer'    # human-readable subfolder under scraped_data/

import csv
import re
from pathlib import Path

import src.scrape_google as scrape
import src.save_candidates as save


# ─── SEARCH QUERIES ───────────────────────────────────────────────────────────

# Berlin is preferred but NOT a hard gate — candidates can be from anywhere.
# Berlin queries get most of the budget, plus a worldwide query for small AI
# startup MLEs that don't surface in a Berlin search.
location_berlin = '("Berlin, Deutschland" OR "Berlin, Berlin, Deutschland" OR "Berlin, Germany" OR "Berlin Area, Germany" OR "Greater Berlin Area")'
location_eu_ai  = '("Munich, Germany" OR "München, Deutschland" OR "Zurich, Switzerland" OR "Zürich, Schweiz" OR "Amsterdam, Netherlands" OR "London, United Kingdom" OR "Paris, France")'

# Tier-1 technical / strong CS universities worldwide.
# Universities are a nice-to-have signal, not a hard requirement.
tier1_uni = (
    '('
    # DACH technical / strong CS
    '"TUM" OR "Technische Universität München" OR "ETH Zürich" OR "ETH Zurich" OR '
    '"EPFL" OR "RWTH Aachen" OR "KIT" OR "Karlsruher Institut" OR '
    '"TU Berlin" OR "Hasso Plattner Institute" OR "HPI" OR '
    '"TU Darmstadt" OR "TU Dresden" OR "TU München" OR '
    '"Universität Heidelberg" OR "Universität Tübingen" OR "Saarland University" OR '
    # UK / Ireland
    '"Oxford" OR "Cambridge" OR "Imperial College" OR "UCL" OR '
    '"University of Edinburgh" OR "Trinity College Dublin" OR '
    # France / NL / Nordics / Israel
    '"École Polytechnique" OR "ENS" OR "INRIA" OR '
    '"TU Delft" OR "TU Eindhoven" OR "University of Amsterdam" OR '
    '"KTH" OR "Aalto" OR "DTU" OR '
    '"Technion" OR "Tel Aviv University" OR "Hebrew University" OR '
    # US elite CS
    '"Stanford" OR "MIT" OR "Carnegie Mellon" OR "CMU" OR "Berkeley" OR '
    '"Princeton" OR "Harvard" OR "Caltech" OR '
    '"Cornell" OR "Georgia Tech" OR "UIUC" OR "University of Illinois Urbana" OR '
    '"University of Washington" OR "UCLA" OR '
    # Canada
    '"University of Toronto" OR "University of Waterloo" OR "McGill" OR "UBC" OR "Mila" OR '
    # Asia
    '"Tsinghua" OR "Peking University" OR "NUS" OR "NTU Singapore" OR '
    '"KAIST" OR "Seoul National University" OR '
    '"University of Tokyo" OR "Kyoto University" OR '
    '"IIT Bombay" OR "IIT Delhi" OR "IIT Madras" OR "IIT Kanpur" OR "IISc"'
    ')'
)

# Small Seed / Series A AI startups — strictly <~100 employees, mostly <50.
# These are the realistic poaching grounds: candidates here are reachable and
# motivated by the same kind of opportunity Alpas offers.
# Excluded on purpose: frontier labs, Big Tech, and large scaleups (Celonis,
# Personio, DeepL, Aleph Alpha, Helsing, Mistral, HuggingFace, Cohere, etc.) —
# nobody at those companies switches to a Seed/Series-A procurement startup.
ai_startups = (
    '('
    # Berlin small AI (Seed → Series A, ~10–80 employees)
    '"Black Forest Labs" OR "deepset" OR "Nyonic" OR "Jina AI" OR '
    '"Langdock" OR "Levity" OR "Brainbase" OR "Twin AI" OR "Spread AI" OR '
    '"Sereact" OR "Voize" OR "Delphai" OR "Kertos" OR "Quantpi" OR '
    '"Bunch" OR "Rasa" OR "Merantix" OR '
    # Berlin procurement / supply-chain (Alpas-adjacent, small)
    '"Tacto" OR "Scoutbee" OR '
    # Small EU AI startups (Amsterdam / London / Paris / Zurich, <100 employees)
    '"Cradle" OR "Spectro" OR "Robovision" OR "Lakera" OR '
    '"Speak Easy" OR "PhysicsX" OR "Borg" OR "Dust" OR "Linkup"'
    ')'
)

# 8 focused queries — Berlin-heavy, plus EU and global pulls for relocation
# candidates. Frontier-lab/Big-Tech query removed (those rarely move to a Seed
# startup). University filter is a nice-to-have, not used as a hard gate.
SEARCH_QUERIES = [
    # 1. ML Engineer at small AI startup in Berlin
    f'site:linkedin.com/in LinkedIn "Machine Learning Engineer" {ai_startups} {location_berlin}',
    # 2. AI Engineer / Applied Scientist / Research Engineer at small startup in Berlin
    f'site:linkedin.com/in LinkedIn ("AI Engineer" OR "Applied Scientist" OR "Research Engineer") {ai_startups} {location_berlin}',
    # 3. Founding ML / AI Engineer in Berlin — small-team people, strongest fit for Alpas
    f'site:linkedin.com/in LinkedIn ("Founding Machine Learning Engineer" OR "Founding AI Engineer" OR "Founding Engineer") {location_berlin}',
    # 4. ML Engineer with LLM / GenAI focus in Berlin (catches small startups not in our list)
    f'site:linkedin.com/in LinkedIn "Machine Learning Engineer" ("LLM" OR "large language model" OR "generative AI" OR "GenAI") {location_berlin}',
    # 5. ML Engineer at tier-1 technical university (Berlin alumni — HPI, TUM, ETH, …)
    f'site:linkedin.com/in LinkedIn "Machine Learning Engineer" {tier1_uni} {location_berlin}',
    # 6. ML Engineer at small AI startup in EU AI hubs (relocation candidates)
    f'site:linkedin.com/in LinkedIn "Machine Learning Engineer" {ai_startups} {location_eu_ai}',
    # 7. ML Engineer at small AI startup — worldwide (no location filter, relocation pool)
    f'site:linkedin.com/in LinkedIn "Machine Learning Engineer" {ai_startups}',
    # 8. Senior ML Engineer in Berlin (catch-all — quality filter via signals)
    f'site:linkedin.com/in LinkedIn "Senior Machine Learning Engineer" {location_berlin}',
]


# ─── FILTER HELPERS ───────────────────────────────────────────────────────────

def norm(text):
    if not text:
        return ""
    t = text.lower().replace('&amp;', '&').replace('ß', 'ss')
    return re.sub(r'\s+', ' ', t).strip()


def has(text, patterns):
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


# Hard exclusions — too senior, founders/students, wrong role
HARD_EXCLUDE_HEADLINE = [
    # Too senior / executive
    r'\bvp\b', r'\bvice president\b', r'\bcto\b', r'\bceo\b', r'\bcoo\b', r'\bcfo\b', r'\bchief\b',
    r'\bdirector\b', r'\bhead of\b',
    r'\bgeschäftsführer', r'\bgeschäftsleitung\b',
    # Founders (unless "Founding Engineer" — handled below)
    r'\bco.founder\b', r'\bgründer\b',
    # Academia
    r'\bprofessor\b', r'\bdozent\b', r'\bdozentin\b', r'\bphd student\b', r'\bdoctoral\b',
    # Students / interns
    r'\bstudent\b', r'\bstudentin\b',
    r'\bpraktikant\b', r'\bpraktikantin\b',
    r'\bwerkstudent\b', r'\bwerkstudentin\b',
    r'\bintern\b', r'\binternship\b', r'\bazubi\b',
    # Contractors
    r'\binterim\b', r'\bfreelance\b', r'\bfreelancer\b', r'\bselbstständig\b', r'\bself.employed\b',
    # Non-engineering ML roles
    r'\bml\s+manager\b', r'\bai\s+manager\b',
    r'\bproduct manager\b', r'\bproduktmanager\b',
    r'\brecruiter\b', r'\baccount executive\b', r'\baccount manager\b',
    r'\bsales\b', r'\bmarketing\b',
    # Pure analyst / BI roles
    r'\bbusiness analyst\b', r'\bbi analyst\b', r'\bdata analyst\b',
    # Frontend-only / non-ML engineers
    r'\bfrontend engineer\b', r'\bfront.end engineer\b',
    r'\bui designer\b', r'\bux designer\b',
]

# Pure founder exclusion — but allow "Founding Engineer" / "Founding ML Engineer"
def is_actual_founder(headline):
    if re.search(r'\bfounding\s+(engineer|ml|machine learning|ai)\b', headline, re.IGNORECASE):
        return False
    return bool(re.search(r'\bfounder\b', headline, re.IGNORECASE))


# ML Engineer role signals (must be in headline)
MLE_HEADLINE_KW = [
    r'\bmachine learning engineer\b', r'\bml engineer\b',
    r'\bsenior machine learning engineer\b', r'\bsenior ml engineer\b',
    r'\bstaff machine learning engineer\b', r'\bstaff ml engineer\b',
    r'\bprincipal machine learning engineer\b',
    r'\bai engineer\b', r'\bartificial intelligence engineer\b',
    r'\bapplied scientist\b', r'\bapplied ml\b',
    r'\bresearch engineer\b', r'\bml research engineer\b',
    r'\bdeep learning engineer\b', r'\bdl engineer\b',
    r'\bnlp engineer\b', r'\bcomputer vision engineer\b', r'\bcv engineer\b',
    r'\bllm engineer\b', r'\bgenai engineer\b',
    r'\bmlops engineer\b', r'\bml platform engineer\b',
    r'\bfounding (ml|machine learning|ai) engineer\b',
    r'\bfounding engineer\b',  # often ML at AI startups
    # Adjacent — kept narrow, only flag with strong ML signals
    r'\bmachine learning scientist\b', r'\bml scientist\b',
    r'\bresearch scientist\b',
]

# Senior signals
SENIOR_HEADLINE = [
    r'\bsenior\b', r'\bsr\.?\b', r'\bstaff\b', r'\bprincipal\b', r'\blead\b',
]

# Junior / Mid signals (developable bucket — ML Engineer without "senior" prefix)
JUNIOR_HEADLINE = [
    r'\bjunior\b', r'\bassociate\b', r'\bgraduate\b',
]

# Small AI startups (mirror of `ai_startups` in queries) — <~100 employees,
# realistic poaching pool for a Seed/Series-A Berlin company.
SMALL_AI_STARTUP_KW = [
    # Berlin small AI
    r'\bblack forest labs\b', r'\bdeepset\b', r'\bnyonic\b', r'\bjina\s*ai\b',
    r'\blangdock\b', r'\blevity\b', r'\bbrainbase\b', r'\btwin\s*ai\b',
    r'\bspread\s*ai\b', r'\bsereact\b', r'\bvoize\b', r'\bdelphai\b',
    r'\bkertos\b', r'\bquantpi\b', r'\bbunch\b', r'\brasa\b', r'\bmerantix\b',
    # Berlin procurement / supply-chain (Alpas-adjacent)
    r'\btacto\b', r'\bscoutbee\b',
    # Small EU AI startups
    r'\bcradle\b', r'\bspectro\b', r'\brobovision\b', r'\blakera\b',
    r'\bspeak\s*easy\b', r'\bphysicsx\b', r'\bborg\b', r'\bdust\b', r'\blinkup\b',
]

# Companies we explicitly DON'T credit as a positive signal — too large, or the
# kind of place where MLEs don't realistically jump to a Seed startup.
# Used to *not* award AI-Startup signal, not as a hard exclusion (the candidate
# might still be qualified — they just don't get the developable boost).
TOO_LARGE_KW = [
    # Frontier labs / Big Tech
    r'\bopenai\b', r'\banthropic\b', r'\bgoogle deepmind\b', r'\bdeepmind\b',
    r'\bmeta ai\b', r'\bfair\b', r'\bmicrosoft research\b',
    r'\bnvidia\b', r'\bapple\b', r'\bgoogle\b', r'\bmicrosoft\b', r'\bmeta\b',
    r'\bamazon\b',
    # Large EU AI / scaleups
    r'\bdeepl\b', r'\baleph alpha\b', r'\bhelsing\b', r'\bmistral\b',
    r'\bcohere\b', r'\bhugging\s*face\b', r'\bstability\s*ai\b',
    r'\belevenlabs\b', r'\bwayve\b', r'\bsynthesia\b', r'\bphotoroom\b',
    r'\bpolyai\b', r'\bpoolside\b', r'\bowkin\b', r'\bdataiku\b',
    r'\bquantexa\b', r'\bcausaly\b',
    # Large Berlin B2B (not small startups anymore)
    r'\bcelonis\b', r'\bpersonio\b', r'\bcontentful\b', r'\bzalando\b',
    r'\bdelivery hero\b', r'\bn26\b', r'\btrade republic\b',
    # Large enterprises
    r'\bsap\b', r'\bsalesforce\b', r'\boracle\b', r'\bibm\b',
]

# Tier-1 technical / strong-CS universities — worldwide.
# Nice-to-have signal, not a hard gate.
TIER1_UNI_KW = [
    # DACH technical / strong CS
    r'\btum\b', r'\btechnische universität münchen\b', r'\btechnical university of munich\b',
    r'\beth zürich\b', r'\beth zurich\b', r'\bepfl\b',
    r'\brwth aachen\b', r'\bkit\b', r'\bkarlsruher? institut\b',
    r'\btu berlin\b', r'\btechnische universität berlin\b',
    r'\bhasso plattner\b', r'\bhpi\b',
    r'\btu darmstadt\b', r'\btu dresden\b',
    r'\buniversität heidelberg\b', r'\bheidelberg university\b',
    r'\buniversität tübingen\b', r'\btübingen\b',
    r'\bsaarland university\b', r'\buniversität des saarlandes\b',
    # UK / Ireland
    r'\boxford\b', r'\bcambridge\b',
    r'\bimperial college\b', r'\bucl\b', r'\buniversity college london\b',
    r'\bedinburgh\b', r'\btrinity college dublin\b',
    # France / NL / Nordics / Israel
    r'\bécole polytechnique\b', r'\becole polytechnique\b',
    r'\bens\b', r'\bécole normale\b', r'\binria\b',
    r'\btu delft\b', r'\btu eindhoven\b', r'\buniversity of amsterdam\b',
    r'\bkth\b', r'\baalto\b', r'\bdtu\b',
    r'\btechnion\b', r'\btel aviv university\b', r'\bhebrew university\b',
    # US elite CS
    r'\bstanford\b', r'\bmit\b', r'\bcarnegie mellon\b', r'\bcmu\b',
    r'\bberkeley\b', r'\buc berkeley\b',
    r'\bprinceton\b', r'\bharvard\b', r'\bcaltech\b',
    r'\bcornell\b', r'\bgeorgia tech\b', r'\bgeorgia institute of technology\b',
    r'\buiuc\b', r'\buniversity of illinois urbana\b',
    r'\buniversity of washington\b', r'\bucla\b',
    # Canada
    r'\buniversity of toronto\b', r'\buniversity of waterloo\b',
    r'\bmcgill\b', r'\bubc\b', r'\buniversity of british columbia\b',
    r'\bmila\b',
    # Asia
    r'\btsinghua\b', r'\bpeking university\b', r'\bnus\b',
    r'\bnanyang technological university\b', r'\bntu singapore\b',
    r'\bkaist\b', r'\bseoul national university\b', r'\bsnu\b',
    r'\buniversity of tokyo\b', r'\bkyoto university\b',
    r'\biit\s*(bombay|delhi|madras|kanpur|kharagpur|roorkee)\b', r'\biisc\b',
]

# AI / ML technical signals — proves it's a real ML engineer, not adjacent
AI_TECH_KW = [
    r'\bllm\b', r'\bllms\b', r'\blarge language model',
    r'\bgenai\b', r'\bgenerative ai\b',
    r'\bnlp\b', r'\bnatural language processing\b',
    r'\bcomputer vision\b', r'\bcv\b',
    r'\bdeep learning\b', r'\bneural network',
    r'\btransformer', r'\bdiffusion model',
    r'\bpytorch\b', r'\btensorflow\b', r'\bjax\b',
    r'\bhugging\s*face\b', r'\blangchain\b', r'\bllamaindex\b',
    r'\brag\b', r'\bretrieval.augmented\b',
    r'\bagentic\b', r'\bai agents?\b',
    r'\bmlops\b', r'\bml platform\b', r'\bml infrastructure\b',
    r'\bvector\s*(db|database|search)\b',
    r'\bfine.tun', r'\bprompt engineering\b',
    r'\bml ops\b', r'\bmodel serving\b', r'\bmodel deployment\b',
]

# Procurement / supply-chain — Alpas-adjacent domain bonus (rare but valuable)
PROCUREMENT_KW = [
    r'\bprocurement\b', r'\bsupply chain\b', r'\beinkauf\b',
    r'\bsourcing\b', r'\bbeschaffung\b',
    r'\btacto\b', r'\bscoutbee\b', r'\bcoupa\b', r'\bivalua\b', r'\bjaggaer\b',
]

BERLIN_KW = [
    r'\bberlin,?\s+(deutschland|germany)\b',
    r'\bgreater berlin\b', r'\bberlin area\b',
    r'\bberlin\b',
]

# EU AI hubs — preferred for relocation (closer time zone, easier visa than Asia/US)
EU_HUB_KW = [
    r'\bmunich\b', r'\bmünchen\b',
    r'\bzurich\b', r'\bzürich\b',
    r'\bamsterdam\b', r'\blondon\b', r'\bparis\b',
    r'\bcopenhagen\b', r'\bstockholm\b', r'\bhelsinki\b', r'\bdublin\b',
    r'\bbarcelona\b', r'\bmadrid\b', r'\bmilan\b', r'\bvienna\b', r'\bwien\b',
]


def classify(row):
    hl  = norm(row.get('headline', '') or '')
    co  = norm(row.get('company',  '') or '')
    loc = norm(row.get('location', '') or '')
    ex  = norm(row.get('extra',    '') or '')

    combined = f"{hl} {co} {ex}"

    # Region — Berlin / EU-Hub / Worldwide (no location gate; just sort signal)
    in_berlin = has(loc, BERLIN_KW)
    in_eu_hub = has(loc, EU_HUB_KW)
    if in_berlin:
        region = 'Berlin'
    elif in_eu_hub:
        region = 'EU-Hub'
    elif loc:
        region = 'World'
    else:
        region = ''

    # 1. Hard exclusions
    if has(hl, HARD_EXCLUDE_HEADLINE):
        return 'EXCLUDE', region, []
    if is_actual_founder(hl):
        return 'EXCLUDE', region, []

    # 2. Must be an ML / AI engineer flavoured role
    if not has(hl, MLE_HEADLINE_KW):
        return 'EXCLUDE', region, []

    # 3. Location is no longer a gate — candidates can be from anywhere.
    #    Berlin / EU-Hub get a sort boost (see signals below + sort_key).

    # 4. Collect signals
    has_small_startup = has(co, SMALL_AI_STARTUP_KW) or has(ex, SMALL_AI_STARTUP_KW)
    has_too_large     = has(co, TOO_LARGE_KW)        or has(ex, TOO_LARGE_KW)
    has_uni           = has(ex, TIER1_UNI_KW)        or has(combined, TIER1_UNI_KW)
    has_ai_tech       = has(combined, AI_TECH_KW)
    has_procurement   = has(combined, PROCUREMENT_KW)

    is_senior = has(hl, SENIOR_HEADLINE)
    is_junior = has(hl, JUNIOR_HEADLINE)

    signals = []
    if has_small_startup: signals.append('Small-Startup')
    if has_too_large:     signals.append('Too-Large')   # informational — drop in sort
    if has_uni:           signals.append('Tier1-Uni')
    if has_ai_tech:       signals.append('AI-Tech')
    if has_procurement:   signals.append('Procurement')

    if is_senior:
        signals.append('Senior')
    elif is_junior:
        signals.append('Junior')
    else:
        signals.append('Mid')

    # Location signals so we can sort Berlin first, then EU, then rest
    if in_berlin:
        signals.append('Berlin')
    elif in_eu_hub:
        signals.append('EU-Hub')

    # Developable: ML Engineer (not senior) at a small AI startup → grows into
    # Senior at Alpas. This is the explicit user ask.
    if has_small_startup and not is_senior:
        signals.append('Developable')

    # 5. Decision: GOOD_FIT requires MLE role + (Berlin or EU hub) +
    #    ≥1 quality signal (Small-Startup, Tier-1 Uni, or AI-Tech).
    #    Too-Large alone is NOT a quality signal — those candidates rarely move.
    quality = has_small_startup or has_uni or has_ai_tech

    if quality:
        return 'GOOD_FIT', region, signals
    return 'MAYBE', region, signals


# ─── EXCEL EXPORT ─────────────────────────────────────────────────────────────

EXCEL_COLS = ['name', 'headline', 'company', 'location', 'signals', 'extra', 'linkedin_url']
# Color by strongest signal — Developable Berlin-based small-startup MLE is the bullseye
SIGNAL_COLORS = {
    'Developable':   '81C784',  # strong green — non-senior MLE at a small AI startup
    'Small-Startup': 'A5D6A7',  # mint — small startup, but already senior
    'Tier1-Uni':     'D1C4E9',  # purple
    'AI-Tech':       'BBDEFB',  # blue
    'Procurement':   'FFD180',  # peach — rare Alpas-adjacent bonus
    'Too-Large':     'EEEEEE',  # grey — flagged as too-big company
    '':              'FFFFFF',
}


def row_color(signals):
    if 'Procurement' in signals:
        return SIGNAL_COLORS['Procurement']
    for key in ['Developable', 'Small-Startup', 'Tier1-Uni', 'AI-Tech']:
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
    print(f"SENIOR ML ENGINEER — Berlin (Alpas) — {len(SEARCH_QUERIES)} Queries × max. 10 Seiten")
    print('='*64)
    new_candidates = scrape.scrape_google(SEARCH_QUERIES, max_pages=10, checkpoint_tag=ROLE_TAG)

    # ── 2. Save full CSV of THIS run ──────────────────────────────────────────
    if new_candidates:
        save.save_candidates(new_candidates, prefix=ROLE_TAG, subdir=ROLE_DIR)
    scrape.clear_checkpoint(ROLE_TAG)

    # ── 3. Build the MLE candidate pool from role-specific raw scrapes ────────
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
    print(f"\nGesamter MLE-Kandidaten-Pool: {len(pool)} unique URLs")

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

    # Sort: Berlin → EU-Hub → World; Too-Large pushed to the bottom; within
    # each location bucket, Developable small-startup MLEs come first.
    def sort_key(r):
        s = r.get('signals', '')
        # Location tier: 0 = Berlin, 1 = EU-Hub, 2 = World/other
        if 'Berlin' in s:
            loc_tier = 0
        elif 'EU-Hub' in s:
            loc_tier = 1
        else:
            loc_tier = 2
        return (
            'Too-Large'     in s,       # too-large companies pushed to bottom
            loc_tier,                   # Berlin → EU-Hub → World
            'Procurement'   not in s,   # Alpas-adjacent domain bonus
            'Developable'   not in s,   # non-senior MLE at small startup → growth pick
            'Small-Startup' not in s,
            'Tier1-Uni'     not in s,
            'Senior'        in s,       # within bucket, prefer non-Senior (developable)
            'AI-Tech'       not in s,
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
    berlin_good   = sum(1 for r in good_fits if 'Berlin'        in r.get('signals', ''))
    dev_good      = sum(1 for r in good_fits if 'Developable'   in r.get('signals', ''))
    startup_good  = sum(1 for r in good_fits if 'Small-Startup' in r.get('signals', ''))
    uni_good      = sum(1 for r in good_fits if 'Tier1-Uni'     in r.get('signals', ''))
    aitech_good   = sum(1 for r in good_fits if 'AI-Tech'       in r.get('signals', ''))
    proc_good     = sum(1 for r in good_fits if 'Procurement'   in r.get('signals', ''))
    large_good    = sum(1 for r in good_fits if 'Too-Large'     in r.get('signals', ''))
    total         = len(good_fits) + len(maybes) + len(excludes)

    print(f"\n{'='*64}")
    print("ERGEBNIS — Senior ML Engineer Berlin (Alpas)")
    print('='*64)
    print(f"Übersprungen (Duplikate)         : {skipped}")
    print(f"Profile analysiert               : {total}")
    print(f"GOOD_FIT  : {len(good_fits):3d}  (Berlin: {berlin_good}, Developable: {dev_good}, "
          f"Small-Startup: {startup_good}, Tier1-Uni: {uni_good}, "
          f"AI-Tech: {aitech_good}, Procurement: {proc_good}, Too-Large: {large_good})")
    print(f"MAYBE     : {len(maybes):3d}")
    print(f"EXCLUDE   : {len(excludes):3d}")

    print(f"\n{'='*64}")
    print("GOOD_FIT KANDIDATEN — SENIOR ML ENGINEER")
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
