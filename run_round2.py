#!/usr/bin/env python3
"""
Round 2 full pipeline — one script to run everything:
  1. Scrape Google (regional + new categories)
  2. Save full CSV
  3. Filter → GOOD_FIT / MAYBE (dedup against round 1)
  4. Export Excel with colour-coded regions

Run with:
    python run_round2.py
"""

import csv
import glob
import os
import re
from pathlib import Path

import src.scrape_google as scrape
import src.save_candidates as save


# ─── SEARCH QUERIES ───────────────────────────────────────────────────────────

regions = '("Berlin" OR "Brandenburg" OR "Sachsen" OR "Sachsen-Anhalt" OR "Hamburg" OR "Mecklenburg-Vorpommern")'
lang    = '("Deutsch" OR "German C1" OR "German C2")'

SEARCH_QUERIES = [
    # ── Einkauf/Beschaffung + tech + Regionen ─────────────────────────────────
    f'site:linkedin.com/in LinkedIn "Einkauf" "Maschinenbau" {regions}',
    f'site:linkedin.com/in LinkedIn "Beschaffung" "Maschinenbau" {regions}',
    f'site:linkedin.com/in LinkedIn "Einkauf" "Wirtschaftsingenieur" {regions}',
    f'site:linkedin.com/in LinkedIn "Beschaffung" "Wirtschaftsingenieur" {regions}',
    f'site:linkedin.com/in LinkedIn "Einkauf" "Elektrotechnik" {regions}',
    f'site:linkedin.com/in LinkedIn "Beschaffung" "Elektrotechnik" {regions}',
    # ── Automotive (VW Zwickau, BMW Leipzig, Porsche Leipzig) ─────────────────
    f'site:linkedin.com/in LinkedIn "Einkauf" "Automotive" {regions}',
    f'site:linkedin.com/in LinkedIn "Beschaffung" "Automotive" {regions}',
    f'site:linkedin.com/in LinkedIn "Procurement" "Automotive" {regions}',
    # ── Luft- und Raumfahrt (Airbus Hamburg, MTU, ILR Berlin) ─────────────────
    f'site:linkedin.com/in LinkedIn "Einkauf" "Luft- und Raumfahrt" {regions}',
    f'site:linkedin.com/in LinkedIn "Procurement" "Aerospace" {regions}',
    # ── Medizintechnik (Berlin, Hamburg) ──────────────────────────────────────
    f'site:linkedin.com/in LinkedIn "Einkauf" "Medizintechnik" {regions}',
    f'site:linkedin.com/in LinkedIn "Beschaffung" "Medizintechnik" {regions}',
    # ── Lieferantenmanagement ─────────────────────────────────────────────────
    f'site:linkedin.com/in LinkedIn "Lieferantenmanagement" "Maschinenbau" {regions}',
    f'site:linkedin.com/in LinkedIn "Lieferantenmanagement" "Einkauf" {regions}',
    # ── Specific mid-level titles + Regionen ──────────────────────────────────
    f'site:linkedin.com/in LinkedIn "Strategischer Einkäufer" {regions}',
    f'site:linkedin.com/in LinkedIn "Projekteinkäufer" {regions}',
    f'site:linkedin.com/in LinkedIn "Einkaufsreferent" {regions}',
    f'site:linkedin.com/in LinkedIn "Technischer Einkäufer" {regions}',
    # ── Supply Chain + Einkauf ────────────────────────────────────────────────
    f'site:linkedin.com/in LinkedIn "Supply Chain" "Einkauf" {regions}',
    # ── Verfahrenstechnik / Chemie (Hamburg, Sachsen) ─────────────────────────
    f'site:linkedin.com/in LinkedIn "Einkauf" "Verfahrenstechnik" {regions}',
    f'site:linkedin.com/in LinkedIn "Beschaffung" "Chemie" {regions}',
    # ── Berlin deep-dive ──────────────────────────────────────────────────────
    f'site:linkedin.com/in LinkedIn "Einkauf" "Maschinenbau" "Berlin" {lang}',
    f'site:linkedin.com/in LinkedIn "Strategischer Einkäufer" "Berlin"',
    f'site:linkedin.com/in LinkedIn "Einkauf" "Berlin" "Wirtschaftsingenieur"',
    f'site:linkedin.com/in LinkedIn "Procurement" "Berlin" "Engineering"',
]


