#!/usr/bin/env python3
"""
Extract and normalize Assam tea auction marks, Trustea/VC certifications, ATEPFO/ATPPF
gardens, and existing pilot/audit/call-list intelligence into raw_marks_assam.csv.

Public sources (fetched politely with >=1.5s delay via --fetch, cached in sources/):
- https://assamteaxchange.com/marks.aspx (GTAC marks, estates, companies, Reg. No.)
- https://trustea.org/home/images/Verified_entities_list.pdf (Trustea verified entities)
- https://trustea.org/home/members/Member-Assam-Estates-Trustea-2.pdf (Trustea Assam Estates)
- https://trustea.org/home/members/Member-Assam-BLF-Trustea-2.pdf (Trustea Assam BLFs)
- https://trustea.org/home/members/Member-Assam-Estates-BLF.pdf (Trustea Assam Estates+BLFs)
- https://atepfo.in/pages/Garden_List (ATEPFO garden code list; fallback assam_garden_leads.csv)
- https://www.atppf.nic.in/gardens.html (ATPPF district/PO/PIN/garden code directory)

Repository pilot/audit sources:
- marketing/outreach/north-bengal-intelligence/sources/scribd/VC_entities_list_180723.pdf (2023 Trustea fallback)
- marketing/outreach/north-bengal-intelligence/sources/scribd/Final_Notice_to_all_registered_tea_planters.json (non-Assam filter)
- marketing/outreach/sep-2026-pilot/prospects.csv
- marketing/outreach/sep-2026-pilot/locked/Contacts Verified Golden List.xlsx
- marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-*.md (verified pilot phones & screened exclusions)
- marketing/outreach/filtered/assam_phone_audit_2026-11-20.csv
- marketing/outreach/send_ready/assam_verified_call_list.csv
- marketing/outreach/email-expansion-2026-10/already_contacted.csv
- marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.csv (read-only linking)

Outputs:
- marketing/outreach/assam-intelligence/data/raw_marks_assam.csv
"""

import argparse
import csv
import json
import os
import re
import time
from collections import Counter, defaultdict

import fitz  # PyMuPDF
import openpyxl
import requests
from bs4 import BeautifulSoup

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
SOURCES_DIR = os.path.join(REPO_ROOT, "marketing/outreach/assam-intelligence/sources")
DATA_DIR = os.path.join(REPO_ROOT, "marketing/outreach/assam-intelligence/data")
OUTPUT_FILE = os.path.join(DATA_DIR, "raw_marks_assam.csv")

REGISTRY_FILE = os.path.join(DATA_DIR, "Assam_Tea_Master_Registry.csv")
ATEPFO_FALLBACK_CSV = os.path.join(REPO_ROOT, "assam_garden_leads.csv")
VC_2023_PDF = os.path.join(
    REPO_ROOT, "marketing/outreach/north-bengal-intelligence/sources/scribd/VC_entities_list_180723.pdf"
)
FINAL_NOTICE_JSON = os.path.join(
    REPO_ROOT, "marketing/outreach/north-bengal-intelligence/sources/scribd/Final_Notice_to_all_registered_tea_planters.json"
)
PILOT_PROSPECTS_CSV = os.path.join(REPO_ROOT, "marketing/outreach/sep-2026-pilot/prospects.csv")
GOLDEN_LIST_XLSX = os.path.join(
    REPO_ROOT, "marketing/outreach/sep-2026-pilot/locked/Contacts Verified Golden List.xlsx"
)
PHONE_AUDIT_CSV = os.path.join(
    REPO_ROOT, "marketing/outreach/filtered/assam_phone_audit_2026-11-20.csv"
)
VERIFIED_CALL_CSV = os.path.join(
    REPO_ROOT, "marketing/outreach/send_ready/assam_verified_call_list.csv"
)
ALREADY_CONTACTED_CSV = os.path.join(
    REPO_ROOT, "marketing/outreach/email-expansion-2026-10/already_contacted.csv"
)

PUBLIC_SOURCES = [
    ("gtac_marks.html", "https://assamteaxchange.com/marks.aspx"),
    ("trustea_verified_entities.pdf", "https://trustea.org/home/images/Verified_entities_list.pdf"),
    ("trustea_member_assam_blf.pdf", "https://trustea.org/home/members/Member-Assam-BLF-Trustea-2.pdf"),
    ("trustea_member_assam_estates.pdf", "https://trustea.org/home/members/Member-Assam-Estates-Trustea-2.pdf"),
    ("trustea_member_assam_estates_blf.pdf", "https://trustea.org/home/members/Member-Assam-Estates-BLF.pdf"),
    ("atepfo_garden_list.html", "https://atepfo.in/pages/Garden_List"),
    ("atppf_gardens.html", "https://www.atppf.nic.in/gardens.html"),
]

USER_AGENT = "SarbaniAssociates-PublicResearch/1.0 (https://gardensuite.in)"
FETCH_DELAY_SEC = 1.6

DISTRICT_NORMALIZE = {
    "BAKSA": "Baksa",
    "BARPETA": "Barpeta",
    "BISWANATH": "Biswanath",
    "BONGAIGAON": "Bongaigaon",
    "CACHAR": "Cachar",
    "CHARAIDEO": "Charaideo",
    "DARRANG": "Darrang",
    "DHUBRI": "Dhubri",
    "DIBRUGARH": "Dibrugarh",
    "DIMA HASAO": "Dima Hasao",
    "GOALPARA": "Goalpara",
    "GOLAGHAT": "Golaghat",
    "GOLAGRAT": "Golaghat",
    "HAILAKANDI": "Hailakandi",
    "HAILAKAND I": "Hailakandi",
    "JORHAT": "Jorhat",
    "KAMRUP": "Kamrup",
    "KARBI ANGLONG": "Karbi Anglong",
    "KARIMGANJ": "Karimganj",
    "KOKRAJHAR": "Kokrajhar",
    "LAKHIMPUR": "Lakhimpur",
    "NORTH LAKHIMPUR": "Lakhimpur",
    "MANGALDAI": "Darrang",
    "MORIGAON": "Morigaon",
    "NAGAON": "Nagaon",
    "NALBARI": "Nalbari",
    "SIBSAGAR": "Sivasagar",
    "SIVASAGAR": "Sivasagar",
    "SIVSAGAR": "Sivasagar",
    "SONARI": "Charaideo",
    "SONITPUR": "Sonitpur",
    "TINSUKIA": "Tinsukia",
    "UDALGURI": "Udalguri",
}

ADJACENT_DISTRICTS = {
    frozenset({"Charaideo", "Sivasagar"}),
    frozenset({"Biswanath", "Sonitpur"}),
    frozenset({"Darrang", "Udalguri"}),
    frozenset({"Baksa", "Nalbari"}),
    frozenset({"Baksa", "Barpeta"}),
    frozenset({"Bongaigaon", "Kokrajhar"}),
    frozenset({"Bongaigaon", "Dhubri"}),
    frozenset({"Dibrugarh", "Tinsukia"}),
    frozenset({"Jorhat", "Golaghat"}),
    frozenset({"Cachar", "Hailakandi"}),
    frozenset({"Cachar", "Karimganj"}),
}

CURRENT_CLIENTS = {
    "CHOIBARI",
    "CHAPAR",
    "DOOLAHAT",
    "BAGRODIA",
    "HARISHPUR",
}

