#!/usr/bin/env python3
"""
Filter LinkedIn candidates for Operations Manager role at a startup.
Target: mid-level procurement professional with technical background.

Classification logic:
  GOOD_FIT : clear mid-level procurement title + technical background signal
  MAYBE    : procurement signal but seniority unclear, or one signal only
  EXCLUDE  : too senior, too junior, no procurement, consulting/interim, wrong field
"""

import csv
import re
import sys
from pathlib import Path

# Input/output resolution:
#   - If a path is passed as CLI argument, use it.
#   - Otherwise, pick the most recently modified `candidates_*.csv` under ./scraped_data/.
#   - Outputs are written next to the input CSV so a fresh checkout works out of the box.
SCRAPED_DIR = Path(__file__).parent / "scraped_data"


def _resolve_input_csv() -> Path:
    if len(sys.argv) > 1:
        p = Path(sys.argv[1]).expanduser().resolve()
        if not p.is_file():
            sys.exit(f"Input CSV not found: {p}")
        return p
    candidates = sorted(
        SCRAPED_DIR.glob("candidates_*.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        sys.exit(
            f"No candidates_*.csv found under {SCRAPED_DIR}.\n"
            f"Run a scrape first (e.g. `python main_linkedin.py`) or pass a CSV path:\n"
            f"  python filter_candidates.py path/to/candidates_YYYYMMDD.csv"
        )
    return candidates[0]


INPUT_CSV    = _resolve_input_csv()
OUTPUT_DIR   = INPUT_CSV.parent
OUTPUT_GOOD  = OUTPUT_DIR / "candidates_filtered_good.csv"
OUTPUT_MAYBE = OUTPUT_DIR / "candidates_filtered_maybe.csv"
OUTPUT_EXCEL = OUTPUT_DIR / "candidates_filtered.xlsx"

# ─── HELPERS ──────────────────────────────────────────────────────────────────

def norm(text: str) -> str:
    """Lowercase, collapse whitespace."""
    if not text:
        return ""
    t = text.lower()
    t = t.replace('&amp;', '&').replace('ß', 'ss')
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def has(text: str, patterns: list) -> bool:
    for p in patterns:
        if re.search(p, text, re.IGNORECASE):
            return True
    return False


# ─── KEYWORD LISTS ────────────────────────────────────────────────────────────

# ── Hard EXCLUDE — if found in HEADLINE (or very early in extra when headline blank)
HARD_EXCLUDE_HEADLINE = [
    r'\bleiter\b',           r'\bleiterin\b',        r'\bleitung\b',
    r'\bhead of\b',          r'\bdirector\b',
    r'\bvp\b',               r'\bvice president\b',
    r'\bcpo\b',              r'\bchief\b',
    r'\beinkaufsleiter',     r'\beinkaufsleiterin',  r'\beinkaufsleitung',
    r'\bglobal head\b',      r'\bglobal procurement\b', r'\bglobal sourcing\b',
    r'\bprocurement director\b', r'\bpurchasing director\b',
    r'\bgeschäftsführer',    r'\bcoo\b',             r'\bceo\b',
    r'\bbereichsleiter',     r'\babteilungsleiter',
    r'\bniederlassungsleiter',
    r'\bprojektleiter\b',    r'\bprojektleiterin\b', # project leader, not procurement
    # Too junior
    r'\bstudent\b',          r'\bstudentin\b',
    r'\bpraktikant\b',       r'\bpraktikantin\b',
    r'\bazubi\b',            r'\bwerkstudent\b',     r'\bwerkstudentin\b',
    # Consultants/interim — not target hires
    r'\binterim\b',          r'\binterims\b',
    r'\bberater\b',          r'\bberaterin\b',
    r'\bself.employed\b',    r'\bfreelance\b',
    r'\bselbstständig\b',
    r'\binhaber\b',
    # Professors
    r'\bprofessor\b',        r'\bdozent\b',          r'\bdozentin\b',
    # Clearly non-procurement senior roles (detected in headline)
    r'\bgeschäftsleitung\b', r'\bgeschäftsinhaber\b',
    r'\bgruppenleiter\b',    r'\bteamleiter\b',      r'\bteamleiterin\b',
    r'\bteamleitung\b',
]

# ── Procurement keywords — presence required for any positive classification
PROCUREMENT_KW = [
    r'\beinkauf\b',
    r'\beinkäufer\b',
    r'\bbeschaffung\b',
    r'\bprocurement\b',
    r'\bpurchas',           # purchasing, purchaser
    r'\bsourcing\b',
    r'\bbuyer\b',
]

# ── Technical / engineering keywords
TECHNICAL_KW = [
    r'\bmaschinenbau\b',
    r'\bwirtschaftsingenieur',   # Wirtschaftsingenieur, -wesen
    r'\belektrotechnik\b',
    r'\bphysik\b',               # in degree context
    r'\bindustrial engineering\b',
    r'\bmechanical engineering\b',
    r'\bfertigungstechnik\b',
    r'\bproduktionstechnik\b',
    r'\bingenieur\b',            # general engineering
    r'\bingenieurwesen\b',
]

# ── Good mid-level procurement TITLE patterns in headline
GOOD_TITLE_HL = [
    r'\beinkäufer\b',
    r'\beinkauferin\b',
    r'\btechnischer einkäufer\b',
    r'\bstrategischer einkäufer\b',
    r'\boperativer einkäufer\b',
    r'\bprojekteinkäufer\b',
    r'\beinkaufsreferent\b',
    r'\breferent einkauf\b',
    r'\bfachreferent einkauf\b',
    r'\bprocurement manager\b',
    r'\bbeschaffungsmanager\b',
    r'\bprocurement specialist\b',
    r'\bprocurement engineer\b',
    r'\bstrategic buyer\b',
    r'\btechnischer einkauf\b',
    r'\bstrategischer einkauf\b',
    r'\boperativer einkauf\b',
    r'\bprojekteinkauf\b',
    r'\bsachbearbeiter.*einkauf\b',
    r'\beinkauf.*sachbearbeiter\b',
    r'\bmitarbeiter.*einkauf\b',
    r'\beinkauf.*mitarbeiter\b',
    r'\bprojektmanager.*einkauf\b',
    r'\bprojektmanager.*beschaffung\b',
    r'\bbeschaffung\b',          # standalone "Beschaffung" in headline
    r'\bbuyer\b',
    r'\bpurchaser\b',
    r'\bstrategic.*buyer\b',
    r'\bpurchasing manager\b',   # at non-senior level (no Director/Head/VP prefix)
    r'\bprocurement.*category\b',
    r'\bcategory.*manager.*procurement\b',
    r'\beinkauf\b',              # plain "Einkauf" in headline = direct role
    r'\bfachverantwortlich.*einkauf\b',
    r'\bprojekt.*einkauf\b',
    r'\bfachreferent.*einkauf\b',
    r'\bcoordinator.*procurement\b',
    r'\bprocurement.*coordinator\b',
]

# ── Patterns that push toward MAYBE (senior-ish but not hard exclude)
SENIOR_LEANING = [
    r'\bsenior\b',
    r'\bsr\.\b',
    r'\bglobal\b',
    r'\bmanager\b',              # "Manager" alone could be mid or senior
    r'\bgroup.*manager\b',
    r'\bcategory manager\b',
    r'\bteam manager\b',
]

# ── EXTRA-field: patterns that confirm current procurement job even when headline is vague
# (used only when headline has no direct procurement signal)
EXTRA_CURRENT_PROCUREMENT = [
    # Starts the extra field or appears as current job title in the first 200 chars
    r'^[^.]*\beinkauf\b',
    r'^[^.]*\bprocurement\b',
    r'^[^.]*\bbeschaffung\b',
    r'^[^.]*\bbuyer\b',
    r'^[^.]*\bpurchas',
    r'\beinkauf\b.*\bberufserfahrung\b',
]

BERLIN_KW = [r'\bberlin\b']


# ─── CLASSIFICATION ───────────────────────────────────────────────────────────

def classify(row: dict):
    """Return ('GOOD_FIT'|'MAYBE'|'EXCLUDE', berlin_bool)"""

    raw_headline = row.get('headline', '') or ''
    raw_company  = row.get('company',  '') or ''
    raw_location = row.get('location', '') or ''
    raw_extra    = row.get('extra',    '') or ''

    hl   = norm(raw_headline)
    co   = norm(raw_company)
    loc  = norm(raw_location)
    ex   = norm(raw_extra)
    all_ = ' '.join([hl, co, loc, ex])

    berlin = has(loc, BERLIN_KW) or 'berlin' in loc

    # ── Step 1: Hard exclude based on headline ────────────────────────────────
    if has(hl, HARD_EXCLUDE_HEADLINE):
        return ('EXCLUDE', berlin)

    # ── Step 2: Hard exclude on extra when headline signals senior/consultant ─
    # (catches people whose headline is vague but extra reveals they're Leiter etc.)
    extra_senior_signals = [
        r'\bleiter einkauf\b', r'\beinkaufsleiter\b', r'\bhead of purchasing\b',
        r'\bhead of procurement\b', r'\bdirector.*procurement\b',
        r'\bvice president.*procurement\b', r'\bvp.*einkauf\b',
        r'\bglobal head.*procurement\b', r'\bchief procurement\b',
        r'\binterim.*manager.*einkauf\b', r'\binterim.*einkauf\b',
        r'\bgeschäftsführer\b', r'\binhaber\b',
        r'\bwerkstudent\b', r'\bpraktikant\b', r'\bazubi\b',
    ]
    # Only apply extra-senior check when headline doesn't already have procurement
    if not has(hl, PROCUREMENT_KW):
        if has(ex[:300], extra_senior_signals):
            return ('EXCLUDE', berlin)

    # ── Step 3: Determine procurement signal ─────────────────────────────────
    # Primary: headline has procurement keyword
    hl_has_procurement = has(hl, PROCUREMENT_KW)

    # Secondary: company name has Einkauf/Maschinenbau AND extra starts with procurement
    # (person's headline = company name, actual role is in extra)
    ex_has_procurement = has(ex[:200], PROCUREMENT_KW)  # first ~200 chars = current role
    has_procurement = hl_has_procurement or ex_has_procurement

    if not has_procurement:
        return ('EXCLUDE', berlin)

    # ── Step 4: Technical background signal ──────────────────────────────────
    # Technical can appear anywhere in headline+extra (degree/background context)
    has_technical = has(hl, TECHNICAL_KW) or has(ex, TECHNICAL_KW) or has(co, TECHNICAL_KW)

    # ── Step 5: Good title in headline ───────────────────────────────────────
    hl_good_title = has(hl, GOOD_TITLE_HL)

    # ── Step 6: Senior-leaning signals ───────────────────────────────────────
    is_senior_leaning = has(hl, SENIOR_LEANING)

    # Extra quality checks: when headline is vague/blank but extra mentions procurement,
    # confirm extra-procurement is actually a JOB title, not just a passing mention
    if not hl_has_procurement and ex_has_procurement:
        # Require at least one clear procurement title word in early extra
        clear_current = has(ex[:300], [
            r'\beinkäufer\b', r'\bbeschaffung\b', r'\bprocurement\b',
            r'\bbuyer\b', r'\bpurchas', r'\bsourcing\b', r'\beinkauf\b',
        ])
        if not clear_current:
            return ('EXCLUDE', berlin)

    # ── Step 7: Final classification ─────────────────────────────────────────

    if has_procurement and has_technical:
        if hl_good_title and not is_senior_leaning:
            return ('GOOD_FIT', berlin)
        elif is_senior_leaning:
            return ('MAYBE', berlin)
        elif hl_has_procurement:
            # Headline has procurement but not a classic "Einkäufer" title
            # Still looks reasonable — GOOD if headline clearly focused on Einkauf
            if has(hl, [r'\beinkauf\b', r'\bbeschaffung\b', r'\bprocurement\b',
                        r'\bbuyer\b', r'\bpurchas', r'\bsourcing\b']):
                return ('GOOD_FIT', berlin)
            else:
                return ('MAYBE', berlin)
        else:
            # procurement signal only from extra, headline vague
            return ('MAYBE', berlin)
    elif has_procurement and not has_technical:
        # Procurement but no clear technical background: MAYBE
        if is_senior_leaning:
            return ('EXCLUDE', berlin)
        return ('MAYBE', berlin)
    else:
        return ('EXCLUDE', berlin)


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main():
    good_fits = []
    maybes    = []
    excludes  = []

    with open(INPUT_CSV, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            fit, berlin = classify(row)
            row['fit']    = fit
            row['berlin'] = berlin
            if fit == 'GOOD_FIT':
                good_fits.append(row)
            elif fit == 'MAYBE':
                maybes.append(row)
            else:
                excludes.append(row)

    fieldnames = ['name','headline','company','location','extra',
                  'linkedin_url','fit','berlin','search_query']

    with open(OUTPUT_GOOD, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader(); w.writerows(good_fits)

    with open(OUTPUT_MAYBE, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader(); w.writerows(maybes)

    # ── Excel ─────────────────────────────────────────────────────────────────
    excel_cols    = ['name','headline','company','location','extra','linkedin_url','berlin']
    excel_written = False

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        wb = openpyxl.Workbook()

        for sheet_name, rows in [('GOOD_FIT', good_fits), ('MAYBE', maybes)]:
            ws = wb.create_sheet(title=sheet_name)
            hdr_clr = "2E4057" if sheet_name == 'GOOD_FIT' else "5C6E7E"
            hfont = Font(bold=True, color="FFFFFF")
            hfill = PatternFill("solid", fgColor=hdr_clr)
            berlin_fill = PatternFill("solid", fgColor="D4EDDA")
            for ci, cn in enumerate(excel_cols, 1):
                c = ws.cell(row=1, column=ci, value=cn)
                c.font = hfont; c.fill = hfill
                c.alignment = Alignment(horizontal='center')
            for ri, row in enumerate(rows, 2):
                is_b = bool(row.get('berlin'))
                for ci, cn in enumerate(excel_cols, 1):
                    val = row.get(cn, '')
                    if cn == 'berlin':
                        val = 'YES' if val else ''
                    cell = ws.cell(row=ri, column=ci, value=val)
                    if is_b:
                        cell.fill = berlin_fill
            for ci, cn in enumerate(excel_cols, 1):
                maxw = max((len(str(r.get(cn,''))) for r in rows), default=len(cn))
                ws.column_dimensions[get_column_letter(ci)].width = min(max(maxw, len(cn)) + 2, 60)

        if 'Sheet' in wb.sheetnames:
            del wb['Sheet']
        wb.save(OUTPUT_EXCEL)
        excel_written = True
        print(f"Excel written: {OUTPUT_EXCEL}")

    except ImportError:
        try:
            import xlsxwriter
            workbook  = xlsxwriter.Workbook(OUTPUT_EXCEL)
            bold_g    = workbook.add_format({'bold':True,'bg_color':'#2E4057','font_color':'#FFFFFF'})
            bold_m    = workbook.add_format({'bold':True,'bg_color':'#5C6E7E','font_color':'#FFFFFF'})
            berlin_f  = workbook.add_format({'bg_color':'#D4EDDA'})
            normal_f  = workbook.add_format({})
            for sname, rows, hfmt in [('GOOD_FIT',good_fits,bold_g),('MAYBE',maybes,bold_m)]:
                ws = workbook.add_worksheet(sname)
                for ci, cn in enumerate(excel_cols):
                    ws.write(0, ci, cn, hfmt)
                for ri, row in enumerate(rows, 1):
                    fmt = berlin_f if row.get('berlin') else normal_f
                    for ci, cn in enumerate(excel_cols):
                        val = row.get(cn,'')
                        if cn == 'berlin': val = 'YES' if val else ''
                        ws.write(ri, ci, val, fmt)
            workbook.close()
            excel_written = True
            print(f"Excel written (xlsxwriter): {OUTPUT_EXCEL}")
        except ImportError:
            print("WARNING: Neither openpyxl nor xlsxwriter found. Install with: pip install openpyxl")

    # ── Summary ───────────────────────────────────────────────────────────────
    good_berlin  = sum(1 for r in good_fits if r['berlin'])
    maybe_berlin = sum(1 for r in maybes    if r['berlin'])
    total        = len(good_fits) + len(maybes) + len(excludes)

    print("\n" + "="*64)
    print("CLASSIFICATION RESULTS")
    print("="*64)
    print(f"Total rows processed : {total}")
    print(f"GOOD_FIT             : {len(good_fits):3d}  (Berlin: {good_berlin})")
    print(f"MAYBE                : {len(maybes):3d}  (Berlin: {maybe_berlin})")
    print(f"EXCLUDE              : {len(excludes):3d}")
    print()

    print("="*64)
    print("ALL GOOD_FIT CANDIDATES")
    print("="*64)
    for i, r in enumerate(good_fits, 1):
        btag = "  [BERLIN]" if r['berlin'] else ""
        print(f"\n{i:3d}. {r['name']}{btag}")
        print(f"     Headline : {r['headline']}")
        print(f"     Company  : {r['company']}")
        print(f"     Location : {r['location']}")
        print(f"     URL      : {r['linkedin_url']}")

    print()
    print(f"CSV GOOD_FIT : {OUTPUT_GOOD}")
    print(f"CSV MAYBE    : {OUTPUT_MAYBE}")
    if excel_written:
        print(f"EXCEL        : {OUTPUT_EXCEL}")


if __name__ == '__main__':
    main()