# ─── FILTER HELPERS ───────────────────────────────────────────────────────────

def norm(text):
    if not text:
        return ""
    t = text.lower().replace('&amp;', '&').replace('ß', 'ss')
    return re.sub(r'\s+', ' ', t).strip()


def has(text, patterns):
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


HARD_EXCLUDE_HEADLINE = [
    r'\bleiter\b', r'\bleiterin\b', r'\bleitung\b',
    r'\bhead of\b', r'\bdirector\b',
    r'\bvp\b', r'\bvice president\b',
    r'\bcpo\b', r'\bchief\b',
    r'\beinkaufsleiter', r'\beinkaufsleiterin', r'\beinkaufsleitung',
    r'\bglobal head\b', r'\bglobal procurement\b', r'\bglobal sourcing\b',
    r'\bprocurement director\b', r'\bpurchasing director\b',
    r'\bgeschäftsführer', r'\bcoo\b', r'\bceo\b',
    r'\bbereichsleiter', r'\babteilungsleiter',
    r'\bniederlassungsleiter',
    r'\bprojektleiter\b', r'\bprojektleiterin\b',
    r'\bstudent\b', r'\bstudentin\b',
    r'\bpraktikant\b', r'\bpraktikantin\b',
    r'\bazubi\b', r'\bwerkstudent\b', r'\bwerkstudentin\b',
    r'\bintern\b',
    r'\binterim\b', r'\binterims\b',
    r'\bberater\b', r'\bberaterin\b',
    r'\bself.employed\b', r'\bfreelance\b', r'\bselbstständig\b',
    r'\binhaber\b',
    r'\bprofessor\b', r'\bdozent\b', r'\bdozentin\b',
    r'\bgeschäftsleitung\b', r'\bgeschäftsinhaber\b',
    r'\bgruppenleiter\b', r'\bteamleiter\b', r'\bteamleiterin\b', r'\bteamleitung\b',
]

PROCUREMENT_KW = [
    r'\beinkauf\b', r'\beinkäufer\b', r'\bbeschaffung\b',
    r'\bprocurement\b', r'\bpurchas', r'\bsourcing\b',
    r'\bbuyer\b', r'\blieferantenmanagement\b',
]

TECHNICAL_KW = [
    r'\bmaschinenbau\b', r'\bwirtschaftsingenieur',
    r'\belektrotechnik\b', r'\bphysik\b',
    r'\bindustrial engineering\b', r'\bmechanical engineering\b',
    r'\bfertigungstechnik\b', r'\bproduktionstechnik\b',
    r'\bingenieur\b', r'\bingenieurwesen\b',
    r'\bverfahrenstechnik\b', r'\bchemieingenieur',
    r'\baerospace\b', r'\bluft.und.raumfahrt\b',
    r'\bmedizintechnik\b', r'\bautomotive\b',
]

GOOD_TITLE_HL = [
    r'\beinkäufer\b', r'\beinkauferin\b',
    r'\btechnischer einkäufer\b', r'\bstrategischer einkäufer\b',
    r'\boperativer einkäufer\b', r'\bprojekteinkäufer\b',
    r'\beinkaufsreferent\b', r'\breferent einkauf\b',
    r'\bprocurement manager\b', r'\bbeschaffungsmanager\b',
    r'\bprocurement specialist\b', r'\bprocurement engineer\b',
    r'\bstrategic buyer\b', r'\btechnischer einkauf\b',
    r'\bstrategischer einkauf\b', r'\boperativer einkauf\b',
    r'\bprojekteinkauf\b',
    r'\bsachbearbeiter.*einkauf\b', r'\beinkauf.*sachbearbeiter\b',
    r'\bmitarbeiter.*einkauf\b', r'\beinkauf.*mitarbeiter\b',
    r'\bbeschaffung\b', r'\bbuyer\b', r'\bpurchaser\b',
    r'\bstrategic.*buyer\b', r'\bpurchasing manager\b',
    r'\beinkauf\b', r'\blieferantenmanagement\b',
    r'\bcoordinator.*procurement\b', r'\bprocurement.*coordinator\b',
]