CONGLOMERATE_KEYWORDS = [
    "MCLEOD RUSSEL",
    "AMALGAMATED PLANTATIONS",
    "TATA CONSUMER",
    "TATA TEA",
    "GOODRICKE",
    "ANDREW YULE",
    "APEEJAY",
    "WARREN TEA",
    "JAMES WARREN",
    "ROSSELL",
    "DHUNSERI",
    "ASSAM COMPANY",
    "ASSAM CO",
    "JAYSHREE",
    "JAY SHREE",
    "GILLANDERS",
    "LUXMI TEA",
    "WILLIAMSON MAGOR",
    "CHAMONG",
    "GROB TEA",
    "PARRY AGRO",
    "M K SHAH",
    "MK SHAH",
    "M.K. SHAH",
    "JOKAI",
    "RYDAK",
    "B & A",
    "B&A LTD",
    "B AND A",
    "LIMTEX",
    "SAHARIA",
    "DIANA TEA",
    "DPG GROUP",
    "CAMELLIA",
]

NON_ASSAM_KEYWORDS = [
    "ARUNACHAL",
    "TRIPURA",
    "MEGHALAYA",
    "NAGALAND",
    "MIZORAM",
    "MANIPUR",
    "SIKKIM",
    "DARJEELING",
    "DOOARS",
    "JALPAIGURI",
    "SILIGURI",
    "KALIMPONG",
    "COOCHBEHAR",
    "WEST BENGAL",
    "TAMIL NADU",
    "NILGIRIS",
    "KERALA",
    "KANGRA",
    "HIMACHAL",
]

SPELLING_VARIANTS = {
    "PHUKENBARI": "PHUKANBARI",
    "PIPRATOLY": "PIPRATOLI",
    "SATISHPUR": "SATISPUR",
    "GHORONIA": "GHOORONIA",
    "SOROJINI": "SAROJINI",
    "BOKAHOLLA": "BOKAHOLA",
    "AENEKHAL": "AENAKHALL",
    "JALLALPORE": "JELLALPORE",
    "LUBAC": "LABAC",
    "BALLACHARRA": "BALACHERRA",
    "IRRINGMARA": "IRINGMARA",
    "IRRANGMARA": "IRINGMARA",
    "BINNAKANDHY": "BINNAKANDY",
    "CHANDYGHAT": "CHANDIGHAT",
    "DOLOOGRAAM": "DOOLOOGRAM",
    "DOLOGRAM": "DOOLOOGRAM",
    "GOOMBHIRA": "GOMBHIRA",
    "BUBRIGHAT": "BHUBRIGHAT",
    "MODONPORE": "MADANPORE",
    "MONIIERKHAL": "MONIERKHAL",
    "FATERNABAD": "FATEMABAD",
    "HATTIGORH": "HATTIGOR",
    "NAHARONI": "NAHORANI",
    "SUKERATING": "SOOKERATING",
    "DHOEDHAAM": "DHOEDAAM",
    "LALKOOJAN": "LATTAKOOJAN",
    "GILLAPUKRI": "GILLAPUKHRI",
    "ANANADABARI": "ANANDABARI",
    "BHUBENVALLEY": "BHUVANVALLEY",
    "BORPATHAR": "BORPATHER",
    "CHINCOORIA": "CHINCOORIE",
    "SEPHINJURIBHEEL": "SEPHINJURIBEEL",
    "LALLACHERRA": "LALACHERRA",
    "LALLAMOOKH": "LALAMOOKH",
    "JALLALNAGAR": "JALALNAGAR",
    "ISABHEEL": "ISSABHEEL",
    "BAJRUNGPUR": "BAJRANGPUR",
    "KOYAL": "KOYAH",
    "LOMGAL": "LONGAI",
    "LOMGAI": "LONGAI",
    "TINKHONG": "TINKONG",
    "SINGRIMATI": "SINGRIMARI",
    "ATTAREEKHATI": "ATTAREEKHAT",
    "CORRAMORA": "CORRAMORE",
    "AIDEOBARIE": "AIDEOBARI",
    "MONABARI": "MONABARIE",
    "DIRIAL": "DIROIAL",
    "BORENGAJULI": "BORENGAJULI",
    "DIMAKUSI": "DIMAKUCHI",
    "BHOOTEACHANG": "BHOOTEACHANG",
}