SENIOR_LEANING = [
    r'\bsenior\b', r'\bsr\.\b', r'\bglobal\b',
    r'\bmanager\b', r'\bcategory manager\b',
]

EXTRA_SENIOR = [
    r'\bleiter einkauf\b', r'\beinkaufsleiter\b',
    r'\bhead of purchasing\b', r'\bhead of procurement\b',
    r'\bdirector.*procurement\b', r'\bglobal head.*procurement\b',
    r'\binhaber\b', r'\bwerkstudent\b', r'\bpraktikant\b',
    r'\bazubi\b', r'\bintern\b',
]

BERLIN_KW   = [r'\bberlin\b']
HAMBURG_KW  = [r'\bhamburg\b']
EAST_KW     = [r'\bbrandenburg\b', r'\bsachsen\b', r'\bsachsen-anhalt\b',
               r'\bmecklenburg\b', r'\bvorpommern\b', r'\bmagdeburg\b',
               r'\bdresden\b', r'\bleipzig\b', r'\brostock\b',
               r'\bschwerin\b', r'\bpotsdam\b', r'\bcottbus\b',
               r'\bhalle\b', r'\bchemnitz\b', r'\berfurt\b']


def classify(row):
    hl  = norm(row.get('headline', '') or '')
    co  = norm(row.get('company',  '') or '')
    loc = norm(row.get('location', '') or '')
    ex  = norm(row.get('extra',    '') or '')

    if has(loc, BERLIN_KW):
        region = 'Berlin'
    elif has(loc, HAMBURG_KW):
        region = 'Hamburg'
    elif has(loc, EAST_KW):
        region = 'Ost/Nord'
    else:
        region = ''

    if has(hl, HARD_EXCLUDE_HEADLINE):
        return 'EXCLUDE', region

    hl_has_proc = has(hl, PROCUREMENT_KW)
    if not hl_has_proc and has(ex[:300], EXTRA_SENIOR):
        return 'EXCLUDE', region

    ex_has_proc  = has(ex[:200], PROCUREMENT_KW)
    has_proc     = hl_has_proc or ex_has_proc
    if not has_proc:
        return 'EXCLUDE', region

    if not hl_has_proc and ex_has_proc:
        if not has(ex[:300], [r'\beinkäufer\b', r'\bbeschaffung\b', r'\bprocurement\b',
                               r'\bbuyer\b', r'\bpurchas', r'\bsourcing\b', r'\beinkauf\b']):
            return 'EXCLUDE', region

    has_tech        = has(hl, TECHNICAL_KW) or has(ex, TECHNICAL_KW) or has(co, TECHNICAL_KW)
    hl_good_title   = has(hl, GOOD_TITLE_HL)
    is_senior       = has(hl, SENIOR_LEANING)

    if has_proc and has_tech:
        if hl_good_title and not is_senior:
            return 'GOOD_FIT', region
        elif is_senior:
            return 'MAYBE', region
        elif hl_has_proc:
            if has(hl, [r'\beinkauf\b', r'\bbeschaffung\b', r'\bprocurement\b',
                        r'\bbuyer\b', r'\bpurchas', r'\bsourcing\b', r'\blieferantenmanagement\b']):
                return 'GOOD_FIT', region
            return 'MAYBE', region
        return 'MAYBE', region
    elif has_proc:
        if is_senior:
            return 'EXCLUDE', region
        return 'MAYBE', region
    return 'EXCLUDE', region


# ─── EXCEL EXPORT ─────────────────────────────────────────────────────────────

EXCEL_COLS = ['name', 'headline', 'company', 'location', 'extra', 'linkedin_url', 'region']
REGION_COLORS = {'Berlin': 'C8E6C9', 'Hamburg': 'BBDEFB', 'Ost/Nord': 'FFF9C4', '': 'FFFFFF'}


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
                region    = row.get('region', '')
                row_color = REGION_COLORS.get(region, 'FFFFFF')
                row_fill  = PatternFill('solid', fgColor=row_color) if region else None
                for ci, cn in enumerate(EXCEL_COLS, 1):
                    cell = ws.cell(row=ri, column=ci, value=row.get(cn, ''))
                    if row_fill:
                        cell.fill = row_fill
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
    print(f"ROUND 2 — {len(SEARCH_QUERIES)} Queries × max. 10 Seiten")
    print('='*64)
    candidates = scrape.scrape_google(SEARCH_QUERIES, max_pages=10)

    # ── 2. Save full CSV ───────────────────────────────────────────────────────
    save.save_candidates(candidates)

    # ── 3. Load existing URLs (round 1) for dedup ─────────────────────────────
    existing_urls = set()
    round1_csv = BASE / 'candidates_20260325-114859.csv'
    if round1_csv.exists():
        with open(round1_csv, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                url = row.get('linkedin_url', '').strip()
                if url:
                    existing_urls.add(url)
        print(f"\nDedup: {len(existing_urls)} URLs aus Runde 1 werden übersprungen.")

    # ── 4. Filter ──────────────────────────────────────────────────────────────
    good_fits, maybes, excludes, skipped = [], [], [], 0

    for row in candidates:
        url = row.get('linkedin_url', '').strip()
        if url in existing_urls:
            skipped += 1
            continue
        fit, region = classify(row)
        row['fit']    = fit
        row['region'] = region
        if fit == 'GOOD_FIT':
            good_fits.append(row)
        elif fit == 'MAYBE':
            maybes.append(row)
        else:
            excludes.append(row)

    # ── 5. Save filtered CSVs ─────────────────────────────────────────────────
    fieldnames = ['name', 'headline', 'company', 'location', 'extra',
                  'linkedin_url', 'fit', 'region', 'search_query']

    out_good  = BASE / 'candidates_r2_good.csv'
    out_maybe = BASE / 'candidates_r2_maybe.csv'
    out_excel = BASE / 'candidates_r2_filtered.xlsx'

    with open(out_good, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader(); w.writerows(good_fits)

    with open(out_maybe, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader(); w.writerows(maybes)

    write_excel(good_fits, maybes, out_excel)

    # ── 6. Summary ────────────────────────────────────────────────────────────
    berlin_good  = sum(1 for r in good_fits if r.get('region') == 'Berlin')
    hamburg_good = sum(1 for r in good_fits if r.get('region') == 'Hamburg')
    east_good    = sum(1 for r in good_fits if r.get('region') == 'Ost/Nord')
    berlin_maybe = sum(1 for r in maybes    if r.get('region') == 'Berlin')
    total = len(good_fits) + len(maybes) + len(excludes)

    print(f"\n{'='*64}")
    print("ERGEBNIS RUNDE 2")
    print('='*64)
    print(f"Übersprungen (Duplikate Runde 1) : {skipped}")
    print(f"Neue Profile analysiert          : {total}")
    print(f"GOOD_FIT  : {len(good_fits):3d}  (Berlin: {berlin_good}, Hamburg: {hamburg_good}, Ost/Nord: {east_good})")
    print(f"MAYBE     : {len(maybes):3d}  (Berlin: {berlin_maybe})")
    print(f"EXCLUDE   : {len(excludes):3d}")

    print(f"\n{'='*64}")
    print("GOOD_FIT KANDIDATEN — RUNDE 2")
    print('='*64)
    for i, r in enumerate(good_fits, 1):
        tag = f"  [{r['region']}]" if r.get('region') else ""
        print(f"\n{i:3d}. {r['name']}{tag}")
        print(f"     Headline : {r['headline']}")
        print(f"     Company  : {r['company']}")
        print(f"     Location : {r['location']}")
        print(f"     URL      : {r['linkedin_url']}")

    print(f"\nDateien:")
    print(f"  CSV GOOD_FIT : {out_good}")
    print(f"  CSV MAYBE    : {out_maybe}")
    print(f"  Excel        : {out_excel}")