PILOT_RESEARCH_PHONES = {
    "PHUKANBARI": ("9706719317", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "LK": ("9101799542", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "UDALGURI": ("9954447408", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "SAROJINI": ("7002483957", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "GHOGRAJAN": ("7002833087", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "DURGAPUR": ("8638867855", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "PIPRATOLI": ("8043873875", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
}

RESEARCH_EXCLUSIONS = {
    "BIPINBAG": ("hold_or_duplicate", "Duplicate buying centre under Sudip Chandra Bagchi (Satispur T.E.)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "ANANDABARI": ("excluded_large_group_or_plc", "Saharia Group multi-estate network", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "DULIABAM": ("excluded_large_group_or_plc", "Amarawati Tea Co. Ltd. / Halmari group", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "SANTI": ("excluded_large_group_or_plc", "Dhunseri Tea & Industries Ltd. (public/conglomerate)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "MOUD": ("excluded_large_group_or_plc", "Lohia / Chamong group", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "RUKONG": ("hold_or_duplicate", "MCA lists company status as Amalgamated / Merged", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-08.md"),
    "ROMAI": ("excluded_large_group_or_plc", "Rossell India Limited", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "TARAJAN": ("excluded_large_group_or_plc", "Public limited company / Saharia group network", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "KAYANIBARI": ("excluded_below_50ha", "36.42 ha under tea (<50 ha minimum)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "SHYMURTI": ("excluded_below_50ha", "12 ha (<50 ha minimum)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-11.md"),
    "MANOJKUNJ": ("active_sales_discussion", "Active sales work in CRM tracker", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "NILIMA": ("active_sales_discussion", "Shares owner network with Manojkunj (active sales)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "BOCHAPATHAR": ("hold_or_duplicate", "Ownership dispute & shared multi-estate control", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "NANDANBAN": ("hold_or_duplicate", "Shares entity with Bochapathar (ownership dispute)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-09.md"),
    "BIJLIBARI": ("active_sales_discussion", "Negotiation in progress / pending call in CRM tracker", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-07.md"),
    "PARBOTIPUR": ("active_sales_discussion", "Negotiation / call pending in CRM tracker", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "PARBATIPUR": ("active_sales_discussion", "Negotiation / call pending in CRM tracker", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "TARINIPUR": ("active_sales_discussion", "Active negotiation / <50 ha in Parliament record", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "DIROIBAM": ("active_sales_discussion", "Active negotiation in CRM tracker", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "MAYAJAN": ("active_sales_discussion", "Active negotiation in CRM tracker", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "KAMINI": ("excluded_large_group_or_plc", "Sold to Lengrai Tea Limited (public company)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "DIKSAM": ("excluded_large_group_or_plc", "Public limited operating company", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "DIRAI": ("excluded_large_group_or_plc", "707.74 ha, far above mid-tier target band", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-05.md"),
    "DEAMOOLIE": ("excluded_large_group_or_plc", "James Warren Tea Limited (listed multi-estate)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "DHOEDHAAM": ("excluded_large_group_or_plc", "James Warren Tea Limited (listed multi-estate)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "DHOEDAAM": ("excluded_large_group_or_plc", "James Warren Tea Limited (listed multi-estate)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "DAISAJAN": ("excluded_large_group_or_plc", "Jokai group (405 ha, 753 workers)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "SAMDANG": ("excluded_large_group_or_plc", "M K Shah Exports group", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "SINGLIJAN": ("excluded_large_group_or_plc", "M K Shah Exports (7 estates, 1234 workers)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-04.md"),
    "TONGANAGAON": ("excluded_large_group_or_plc", "1250 ha, 1338 workers, multi-estate operator", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "KEYHUNG": ("excluded_large_group_or_plc", "McLeod Russel India Limited", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "BOGAPANI": ("excluded_large_group_or_plc", "McLeod Russel India Limited", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "DIROK": ("excluded_large_group_or_plc", "McLeod Russel India Limited", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-02.md"),
    "BOKEL": ("excluded_large_group_or_plc", "Jokai multi-estate portfolio", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-08-31.md"),
    "DAIMUKHIA": ("excluded_large_group_or_plc", "M K Shah Exports multi-estate operator", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-08-31.md"),
    "ROSEBERRY": ("excluded_large_group_or_plc", "M K Shah Exports multi-estate operator", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-08-31.md"),
    "MAHABIRBARI": ("excluded_large_group_or_plc", "Multi-estate tea group", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-07.md"),
    "HATIMARA": ("excluded_large_group_or_plc", "Multi-estate group (Warren / 3-estate network)", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-07.md"),
    "MONOHARPUR": ("excluded_large_group_or_plc", "Jalan / Durrung multi-estate group", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-11.md"),
    "NILMONI": ("excluded_large_group_or_plc", "Large multi-estate group", "marketing/outreach/sep-2026-pilot/RESEARCH_2026-09-11.md"),
}


def clean_ws(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def normalize_district(raw_dist):
    if not raw_dist:
        return ""
    d = clean_ws(raw_dist).upper()
    d = re.sub(r"[^A-Z\s]", " ", d)
    d = clean_ws(d)
    return DISTRICT_NORMALIZE.get(d, d.title() if d else "")


def norm_key(name):
    """Build a word-boundary-safe canonical key for tea estates and factories."""
    s = clean_ws(name).upper()
    s = re.sub(r"\([^)]*\)", " ", s)
    # Strip multi-letter abbreviations like T.E., T.G., M/S before punctuation removal
    s = re.sub(r"\b(?:T\.\s*E\.?|T\.\s*G\.?|M\s*/\s*S)\b", " ", s)
    # Strip trailing OCR footnote ' A' on Tea Board names (e.g. 'ACHABAM A', 'POWAI A')
    s = re.sub(r"(?<=[A-Z]{4})\s+A$", "", s)
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    tokens = s.split()
    stop_words = {
        "TEA", "ESTATE", "ERSTATE", "ESTATES", "GARDEN", "GARDENS", "FACTORY", "FACTORIES",
        "TE", "TG", "PVT", "LTD", "PRIVATE", "LIMITED", "LLP", "CO", "COMPANY",
        "INDUSTRY", "INDUSTRIES", "INDS", "STG", "STGS", "BLF", "SHG", "LTG",
        "AND", "THE", "OF", "MS", "UNIT", "PRODUCER", "ENTERPRISE", "ENTERPRISES",
        "PLANTATION", "PLANTATIONS", "AGRO", "PRODUCTS", "MANUFACTURING",
        "PROCESSING", "TRADING", "HOLDINGS", "MERCANTILE", "EXPORTS", "COOP", "SOCIETY",
    }
    core = [t for t in tokens if t not in stop_words]
    if not core:
        core = tokens
    joined = "".join(core)
    return SPELLING_VARIANTS.get(joined, joined)


def norm_phone(val):
    if val is None:
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    digits = re.sub(r"[^\d]", "", s)
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        digits = digits[1:]
    if len(digits) >= 8:
        return digits
    return ""


def normalize_reg_no(raw_reg):
    return clean_ws(raw_reg).replace("Reg. No.", "").strip().upper()


def extract_rc_token(reg_str):
    m = re.search(r"(?:NE/)?RC[-\s]*(\d+)", str(reg_str).upper())
    if m:
        return f"RC-{m.group(1)}"
    return ""


def normalize_atepfo_code(raw_code):
    s = clean_ws(raw_code).upper().replace("–", "-").replace("—", "-")
    m = re.match(r"^([A-Z]{1,2})\s*[-.\s]+\s*(\d+)$", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):03d}"
    return s


def districts_compatible(d1, d2):
    if not d1 or not d2:
        return True
    if d1 == d2:
        return True
    return frozenset({d1, d2}) in ADJACENT_DISTRICTS


def fetch_public_sources(force_fetch=False):
    os.makedirs(SOURCES_DIR, exist_ok=True)
    headers = {"User-Agent": USER_AGENT}
    fetched_any = False
    for fname, url in PUBLIC_SOURCES:
        dest = os.path.join(SOURCES_DIR, fname)
        if not force_fetch and os.path.exists(dest) and os.path.getsize(dest) > 0:
            continue
        if fetched_any:
            time.sleep(FETCH_DELAY_SEC)
        print(f"Fetching {url} -> {fname}")
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            f.write(resp.content)
        fetched_any = True


def load_non_assam_final_notice_keys(assam_keys):
    """Collect estate keys confirmed exclusively in non-Assam states (e.g. Arunachal, Tripura)."""
    non_assam = set()
    if not os.path.exists(FINAL_NOTICE_JSON):
        return non_assam
    with open(FINAL_NOTICE_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    for p in data.get("pages", []):
        for line in p.get("text", "").split("\n"):
            for st in ("ARUNACHAL PRADESH", "TRIPURA", "NAGALAND", "MEGHALAYA", "MIZORAM", "MANIPUR", "SIKKIM"):
                if st in line.upper():
                    part = re.split(st, line, flags=re.I)[0]
                    part = re.sub(r"^\d+\s+", "", part).strip()
                    # strip trailing reg_no token
                    part = re.sub(r"\s+[A-Z0-9\-\/&]+\s*$", "", part).strip()
                    k = norm_key(part)
                    if len(k) >= 4 and k not in assam_keys:
                        non_assam.add(k)
    return non_assam


def expand_trustea_cluster(vc_holder, estate_raw, marks_raw):
    """Split Trustea multi-estate cluster rows into individual estate entries."""
    est = clean_ws(estate_raw)
    if est == "#REF!":
        # Recover estate name from first mark or VC holder
        first_mark = clean_ws(re.split(r"[,;]+", marks_raw)[0]) if marks_raw else ""
        est = f"{first_mark} TEA ESTATE" if first_mark else vc_holder
        return [(est, marks_raw)]

    # Check if estate_raw is a comma-separated list of multiple estates (excluding ', FACTORY & STG')
    if "," in est and not re.search(r",\s*(?:FACTORY|STG|ESTATE\s*&\s*FACTORY)", est, re.I):
        parts = [clean_ws(p) for p in est.split(",") if clean_ws(p)]
        # Strip trailing '& FACTORIES' on last part
        if len(parts) >= 2:
            # Skip if it's just '<VC_HOLDER>, <ESTATE>'
            if norm_key(parts[0]) == norm_key(vc_holder):
                return [(parts[1], marks_raw)]
            expanded = []
            for p in parts:
                p_clean = re.sub(r"\s*&\s*FACTORIES$", "", p, flags=re.I).strip()
                if p_clean and p_clean.upper() not in {"FACTORY", "FACTORIES", "STG", "STGS"}:
                    expanded.append((p_clean, marks_raw))
            if len(expanded) >= 2:
                return expanded
    return [(est, marks_raw)]


def parse_trustea_verified_entities():
    """Parse 2025/2026 Trustea Verified_entities_list.pdf."""
    pdf_path = os.path.join(SOURCES_DIR, "trustea_verified_entities.pdf")
    doc = fitz.open(pdf_path)
    assam_rows = []
    non_assam_keys = {}
    for page in doc:
        for t in page.find_tables().tables:
            for row in t.extract():
                if not row or not row[0] or not row[0].strip().isdigit():
                    continue
                vc_holder = clean_ws(row[1]) if len(row) > 1 else ""
                estate = clean_ws(row[2]) if len(row) > 2 else ""
                state = clean_ws(row[3]).upper() if len(row) > 3 else ""
                marks = clean_ws(row[4]) if len(row) > 4 else ""
                issue_date = clean_ws(row[5]) if len(row) > 5 else ""
                if state == "ASSAM":
                    for sub_est, sub_marks in expand_trustea_cluster(vc_holder, estate, marks):
                        assam_rows.append({
                            "vc_holder": vc_holder,
                            "estate_name": sub_est,
                            "marks": sub_marks,
                            "issue_date": issue_date,
                            "source_url": "https://trustea.org/home/images/Verified_entities_list.pdf",
                        })
                else:
                    k = norm_key(estate)
                    if k:
                        non_assam_keys[k] = state
    return assam_rows, non_assam_keys


def parse_trustea_member_pdf(fname, source_url, default_type):
    """Parse Member-Assam-*.pdf using exact vector line boundaries."""
    pdf_path = os.path.join(SOURCES_DIR, fname)
    doc = fitz.open(pdf_path)
    col_bounds = [0, 51.9, 171.0, 307.0, 362.1, 412.9, 458.6, 528.8, 629.8, 900]
    rows = []
    for page in doc:
        drawings = page.get_drawings()
        ys = []
        for d in drawings:
            r = d["rect"]
            if r.height < 2 and r.width > 400:
                ys.append(round(r.y0, 1))
            elif r.width > 400 and r.height >= 2:
                ys.append(round(r.y0, 1))
                ys.append(round(r.y1, 1))
        ys = sorted(set(ys))
        clean_ys = []
        for y in ys:
            if not clean_ys or y - clean_ys[-1] > 3:
                clean_ys.append(y)
        words = page.get_text("words")
        for i in range(len(clean_ys) - 1):
            y_top, y_bot = clean_ys[i], clean_ys[i + 1]
            if y_bot - y_top < 8:
                continue
            row_words = [w for w in words if y_top <= (w[1] + w[3]) / 2 <= y_bot]
            if not row_words:
                continue
            cells = [[] for _ in range(9)]
            for w in sorted(row_words, key=lambda x: (round(x[1], 1), x[0])):
                cx = (w[0] + w[2]) / 2
                for c in range(9):
                    if col_bounds[c] <= cx < col_bounds[c + 1]:
                        cells[c].append(w[4])
                        break
            vals = [clean_ws(" ".join(c)) for c in cells]
            if vals[0].isdigit():
                vc_h = vals[1]
                for sub_est, sub_marks in expand_trustea_cluster(vc_h, vals[2], vals[8]):
                    rows.append({
                        "vc_holder": vc_h,
                        "estate_name": sub_est,
                        "leaf_mode": vals[3] or default_type,
                        "state": vals[4],
                        "certified_volume_mkg": vals[5],
                        "issue_date": vals[6],
                        "vc_number": vals[7].replace("TS- VC", "TS-VC"),
                        "marks": sub_marks,
                        "source_url": source_url,
                    })
    return rows


def parse_vc_2023_assam():
    """Cleanly parse Assam rows from 2023 Trustea VC_entities_list_180723.pdf by x-columns."""
    if not os.path.exists(VC_2023_PDF):
        return []
    doc = fitz.open(VC_2023_PDF)
    rows = []
    for pno in range(12, min(33, len(doc))):
        words = doc[pno].get_text("words")
        state_anchors = []
        for w in sorted(words, key=lambda x: x[1]):
            if 265 <= w[0] <= 308 and w[4].upper() in {"ASSAM", "WEST", "TAMIL", "KERALA", "TRIPURA"}:
                yc = (w[1] + w[3]) / 2
                state_anchors.append((yc, w[4].upper()))
        if not state_anchors:
            continue
        buckets = defaultdict(lambda: {"vc": [], "est": [], "marks": []})
        for w in sorted(words, key=lambda x: (round(x[1], 1), x[0])):
            if 265 <= w[0] <= 308:
                continue
            yc = (w[1] + w[3]) / 2
            best_idx = min(range(len(state_anchors)), key=lambda idx: abs(state_anchors[idx][0] - yc))
            if abs(state_anchors[best_idx][0] - yc) > 22:
                continue
            if state_anchors[best_idx][1] != "ASSAM":
                continue
            if w[0] < 135:
                buckets[best_idx]["vc"].append(w[4])
            elif w[0] < 270:
                buckets[best_idx]["est"].append(w[4])
            elif w[0] >= 308:
                buckets[best_idx]["marks"].append(w[4])
        for b in buckets.values():
            vc_h = clean_ws(" ".join(b["vc"]))
            est = clean_ws(" ".join(b["est"]))
            marks = clean_ws(" ".join(b["marks"]))
            if est and not re.search(r"NAME OF VC HOLDER", est, re.I):
                for sub_est, sub_marks in expand_trustea_cluster(vc_h, est, marks):
                    rows.append({
                        "vc_holder": vc_h,
                        "estate_name": sub_est,
                        "marks": sub_marks,
                        "source_url": VC_2023_PDF.replace(REPO_ROOT + os.sep, "").replace("\\", "/"),
                    })
    return rows


def parse_gtac_marks(non_assam_keys, non_assam_fn_keys):
    """Parse GTAC marks.aspx HTML table into unique units keyed by reg_no."""
    html_path = os.path.join(SOURCES_DIR, "gtac_marks.html")
    with open(html_path, "r", encoding="utf-8", errors="replace") as f:
        soup = BeautifulSoup(f.read(), "lxml")
    table = soup.find("table", id="contents_gvMarks")
    grouped = {}
    for tr in table.find_all("tr")[1:]:
        h6 = tr.find("h6")
        ps = [clean_ws(p.get_text(" ", strip=True)) for p in tr.find_all("p")]
        mark = clean_ws(h6.get_text(" ", strip=True)) if h6 else ""
        estate = ps[0] if len(ps) > 0 else ""
        company = ps[1] if len(ps) > 1 else ""
        reg_no = normalize_reg_no(ps[2]) if len(ps) > 2 else ""
        if not estate or not reg_no:
            continue
        if reg_no not in grouped:
            grouped[reg_no] = {
                "estate_name": estate,
                "owning_company": company,
                "reg_no": reg_no,
                "marks": [],
                "source_url": "https://assamteaxchange.com/marks.aspx",
            }
        if mark and mark not in grouped[reg_no]["marks"]:
            grouped[reg_no]["marks"].append(mark)
        if company and not grouped[reg_no]["owning_company"]:
            grouped[reg_no]["owning_company"] = company

    filtered = []
    skipped_non_assam = 0
    for g in grouped.values():
        combined_upper = f"{g['estate_name']} {g['owning_company']} {' '.join(g['marks'])}".upper()
        ek = norm_key(g["estate_name"])
        if any(kw in combined_upper for kw in NON_ASSAM_KEYWORDS):
            skipped_non_assam += 1
            continue
        if ek in non_assam_keys and non_assam_keys[ek] in {
            "ARUNACHAL PRAD", "ARUNACHAL PRADESH", "NAGALAND", "TRIPURA",
            "MEGHALAYA", "SIKKIM", "TAMIL NADU", "KERALA",
        }:
            skipped_non_assam += 1
            continue
        if ek in non_assam_fn_keys:
            skipped_non_assam += 1
            continue
        filtered.append(g)
    return filtered, skipped_non_assam


def parse_atepfo():
    """Parse ATEPFO garden list (live HTML preferred, fallback assam_garden_leads.csv)."""
    html_path = os.path.join(SOURCES_DIR, "atepfo_garden_list.html")
    rows = []
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8", errors="replace") as f:
            soup = BeautifulSoup(f.read(), "lxml")
        table = soup.find("table")
        if table:
            for tr in table.find_all("tr")[1:]:
                cols = [clean_ws(td.get_text(" ", strip=True)) for td in tr.find_all("td")]
                if len(cols) >= 3 and cols[1]:
                    rows.append({
                        "atepfo_code": normalize_atepfo_code(cols[1]),
                        "garden_name": cols[2],
                        "source_url": "https://atepfo.in/pages/Garden_List",
                    })
    if not rows and os.path.exists(ATEPFO_FALLBACK_CSV):
        with open(ATEPFO_FALLBACK_CSV, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows.append({
                    "atepfo_code": normalize_atepfo_code(r["garden_code"]),
                    "garden_name": clean_ws(r["garden_name"]),
                    "source_url": r.get("source_url") or "https://atepfo.in/pages/Garden_List",
                })
    return rows


def parse_atppf():
    """Parse atppf.nic.in/gardens.html for district, PO, PIN, and garden code."""
    html_path = os.path.join(SOURCES_DIR, "atppf_gardens.html")
    if not os.path.exists(html_path):
        return []
    with open(html_path, "r", encoding="utf-8", errors="replace") as f:
        soup = BeautifulSoup(f.read(), "lxml")
    entries = []
    for t in soup.find_all("table"):
        trs = t.find_all("tr")
        if len(trs) == 2 and "DISTRICT" in trs[0].get_text().upper():
            hdr_dist = normalize_district(
                re.sub(r"^DISTRICT\s*[:\-]+\s*", "", trs[0].get_text(" ", strip=True), flags=re.I)
            )
            td = trs[1].find("td")
            if not td:
                continue
            for br in td.find_all("br"):
                br.replace_with("\n")
            raw_lines = [clean_ws(l) for l in td.get_text("\n").split("\n") if clean_ws(l)]
            # Rejoin lines broken mid-code (e.g. "Bazarang Tea MFG. CO. (Tea Factory), E -" + "235")
            lines = []
            for l in raw_lines:
                if lines and (lines[-1].endswith("-") or re.match(r"^\d{1,4}$", l)):
                    lines[-1] = clean_ws(lines[-1] + " " + l)
                else:
                    lines.append(l)

            cur = None
            for l in lines:
                if re.match(r"^P\.?O\.?\s*[\-–—:]", l, re.I):
                    if cur:
                        cur["post_office"] = re.sub(r"^P\.?O\.?\s*[\-–—:]+\s*", "", l, flags=re.I).strip()
                elif re.match(r"^Pin\.?(?:\s*[\-–—:]|\s+\d)", l, re.I):
                    if cur:
                        m = re.search(r"(\d{6})", l)
                        if m:
                            cur["pin_code"] = m.group(1)
                elif re.match(r"^Dist(?:rict)?\.?\s*(?:[:\-]+|[A-Z])", l, re.I):
                    if cur:
                        d_val = re.sub(r"^Dist(?:rict)?\.?\s*[:\-]*\s*", "", l, flags=re.I).strip()
                        cur["district"] = normalize_district(d_val) or hdr_dist
                        entries.append(cur)
                        cur = None
                else:
                    if cur:
                        entries.append(cur)
                    m = re.match(
                        r"^(.*?)[,.\s]+([A-Za-z]{1,2}\s*[-–—.\s]+\s*\d+|ID\s*[-–—]\s*\d+|t\s*[-–—]\s*\d+)(?:\s*\(.*\))?\s*$",
                        l,
                    )
                    if m:
                        g_name = m.group(1).strip(" ,.")
                        g_code = normalize_atepfo_code(m.group(2))
                        if g_code.startswith("ID-"):
                            g_code = "D-" + g_code[3:]
                        elif g_code.startswith("T-"):
                            g_code = "C-" + g_code[2:]
                    else:
                        g_name = l
                        g_code = ""
                    cur = {
                        "garden_name": g_name,
                        "atepfo_code": g_code,
                        "post_office": "",
                        "pin_code": "",
                        "district": hdr_dist,
                        "source_url": "https://www.atppf.nic.in/gardens.html",
                    }
            if cur:
                entries.append(cur)
    return entries


def infer_unit_type(name, trustea_mode="", has_gtac=False):
    u = name.upper()
    if trustea_mode == "BLF":
        return "Bought Leaf Factory (BLF)"
    if trustea_mode == "ESTATE+BL":
        return "Estate + BLF"
    if trustea_mode == "ESTATE":
        return "Organized Estate"
    if any(k in u for k in ["BLF", "BOUGHT LEAF", "CHA UDYOG", "TEA FACTORY", "TEA INDUSTRY", "TEA INDUSTRIES", "TEA PROCESSOR"]):
        if not any(k in u for k in ["TEA ESTATE", "T.E.", "T.E ", "TEAGARDEN", "TEA GARDEN"]):
            return "Bought Leaf Factory (BLF)"
        return "Estate + BLF"
    if any(k in u for k in ["TEA ESTATE", "TEA GARDEN", "T.E", "T.G"]):
        return "Organized Estate"
    if has_gtac:
        return "Tea Unit / Factory (GTAC)"
    return "Organized Estate"


def check_conglomerate(text):
    u = str(text or "").upper()
    for kw in CONGLOMERATE_KEYWORDS:
        if kw in u:
            return kw
    return ""


def main():
    parser = argparse.ArgumentParser(description="Extract Assam marks, Trustea, ATEPFO, and pilot/audit sources.")
    parser.add_argument("--fetch", action="store_true", help="Re-fetch public live sources politely (>=1.5s delay)")
    args = parser.parse_args()

    fetch_public_sources(force_fetch=args.fetch)

    # 1. Load canonical registry (read-only) for linking
    reg_rows = []
    reg_by_key = defaultdict(list)
    reg_by_rc = {}
    assam_known_keys = set()
    with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            reg_rows.append(r)
            k = norm_key(r["name"])
            if k:
                reg_by_key[k].append(r)
                assam_known_keys.add(k)
            rc = extract_rc_token(r.get("reg_no", ""))
            if rc:
                reg_by_rc[rc] = r

    atepfo_rows = parse_atepfo()
    atppf_rows = parse_atppf()
    for r in atepfo_rows + atppf_rows:
        k = norm_key(r["garden_name"])
        if k:
            assam_known_keys.add(k)

    # 2. Parse live/cached public sources
    vc_assam, non_assam_keys = parse_trustea_verified_entities()
    non_assam_fn_keys = load_non_assam_final_notice_keys(assam_known_keys)
    member_blf = parse_trustea_member_pdf(
        "trustea_member_assam_blf.pdf",
        "https://trustea.org/home/members/Member-Assam-BLF-Trustea-2.pdf",
        "BLF",
    )
    member_estates = parse_trustea_member_pdf(
        "trustea_member_assam_estates.pdf",
        "https://trustea.org/home/members/Member-Assam-Estates-Trustea-2.pdf",
        "ESTATE",
    )
    member_est_blf = parse_trustea_member_pdf(
        "trustea_member_assam_estates_blf.pdf",
        "https://trustea.org/home/members/Member-Assam-Estates-BLF.pdf",
        "ESTATE+BL",
    )
    vc_2023_rows = parse_vc_2023_assam()
    gtac_units, skipped_non_assam = parse_gtac_marks(non_assam_keys, non_assam_fn_keys)

    records = {}
    key_index = defaultdict(list)
    rc_index = {}
    atepfo_index = {}

    def make_rec(rec_key, name):
        return {
            "unit_key": rec_key,
            "estate_name": clean_ws(name),
            "unit_type": "",
            "owning_company": "",
            "owning_company_source": "",
            "decision_maker": "",
            "decision_maker_role": "",
            "district": "",
            "district_source": "",
            "post_office": "",
            "pin_code": "",
            "hectares": "",
            "certified_volume_mkg": "",
            "marks": [],
            "gtac_reg_no": "",
            "atepfo_code": "",
            "trustea_vc_no": "",
            "trustea_issue_date": "",
            "trustea_leaf_mode": "",
            "phone": "",
            "phone_verification_status": "none",
            "phone_source": "",
            "email": "",
            "email_verification_status": "none",
            "exclusion_status": "unreviewed",
            "exclusion_reason": "",
            "calling_status": "",
            "matched_registry_sl": "",
            "matched_registry_name": "",
            "matched_registry_district": "",
            "match_confidence": "",
            "state": "Assam",
            "sources": [],
            "source_urls": [],
        }

    def add_source(rec, src_tag, url):
        if src_tag and src_tag not in rec["sources"]:
            rec["sources"].append(src_tag)
        if url:
            for u in str(url).split("|"):
                u = u.strip()
                if u and u not in rec["source_urls"]:
                    rec["source_urls"].append(u)

    def add_marks(rec, marks_str):
        for m in re.split(r"[,;]+", str(marks_str or "")):
            m = clean_ws(m)
            if m and m not in rec["marks"]:
                rec["marks"].append(m)

    def is_estate_word(name):
        u = name.upper()
        return any(w in u for w in ["ESTATE", "T.E", "GARDEN", "T.G"])

    def find_or_create(name, district="", rc_token="", atepfo_code="", strict_rc=False):
        nk = norm_key(name)
        dist = normalize_district(district)
        if rc_token and rc_token in rc_index:
            return records[rc_index[rc_token]]
        if atepfo_code and atepfo_code in atepfo_index:
            return records[atepfo_index[atepfo_code]]

        candidates = key_index.get(nk, [])
        # When strict_rc is set (GTAC), avoid merging onto a record with a DIFFERENT GTAC reg_no
        if strict_rc and rc_token:
            eligible = [
                ck for ck in candidates
                if not records[ck]["gtac_reg_no"] or extract_rc_token(records[ck]["gtac_reg_no"]) == rc_token
            ]
        else:
            eligible = candidates

        if eligible:
            if dist:
                for ck in eligible:
                    if records[ck]["district"] == dist:
                        return records[ck]
                for ck in eligible:
                    if not records[ck]["district"] or districts_compatible(records[ck]["district"], dist):
                        return records[ck]
            else:
                # Prefer estate-to-estate match if multiple eligible share base name
                want_est = is_estate_word(name)
                for ck in eligible:
                    if is_estate_word(records[ck]["estate_name"]) == want_est:
                        return records[ck]
                return records[eligible[0]]

        if strict_rc and rc_token:
            rec_key = f"{nk}__{rc_token}"
        elif dist:
            rec_key = f"{nk}__{dist.upper()}"
        else:
            rec_key = nk
        if rec_key in records:
            rec_key = f"{rec_key}__{len(records) + 1}"
        rec = make_rec(rec_key, name)
        if dist:
            rec["district"] = dist
        records[rec_key] = rec
        key_index[nk].append(rec_key)
        if rc_token:
            rc_index[rc_token] = rec_key
        if atepfo_code:
            atepfo_index[atepfo_code] = rec_key
        return rec

    # --- Step A: Pilot prospects.csv ---
    if os.path.exists(PILOT_PROSPECTS_CSV):
        with open(PILOT_PROSPECTS_CSV, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = clean_ws(r["estate_name"])
                dist = normalize_district(r["district"])
                rec = find_or_create(name, district=dist)
                add_source(rec, "sep2026_pilot_prospects", r.get("account_source_urls", ""))
                add_source(rec, "sep2026_pilot_prospects", "marketing/outreach/sep-2026-pilot/prospects.csv")
                if r.get("ownership") and "unverified" not in r["ownership"].lower():
                    rec["owning_company"] = clean_ws(r["ownership"])
                    rec["owning_company_source"] = "sep2026_pilot_prospects"
                dm = clean_ws(f"{r.get('contact_first_name', '')} {r.get('contact_last_name', '')}")
                if dm:
                    rec["decision_maker"] = dm
                    rec["decision_maker_role"] = clean_ws(r.get("contact_title", ""))
                if dist:
                    rec["district"] = dist
                    rec["district_source"] = "sep2026_pilot_prospects"
                loc = clean_ws(r.get("location", ""))
                pin_m = re.search(r"\b(\d{6})\b", loc)
                if pin_m and not rec["pin_code"]:
                    rec["pin_code"] = pin_m.group(1)
                if loc and not rec["post_office"]:
                    rec["post_office"] = loc
                if r.get("hectares"):
                    rec["hectares"] = clean_ws(r["hectares"])

                email = clean_ws(r.get("contact_email", ""))
                if email:
                    rec["email"] = email
                    ext_st = clean_ws(r.get("external_validation_status", ""))
                    ext_sub = clean_ws(r.get("external_validation_substatus", ""))
                    snov_st = clean_ws(r.get("snov_status", ""))
                    if ext_st == "invalid" or snov_st == "Invalid":
                        rec["email_verification_status"] = "invalid_do_not_use"
                    elif ext_st == "safe" and ext_sub == "deliverable" and snov_st == "Valid":
                        rec["email_verification_status"] = "external_safe_deliverable_and_snov_valid"
                    elif ext_st == "safe" and ext_sub == "deliverable":
                        rec["email_verification_status"] = f"external_safe_deliverable_snov_{snov_st or 'unchecked'}"
                    elif snov_st == "Valid":
                        rec["email_verification_status"] = "snov_valid"
                    else:
                        rec["email_verification_status"] = "unverified"

                if r.get("current_client") == "Yes":
                    rec["exclusion_status"] = "current_client"
                    rec["exclusion_reason"] = "Current client in sep-2026-pilot/prospects.csv"
                elif r.get("active_sales_discussion") == "Yes":
                    rec["exclusion_status"] = "active_sales_discussion"
                    rec["exclusion_reason"] = "Active sales discussion in CRM / sep-2026-pilot/prospects.csv"
                elif r.get("corporate_review") == "Fail":
                    rec["exclusion_status"] = "excluded_large_group_or_plc"
                    rec["exclusion_reason"] = clean_ws(r.get("notes", ""))[:200]
                elif r.get("suppressed") == "Yes":
                    rec["exclusion_status"] = "suppressed"
                    rec["exclusion_reason"] = "Suppressed in sep-2026-pilot/prospects.csv"
                elif r.get("corporate_review") == "Pass":
                    rec["exclusion_status"] = "eligible_or_candidate"

    # --- Step B: Verified call list ---
    if os.path.exists(VERIFIED_CALL_CSV):
        with open(VERIFIED_CALL_CSV, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = clean_ws(r.get("unit") or r.get("estate"))
                dist = normalize_district(r.get("district", ""))
                rec = find_or_create(name, district=dist)
                add_source(rec, "assam_verified_call_list", r.get("source_url", ""))
                add_source(rec, "assam_verified_call_list", r.get("estate_source_url", ""))
                if r.get("published_business") and not rec["owning_company"]:
                    rec["owning_company"] = clean_ws(r["published_business"])
                    rec["owning_company_source"] = "assam_verified_call_list"
                ph = norm_phone(r.get("phone", ""))
                if ph:
                    rec["phone"] = ph
                    rec["phone_verification_status"] = "verified_public_business_line"
                    rec["phone_source"] = clean_ws(r.get("source_url", ""))
                if dist and not rec["district"]:
                    rec["district"] = dist
                    rec["district_source"] = "assam_verified_call_list"
                rec["calling_status"] = "call_list"
                if rec["exclusion_status"] == "unreviewed":
                    rec["exclusion_status"] = "eligible_or_candidate"

    # --- Step C: Phone audit ---
    if os.path.exists(PHONE_AUDIT_CSV):
        with open(PHONE_AUDIT_CSV, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                est_raw = clean_ws(r.get("estate", ""))
                unit_pub = clean_ws(r.get("auction_or_published_unit", ""))
                name = unit_pub if (unit_pub and len(unit_pub) < len(est_raw)) else est_raw
                dist = normalize_district(r.get("supported_district") or r.get("registry_district"))
                rc_tok = extract_rc_token(r.get("identity_reference", ""))
                rec = find_or_create(name, district=dist, rc_token=rc_tok)
                add_source(rec, "assam_phone_audit_20261120", "marketing/outreach/filtered/assam_phone_audit_2026-11-20.csv")
                for col in ["district_source", "identity_source", "reason_source"]:
                    u = clean_ws(r.get(col, ""))
                    if u.startswith("http"):
                        add_source(rec, "assam_phone_audit_20261120", u)
                pub_op = clean_ws(r.get("published_operator", ""))
                if pub_op and not rec["owning_company"]:
                    rec["owning_company"] = pub_op
                    rec["owning_company_source"] = "assam_phone_audit_20261120"
                if r.get("identity_reference") and "RC-" in r["identity_reference"].upper() and not rec["gtac_reg_no"]:
                    rec["gtac_reg_no"] = clean_ws(r["identity_reference"]).upper()
                if rc_tok:
                    rc_index[rc_tok] = rec["unit_key"]
                if r.get("supported_district") and not rec["district_source"]:
                    rec["district"] = normalize_district(r["supported_district"])
                    rec["district_source"] = clean_ws(r.get("district_source", "")) or "assam_phone_audit_20261120"
                cs = clean_ws(r.get("calling_status", ""))
                if cs:
                    rec["calling_status"] = cs
                reason = clean_ws(r.get("reason", ""))
                if cs == "excluded_group" and rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate"}:
                    rec["exclusion_status"] = "excluded_large_group_or_plc"
                    rec["exclusion_reason"] = reason
                elif cs == "active_sales" and rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate"}:
                    rec["exclusion_status"] = "active_sales_discussion"
                    rec["exclusion_reason"] = reason
                elif cs in {"hold_account", "hold_identity", "duplicate"} and rec["exclusion_status"] == "unreviewed":
                    rec["exclusion_status"] = "hold_or_duplicate"
                    rec["exclusion_reason"] = reason
                elif cs == "follow_up_only" and rec["exclusion_status"] == "unreviewed":
                    rec["exclusion_status"] = "follow_up_only"
                    rec["exclusion_reason"] = reason

    # --- Step D: GTAC Marks (prioritize units with 'ESTATE' first so they claim registry links cleanly) ---
    gtac_sorted = sorted(gtac_units, key=lambda x: (0 if is_estate_word(x["estate_name"]) else 1, x["reg_no"]))
    for g in gtac_sorted:
        rc_tok = extract_rc_token(g["reg_no"])
        rec = find_or_create(g["estate_name"], rc_token=rc_tok, strict_rc=True)
        add_source(rec, "gtac_marks", g["source_url"])
        add_marks(rec, ", ".join(g["marks"]))
        if g["reg_no"] and not rec["gtac_reg_no"]:
            rec["gtac_reg_no"] = g["reg_no"]
        if rc_tok:
            rc_index[rc_tok] = rec["unit_key"]
        if g["owning_company"] and not rec["owning_company"]:
            rec["owning_company"] = g["owning_company"]
            rec["owning_company_source"] = "gtac_marks"

    # --- Step E: Trustea Member PDFs & Verified Entities ---
    for m_list, src_tag in [
        (member_estates, "trustea_member_estates"),
        (member_blf, "trustea_member_blf"),
        (member_est_blf, "trustea_member_estates_blf"),
    ]:
        for row in m_list:
            rec = find_or_create(row["estate_name"])
            add_source(rec, src_tag, row["source_url"])
            add_marks(rec, row["marks"])
            if row["vc_holder"] and not rec["owning_company"]:
                rec["owning_company"] = row["vc_holder"]
                rec["owning_company_source"] = src_tag
            if row["leaf_mode"]:
                rec["trustea_leaf_mode"] = row["leaf_mode"]
            if row["certified_volume_mkg"] and not rec["certified_volume_mkg"]:
                rec["certified_volume_mkg"] = row["certified_volume_mkg"]
            if row["vc_number"] and not rec["trustea_vc_no"]:
                rec["trustea_vc_no"] = row["vc_number"]
            if row["issue_date"] and not rec["trustea_issue_date"]:
                rec["trustea_issue_date"] = row["issue_date"]

    for row in vc_assam:
        rec = find_or_create(row["estate_name"])
        add_source(rec, "trustea_verified_2025", row["source_url"])
        add_marks(rec, row["marks"])
        if row["vc_holder"] and not rec["owning_company"]:
            rec["owning_company"] = row["vc_holder"]
            rec["owning_company_source"] = "trustea_verified_2025"
        if row["issue_date"]:
            rec["trustea_issue_date"] = row["issue_date"]

    for row in vc_2023_rows:
        nk = norm_key(row["estate_name"])
        if nk in key_index:
            rec = records[key_index[nk][0]]
            add_source(rec, "trustea_vc_2023", row["source_url"])
            add_marks(rec, row["marks"])
            if row["vc_holder"] and not rec["owning_company"]:
                rec["owning_company"] = row["vc_holder"]
                rec["owning_company_source"] = "trustea_vc_2023"

    # --- Step F: ATPPF & ATEPFO ---
    for row in atppf_rows:
        rec = find_or_create(row["garden_name"], district=row["district"], atepfo_code=row["atepfo_code"])
        add_source(rec, "atppf_gardens", row["source_url"])
        if row["atepfo_code"]:
            rec["atepfo_code"] = row["atepfo_code"]
            atepfo_index[row["atepfo_code"]] = rec["unit_key"]
        if row["district"] and not rec["district"]:
            rec["district"] = row["district"]
            rec["district_source"] = "atppf_gardens"
        if row["post_office"] and not rec["post_office"]:
            rec["post_office"] = row["post_office"]
        if row["pin_code"] and not rec["pin_code"]:
            rec["pin_code"] = row["pin_code"]

    for row in atepfo_rows:
        rec = find_or_create(row["garden_name"], atepfo_code=row["atepfo_code"])
        add_source(rec, "atepfo_garden_list", row["source_url"])
        if row["atepfo_code"] and not rec["atepfo_code"]:
            rec["atepfo_code"] = row["atepfo_code"]
            atepfo_index[row["atepfo_code"]] = rec["unit_key"]

    # --- Step G: Dibrugarh Golden List & Pilot Research Phones/Exclusions ---
    if os.path.exists(GOLDEN_LIST_XLSX):
        wb = openpyxl.load_workbook(GOLDEN_LIST_XLSX, read_only=True, data_only=True)
        ws = wb["Sheet1"]
        for row in list(ws.iter_rows(values_only=True))[2:]:
            if not row or not row[1]:
                continue
            g_name = clean_ws(row[1])
            tot_bigha = row[4] if len(row) > 4 else None
            phone_val = norm_phone(row[5] if len(row) > 5 else None)
            corp_status = clean_ws(row[6] if len(row) > 6 else "")
            parent_notes = clean_ws(row[7] if len(row) > 7 else "")

            rec = find_or_create(g_name, district="Dibrugarh")
            add_source(rec, "sep2026_golden_list", "marketing/outreach/sep-2026-pilot/locked/Contacts Verified Golden List.xlsx")
            if not rec["district"]:
                rec["district"] = "Dibrugarh"
                rec["district_source"] = "sep2026_golden_list"
            if isinstance(tot_bigha, (int, float)) and tot_bigha > 0 and not rec["hectares"]:
                rec["hectares"] = f"{tot_bigha * 0.13378:.2f}"
            if phone_val and not rec["phone"]:
                rec["phone"] = phone_val
                if rec["calling_status"] == "historical_only":
                    rec["phone_verification_status"] = "historical_needs_corroboration"
                else:
                    rec["phone_verification_status"] = "crm_or_historical_needs_reverification"
                rec["phone_source"] = "marketing/outreach/sep-2026-pilot/locked/Contacts Verified Golden List.xlsx"

            if corp_status == "Existing Client (Do Not Reach Out)":
                rec["exclusion_status"] = "current_client"
                rec["exclusion_reason"] = parent_notes or "Existing GardenSuite client"
            elif corp_status == "Active Discussion (Do Not Contact Cold)" and rec["exclusion_status"] != "current_client":
                rec["exclusion_status"] = "active_sales_discussion"
                rec["exclusion_reason"] = parent_notes or "Active sales discussion in CRM"
            elif corp_status == "Large Chain (Do Not Reach Out)" and rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate"}:
                rec["exclusion_status"] = "excluded_large_group_or_plc"
                rec["exclusion_reason"] = parent_notes or "Large multi-estate chain"

    for nk, (ph, src_doc) in PILOT_RESEARCH_PHONES.items():
        if nk in key_index:
            rec = records[key_index[nk][0]]
            if not rec["phone"] or rec["phone"] == ph:
                rec["phone"] = ph
                rec["phone_verification_status"] = "pilot_research_verified"
                rec["phone_source"] = src_doc
            add_source(rec, "sep2026_research_md", src_doc)

    for nk, (ex_status, ex_reason, src_doc) in RESEARCH_EXCLUSIONS.items():
        if nk in key_index:
            for rk in key_index[nk]:
                rec = records[rk]
                add_source(rec, "sep2026_research_md", src_doc)
                if rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate", "follow_up_only"}:
                    rec["exclusion_status"] = ex_status
                    rec["exclusion_reason"] = ex_reason

    if os.path.exists(ALREADY_CONTACTED_CSV):
        with open(ALREADY_CONTACTED_CSV, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                nk = norm_key(r.get("estate_name", ""))
                if nk in key_index:
                    for rk in key_index[nk]:
                        rec = records[rk]
                        add_source(rec, "email_expansion_already_contacted", "marketing/outreach/email-expansion-2026-10/already_contacted.csv")
                        if rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate"}:
                            rec["exclusion_status"] = "already_contacted_sep2026"
                            rec["exclusion_reason"] = clean_ws(r.get("detail", ""))

    # --- Step H: Exclusions, Unit Types & Registry Linking ---
    for rk, rec in records.items():
        nk = norm_key(rec["estate_name"])
        if any(cl == nk or nk.startswith(cl) for cl in CURRENT_CLIENTS):
            rec["exclusion_status"] = "current_client"
            if not rec["exclusion_reason"]:
                rec["exclusion_reason"] = "Matches current GardenSuite client list in AGENTS.md"

        congl = check_conglomerate(rec["owning_company"]) or check_conglomerate(rec["estate_name"])
        if congl and rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate"}:
            rec["exclusion_status"] = "excluded_large_group_or_plc"
            rec["exclusion_reason"] = f"Matched conglomerate/group keyword: {congl}"

        rec["unit_type"] = infer_unit_type(
            rec["estate_name"],
            trustea_mode=rec["trustea_leaf_mode"],
            has_gtac=("gtac_marks" in rec["sources"]),
        )

        rc_tok = extract_rc_token(rec["gtac_reg_no"])
        matched_reg = None
        match_conf = "new_unit_not_in_registry"
        if rc_tok and rc_tok in reg_by_rc:
            matched_reg = reg_by_rc[rc_tok]
            match_conf = "exact_reg_no"
        elif nk in reg_by_key:
            cands = reg_by_key[nk]
            # Avoid matching a standalone BLF/factory to an Organized Estate when an Estate sibling exists
            if len(key_index.get(nk, [])) > 1 and not is_estate_word(rec["estate_name"]):
                pass
            elif len(cands) == 1:
                matched_reg = cands[0]
                match_conf = "exact_name"
            else:
                for c in cands:
                    if rec["district"] and normalize_district(c["district"]) == rec["district"]:
                        matched_reg = c
                        match_conf = "exact_name_district"
                        break
                if not matched_reg and rec["district"]:
                    for c in cands:
                        if districts_compatible(normalize_district(c["district"]), rec["district"]):
                            matched_reg = c
                            match_conf = "exact_name_adjacent_district"
                            break
                if not matched_reg:
                    matched_reg = cands[0]
                    match_conf = "ambiguous_name_multi_district"

        if matched_reg:
            rec["matched_registry_sl"] = matched_reg["sl"]
            rec["matched_registry_name"] = matched_reg["name"]
            rec["matched_registry_district"] = matched_reg["district"]
            rec["match_confidence"] = match_conf
            if not rec["district"] and matched_reg["district"]:
                rec["district"] = normalize_district(matched_reg["district"])
                rec["district_source"] = "Assam_Tea_Master_Registry"
            reg_congl = check_conglomerate(matched_reg.get("company", ""))
            if reg_congl and rec["exclusion_status"] in {"unreviewed", "eligible_or_candidate"}:
                rec["exclusion_status"] = "excluded_large_group_or_plc"
                rec["exclusion_reason"] = f"Registry company matches conglomerate: {reg_congl}"
        else:
            rec["match_confidence"] = match_conf
            if "gtac_marks" in rec["sources"] and len(rec["sources"]) == 1 and rec["gtac_reg_no"].startswith("NE/RC"):
                rec["state"] = "Assam_or_NE_unconfirmed"

    def sort_key(r):
        sl_val = int(r["matched_registry_sl"]) if r["matched_registry_sl"].isdigit() else 999999
        return (sl_val, r["estate_name"].upper())

    out_rows = sorted(records.values(), key=sort_key)

    fieldnames = [
        "unit_key", "estate_name", "unit_type", "owning_company", "owning_company_source",
        "decision_maker", "decision_maker_role", "district", "district_source",
        "post_office", "pin_code", "hectares", "certified_volume_mkg",
        "marks", "gtac_reg_no", "atepfo_code", "trustea_vc_no", "trustea_issue_date",
        "phone", "phone_verification_status", "phone_source",
        "email", "email_verification_status",
        "exclusion_status", "exclusion_reason", "calling_status",
        "matched_registry_sl", "matched_registry_name", "matched_registry_district", "match_confidence",
        "state", "sources", "source_urls",
    ]

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in out_rows:
            row_out = dict(r)
            row_out["marks"] = ", ".join(r["marks"])
            row_out["sources"] = "; ".join(r["sources"])
            row_out["source_urls"] = "|".join(r["source_urls"])
            row_out.pop("trustea_leaf_mode", None)
            writer.writerow(row_out)

    print(f"Wrote {len(out_rows)} normalized records to {OUTPUT_FILE}")
    print(f"Skipped non-Assam GTAC rows: {skipped_non_assam}")
    print(f"Matched to existing 736-unit registry: {sum(1 for r in out_rows if r['matched_registry_sl'])}")
    print(f"New units not in 736-unit registry  : {sum(1 for r in out_rows if not r['matched_registry_sl'])}")
    print(f"With owning_company                 : {sum(1 for r in out_rows if r['owning_company'])}")
    print(f"With decision_maker                 : {sum(1 for r in out_rows if r['decision_maker'])}")
    print(f"With marks                          : {sum(1 for r in out_rows if r['marks'])}")
    print(f"With gtac_reg_no                    : {sum(1 for r in out_rows if r['gtac_reg_no'])}")
    print(f"With atepfo_code                    : {sum(1 for r in out_rows if r['atepfo_code'])}")
    print(f"With district                       : {sum(1 for r in out_rows if r['district'])}")
    print(f"With phone                          : {sum(1 for r in out_rows if r['phone'])}")
    print(f"With email                          : {sum(1 for r in out_rows if r['email'])}")
    print("Unit types     :", dict(Counter(r["unit_type"] for r in out_rows)))
    print("Exclusion flags:", dict(Counter(r["exclusion_status"] for r in out_rows)))


if __name__ == "__main__":
    main()
