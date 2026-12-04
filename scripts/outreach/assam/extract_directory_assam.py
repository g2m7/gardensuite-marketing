#!/usr/bin/env python3
"""
Extract official Assam tea estate directory records from public government sources:
1. Tea Board of India - Tea Directory Assam (172 pages, 761 estates)
   https://www.teaboard.gov.in/pdf/notice/Tea%20Directory-Assam.pdf
2. Tea Tribes Welfare Directorate, Govt. of Assam - District-wise Tea Garden List
   https://ttwd.assam.gov.in/information-and-services/list-tea-garden-assam

Outputs:
- marketing/outreach/assam-intelligence/data/raw_directory_assam.csv
- marketing/outreach/assam-intelligence/data/raw_ttwd_assam.csv
"""

import argparse
import csv
import os
import re
import ssl
import time
import urllib.request
from collections import Counter

import fitz
from bs4 import BeautifulSoup

TEABOARD_DIR_URL = "https://www.teaboard.gov.in/pdf/notice/Tea%20Directory-Assam.pdf"
TTWD_LIST_URL = "https://ttwd.assam.gov.in/information-and-services/list-tea-garden-assam"

SOURCES_DIR = "marketing/outreach/assam-intelligence/sources"
DATA_DIR = "marketing/outreach/assam-intelligence/data"

PDF_PATH = os.path.join(SOURCES_DIR, "Tea_Directory_Assam.pdf")
TTWD_HTML_PATH = os.path.join(SOURCES_DIR, "ttwd_list_tea_garden_assam.html")
OUTPUT_DIR_CSV = os.path.join(DATA_DIR, "raw_directory_assam.csv")
OUTPUT_TTWD_CSV = os.path.join(DATA_DIR, "raw_ttwd_assam.csv")

USER_AGENT = "Mozilla/5.0 (compatible; GardenSuiteResearch/1.0; +https://gardensuite.in)"
FETCH_DELAY_SECONDS = 1.6

EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9][a-z0-9.\-]*\.[a-z]{2,}$")

# Known-TLD allowlist rejects merged-text artefacts such as "menokatea.comakiroy"; typo domains are rejected, never fixed.
KNOWN_TLDS = {
    "com", "net", "org", "in", "edu", "gov", "info", "biz", "co", "us", "uk", "io", "me",
    "nic", "ac", "mil", "int", "asia", "tv", "cc", "ws", "name", "pro", "tech", "online",
    "site", "store", "app", "dev", "xyz", "de", "fr", "au", "ca", "sg", "ae", "np", "bt",
    "bd", "lk", "nl", "ch", "jp", "cn", "it", "es", "ru", "za", "ke",
}
TYPO_DOMAINS = {"indiatines.com", "indiatime.com", "gamil.com", "gmial.com", "gmai.com", "yaho.com", "hotmai.com", "rediffmai.com"}

REGIONS = {
    "Dibrugarh": "Upper Assam",
    "Tinsukia": "Upper Assam",
    "Sivasagar": "Upper Assam",
    "Charaideo": "Upper Assam",
    "Jorhat": "Upper Assam",
    "Golaghat": "Upper Assam",
    "Sonitpur": "Central Assam",
    "Biswanath": "Central Assam",
    "Nagaon": "Central Assam",
    "Morigaon": "Central Assam",
    "Karbi Anglong": "Central Assam",
    "Dima Hasao": "Central Assam",
    "Darrang": "Lower Assam",
    "Udalguri": "Lower Assam",
    "Baksa": "Lower Assam",
    "Kamrup": "Lower Assam",
    "Lakhimpur": "Lower Assam",
    "Dhemaji": "Upper Assam",
    "Bongaigaon": "Lower Assam",
    "Dhubri": "Lower Assam",
    "Goalpara": "Lower Assam",
    "Kokrajhar": "Lower Assam",
    "Cachar": "Barak Valley",
    "Hailakandi": "Barak Valley",
    "Karimganj": "Barak Valley",
}

DISTRICT_ALIASES = {
    "DIBRUGARH": "Dibrugarh",
    "DIBRUGRAH": "Dibrugarh",
    "DIBRUAGARH": "Dibrugarh",
    "DIBRUGAR": "Dibrugarh",
    "TINSUKIA": "Tinsukia",
    "TINSUKHIA": "Tinsukia",
    "TINUSKIA": "Tinsukia",
    "SIVASAGAR": "Sivasagar",
    "SIVSAGAR": "Sivasagar",
    "SIBSAGAR": "Sivasagar",
    "SHIBSAGAR": "Sivasagar",
    "SIBVSAGAR": "Sivasagar",
    "SUVSAGAR": "Sivasagar",
    "CHARAIDEO": "Charaideo",
    "JORHAT": "Jorhat",
    "JOHRAT": "Jorhat",
    "GOLAGHAT": "Golaghat",
    "GOLGHAT": "Golaghat",
    "GALAGHAT": "Golaghat",
    "SONITPUR": "Sonitpur",
    "SINITPUR": "Sonitpur",
    "SONITPPUR": "Sonitpur",
    "TEZPUR": "Sonitpur",
    "BISWANATH": "Biswanath",
    "BISHWANATH": "Biswanath",
    "NAGAON": "Nagaon",
    "NAGOAN": "Nagaon",
    "NOWGONG": "Nagaon",
    "NAOGAON": "Nagaon",
    "MORIGAON": "Morigaon",
    "MARIGAON": "Morigaon",
    "KARBI ANGLONG": "Karbi Anglong",
    "KARBI-ANGLONG": "Karbi Anglong",
    "KARBIANGLONG": "Karbi Anglong",
    "DIMA HASAO": "Dima Hasao",
    "NORTH CACHAR HILLS": "Dima Hasao",
    "N.C. HILLS": "Dima Hasao",
    "NC HILLS": "Dima Hasao",
    "DARRANG": "Darrang",
    "MANGALDAI": "Darrang",
    "UDALGURI": "Udalguri",
    "UDALAGURI": "Udalguri",
    "BAKSA": "Baksa",
    "BASKA": "Baksa",
    "KAMRUP": "Kamrup",
    "GUWAHATI": "Kamrup",
    "LAKHIMPUR": "Lakhimpur",
    "NORTH LAKHIMPUR": "Lakhimpur",
    "NORTH LAKHIMPORE": "Lakhimpur",
    "N. LAKHIMPUR": "Lakhimpur",
    "DHEMAJI": "Dhemaji",
    "BONGAIGAON": "Bongaigaon",
    "DHUBRI": "Dhubri",
    "GOALPARA": "Goalpara",
    "KOKRAJHAR": "Kokrajhar",
    "CACHAR": "Cachar",
    "SILCHAR": "Cachar",
    "HAILAKANDI": "Hailakandi",
    "HAILKANDI": "Hailakandi",
    "KARIMGANJ": "Karimganj",
    "KORIMGANJ": "Karimganj",
    "KARIMGUNJ": "Karimganj",
    "SRIBHUMI": "Karimganj",
}

PO_TO_DISTRICT = {
    "TENGAKHAT": "Dibrugarh",
    "NAHARKATIA": "Dibrugarh",
    "NAOHALIA": "Dibrugarh",
    "NAMRUP": "Dibrugarh",
    "MORAN": "Dibrugarh",
    "PANITOLA": "Dibrugarh",
    "HOOGRIJAN": "Tinsukia",
    "BORHAPJAN": "Tinsukia",
    "DOOMDOOMA": "Tinsukia",
    "DOOM DOOMA": "Tinsukia",
    "DIGBOI": "Tinsukia",
    "PENGAREE": "Tinsukia",
    "PENGARE": "Tinsukia",
    "MARGHERITA": "Tinsukia",
    "KHARIKATIA": "Jorhat",
    "MARIANI": "Jorhat",
    "TITABAR": "Jorhat",
    "BADLIPUR": "Golaghat",
    "BADLIPAR": "Golaghat",
    "KOOMTAI": "Golaghat",
    "SONARI": "Charaideo",
    "SAPEKHATI": "Charaideo",
    "BORHAT": "Charaideo",
    "MORANHAT": "Charaideo",
    "BORGANG": "Biswanath",
    "BEHALI": "Biswanath",
    "SOOTEA": "Biswanath",
    "B. CHARIALI": "Biswanath",
    "BISWANATH CHARIALI": "Biswanath",
    "JAKHALABANDHA": "Nagaon",
    "MISA": "Nagaon",
    "KALIABOR": "Nagaon",
    "MENOKA": "Baksa",
}

HQ_CITY_PATTERNS = [
    (r"\b(KOLKATA|CALCUTTA|KOL)\b", "Kolkata"),
    (r"\b(GUWAHATI|GAUHATI|GHY)\b", "Guwahati"),
    (r"\bDIBRUGARH\b", "Dibrugarh"),
    (r"\bTINSUKIA\b", "Tinsukia"),
    (r"\bJORHAT\b", "Jorhat"),
    (r"\bSILCHAR\b", "Silchar"),
    (r"\bGOLAGHAT\b", "Golaghat"),
    (r"\b(SIVASAGAR|SIVSAGAR|SIBSAGAR)\b", "Sivasagar"),
    (r"\bTEZPUR\b", "Tezpur"),
    (r"\bSONITPUR\b", "Sonitpur"),
    (r"\b(NAGAON|NOWGONG)\b", "Nagaon"),
    (r"\bKARIMGANJ\b", "Karimganj"),
    (r"\bHAILAKANDI\b", "Hailakandi"),
    (r"\b(NORTH\s+LAKHIMPUR|LAKHIMPUR)\b", "Lakhimpur"),
    (r"\bMORAN\b", "Moran"),
    (r"\bDOOM\s*DOOMA\b", "Doom Dooma"),
    (r"\bNAHARKATIA\b", "Naharkatia"),
    (r"\bMARGHERITA\b", "Margherita"),
    (r"\bSILIGURI\b", "Siliguri"),
    (r"\bNEW\s+DELHI|DELHI\b", "New Delhi"),
    (r"\bMUMBAI\b", "Mumbai"),
    (r"\bCHENNAI\b", "Chennai"),
    (r"\bBANGALORE|BENGALURU\b", "Bengaluru"),
    (r"\bJAIPUR\b", "Jaipur"),
    (r"\bDIMAPUR\b", "Dimapur"),
]


def fetch_url(url: str, dest_path: str, refresh: bool = False) -> None:
    """Download a public URL politely when missing or when refresh is requested."""
    if os.path.exists(dest_path) and not refresh:
        return
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    print(f"[fetch] Downloading {url} -> {dest_path}")
    with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
        data = resp.read()
    with open(dest_path, "wb") as f:
        f.write(data)
    print(f"[fetch] Saved {len(data):,} bytes")
    time.sleep(FETCH_DELAY_SECONDS)


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def clean_key(name: str) -> str:
    s = str(name or "").upper()
    s = re.sub(r"\b(TEA ESTATE|TEA GARDEN|T\.E\.?|T\.G\.?|TE|TG|ESTATE|GARDEN)\b", "", s)
    return re.sub(r"[^A-Z0-9]", "", s)


def normalize_district(raw: str) -> str:
    if not raw:
        return ""
    up = clean_ws(raw).upper()
    if up in DISTRICT_ALIASES:
        return DISTRICT_ALIASES[up]
    for alias, canon in sorted(DISTRICT_ALIASES.items(), key=lambda x: -len(x[0])):
        if re.search(r"\b" + re.escape(alias) + r"\b", up):
            return canon
    return raw.strip().title()


def parse_ttwd_html(html_path: str) -> list[dict]:
    """Parse district-wise Assam tea gardens from ttwd.assam.gov.in snapshot."""
    with open(html_path, "r", encoding="utf-8") as f:
        html = f.read()
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main") or soup
    lines = [l.strip() for l in main.get_text("\n", strip=True).splitlines() if l.strip()]

    records = []
    curr_dist = ""
    i = 0
    while i < len(lines):
        # Pattern where district header sits between overall Sl.No. and sub-Sl.No. 1.
        if (
            re.match(r"^\d+\.?$", lines[i])
            and i + 4 < len(lines)
            and re.match(r"^\d+\)$", lines[i + 1])
            and re.match(r"^1\.?$", lines[i + 3])
        ):
            curr_dist = normalize_district(lines[i + 2])
            gname = clean_ws(lines[i + 4].replace("\xa0", " "))
            records.append(
                {
                    "ttwd_sno": lines[i].rstrip("."),
                    "district": curr_dist,
                    "estate_name": gname,
                    "source_url": TTWD_LIST_URL,
                }
            )
            i += 5
            continue

        if re.match(r"^\d+\)$", lines[i]) and i + 1 < len(lines):
            curr_dist = normalize_district(lines[i + 1])
            i += 2
            continue

        if (
            curr_dist
            and re.match(r"^\d+\.?$", lines[i])
            and i + 2 < len(lines)
            and re.match(r"^\d+\.?\.?$", lines[i + 1])
        ):
            gname = clean_ws(lines[i + 2].replace("\xa0", " "))
            if not re.match(r"^\d+\)$", gname):
                records.append(
                    {
                        "ttwd_sno": lines[i].rstrip("."),
                        "district": curr_dist,
                        "estate_name": gname,
                        "source_url": TTWD_LIST_URL,
                    }
                )
                i += 3
                continue

        i += 1
    return records


def clean_phone(raw: str) -> str:
    s = clean_ws(raw).strip(",;:- ")
    if not s or s.upper() in {"NA", "NIL", "NONE"}:
        return ""
    return s


def validate_email(raw: str) -> tuple[str, str]:
    """Return (valid_email, issue_note). Never guesses or alters domain names."""
    s = re.sub(r"\s+", "", str(raw or "")).rstrip(".,;").lower()
    if not s:
        return "", ""
    if EMAIL_RE.match(s):
        domain = s.split("@")[-1]
        if domain.rsplit(".", 1)[-1] not in KNOWN_TLDS or domain in TYPO_DOMAINS:
            return "", s
        return s, ""
    return "", s


def parse_contact_block(raw_text: str) -> dict:
    """
    Parse a multiline Crystal Reports cell of the form:
    Name \\r\\n Address \\r\\n Tel :... \\r\\n Fax :... \\r\\n E-Mail :...
    """
    if not raw_text:
        return {
            "name": "",
            "address": "",
            "phone": "",
            "fax": "",
            "email": "",
            "email_invalid_raw": "",
        }

    # Normalize line-wrapped "E-\r\nMail :" before splitting
    norm = re.sub(r"E-\s*\r?\n\s*Mail\s*:", "E-Mail :", raw_text)

    # Split off Tel / Fax / E-Mail tail cleanly using regex markers
    tel_match = re.search(r"Tel\s*:(.*?)(?=Fax\s*:|E-?\s*Mail\s*:|$)", norm, re.S)
    fax_match = re.search(r"Fax\s*:(.*?)(?=E-?\s*Mail\s*:|$)", norm, re.S)
    email_match = re.search(r"E-?\s*Mail\s*:(.*)$", norm, re.S)

    phone = clean_phone(tel_match.group(1) if tel_match else "")
    fax = clean_phone(fax_match.group(1) if fax_match else "")
    email, email_invalid = validate_email(email_match.group(1) if email_match else "")

    head = re.split(r"\bTel\s*:", norm, maxsplit=1)[0]
    # In this PDF, \r\n strictly separates logical fields (name vs address)
    parts = [clean_ws(p) for p in head.split("\r\n") if clean_ws(p)]

    if not parts:
        name, address = "", ""
    elif len(parts) == 1:
        # Rare single-block entry (e.g., MAHABIR T.E., JYOTINAGAR, DIBRUGARH)
        single = parts[0]
        if any(k in single.upper() for k in ["P.O", "DIST", "ROAD", "LANE", "STREET", "PIN", "ASSAM", "KOLKATA"]):
            name, address = "", single
        else:
            name, address = single, ""
    else:
        name = parts[0]
        address = ", ".join(parts[1:])

    return {
        "name": name,
        "address": address,
        "phone": phone,
        "fax": fax,
        "email": email,
        "email_invalid_raw": email_invalid,
    }


def extract_district(estate_addr: str, estate_name: str, ttwd_map: dict, header_dist: str) -> tuple[str, str]:
    up_addr = clean_ws(estate_addr).upper()
    # Collapse spaces between letters like "KARBI  ANGLONG"
    up_addr_norm = re.sub(r"\s+", " ", up_addr)

    for alias, canon in sorted(DISTRICT_ALIASES.items(), key=lambda x: -len(x[0])):
        if re.search(r"\b" + re.escape(alias) + r"\b", up_addr_norm):
            return canon, "estate_address"

    ek = clean_key(estate_name)
    if ek in ttwd_map:
        return ttwd_map[ek], "ttwd_assam"

    for po, canon in sorted(PO_TO_DISTRICT.items(), key=lambda x: -len(x[0])):
        if re.search(r"\b" + re.escape(po) + r"\b", up_addr_norm):
            return canon, "po_mapping"

    if header_dist:
        return normalize_district(header_dist), "header_fallback"
    return "", ""


def extract_hq_city(owner_addr: str, ceo_addr: str, estate_district: str) -> str:
    for addr in (owner_addr, ceo_addr):
        up = clean_ws(addr).upper()
        if not up:
            continue
        for pat, city in HQ_CITY_PATTERNS:
            if re.search(pat, up):
                return city
    return estate_district


def parse_directory_pdf(pdf_path: str, ttwd_map: dict) -> list[dict]:
    doc = fitz.open(pdf_path)
    records = []

    for pno, page in enumerate(doc):
        # Read page header district (fallback only)
        header_dist = ""
        all_spans = []
        for b in page.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]:
                    x0, y0, x1, y1 = s["bbox"]
                    txt = s["text"]
                    if y0 < 100 and x0 > 840 and txt.strip():
                        header_dist = txt.strip().splitlines()[0].strip()
                    elif 205 < y0 < 765:
                        all_spans.append((x0, y0, txt))

        rows_y = sorted(
            [(sp[1], int(sp[2].strip())) for sp in all_spans if sp[0] < 41 and re.match(r"^\d+$", sp[2].strip())]
        )

        for idx, (ry, sno) in enumerate(rows_y):
            ny = rows_y[idx + 1][0] if idx + 1 < len(rows_y) else 765
            row_sp = [sp for sp in all_spans if ry - 2 <= sp[1] < ny - 2]

            def col_raw(lo: float, hi: float) -> str:
                cs = sorted([sp for sp in row_sp if lo <= sp[0] < hi], key=lambda x: (round(x[1], 1), round(x[0], 1)))
                return "".join(sp[2] for sp in cs)

            estate_info = parse_contact_block(col_raw(41, 230))
            raw_estate_name = estate_info["name"]
            has_factory = "no" if raw_estate_name.endswith("*") else "yes"
            estate_name = raw_estate_name.rstrip("*").strip()

            reg_no = clean_ws(col_raw(230, 284))
            company_status = clean_ws(col_raw(284, 360))
            grant_area_ha = clean_ws(col_raw(360, 430))
            tea_area_ha = clean_ws(col_raw(430, 500))

            own_leaf_raw = col_raw(500, 575)
            own_leaf_nums = re.findall(r"\b\d+(?:\.\d+)?\b", own_leaf_raw)
            own_leaf_prod_kg = own_leaf_nums[0] if own_leaf_nums else ""
            tea_type = clean_ws(re.sub(r"\b\d+(?:\.\d+)?\b", "", own_leaf_raw))

            sourced_leaf_prod_kg = clean_ws(col_raw(575, 635))
            association = clean_ws(col_raw(635, 680))

            owner_info = parse_contact_block(col_raw(680, 850))
            ceo_info = parse_contact_block(col_raw(850, 1150))

            district, dist_source = extract_district(
                estate_info["address"], estate_name, ttwd_map, header_dist
            )
            region = REGIONS.get(district, "")

            pin_match = re.search(r"\b(7\d{5})\b", estate_info["address"])
            estate_pin = pin_match.group(1) if pin_match else ""

            hq_city = extract_hq_city(owner_info["address"], ceo_info["address"], district)

            ek = clean_key(estate_name)
            ttwd_district = ttwd_map.get(ek, "")

            invalid_notes = []
            for role, val in (
                ("estate", estate_info["email_invalid_raw"]),
                ("owner", owner_info["email_invalid_raw"]),
                ("ceo", ceo_info["email_invalid_raw"]),
            ):
                if val:
                    invalid_notes.append(f"{role}:{val}")

            records.append(
                {
                    "dir_sno": sno,
                    "estate_name": estate_name,
                    "raw_estate_name": raw_estate_name,
                    "has_factory": has_factory,
                    "reg_no": reg_no,
                    "region": region,
                    "district": district,
                    "district_source": dist_source,
                    "company_status": company_status,
                    "grant_area_ha": grant_area_ha,
                    "tea_area_ha": tea_area_ha,
                    "own_leaf_prod_kg": own_leaf_prod_kg,
                    "sourced_leaf_prod_kg": sourced_leaf_prod_kg,
                    "tea_type": tea_type,
                    "association": association,
                    "estate_address": estate_info["address"],
                    "estate_pin": estate_pin,
                    "estate_phone": estate_info["phone"],
                    "estate_fax": estate_info["fax"],
                    "estate_email": estate_info["email"],
                    "owner_entity": owner_info["name"],
                    "owner_address": owner_info["address"],
                    "owner_phone": owner_info["phone"],
                    "owner_fax": owner_info["fax"],
                    "owner_email": owner_info["email"],
                    "ceo_name": ceo_info["name"],
                    "ceo_address": ceo_info["address"],
                    "ceo_phone": ceo_info["phone"],
                    "ceo_fax": ceo_info["fax"],
                    "ceo_email": ceo_info["email"],
                    "hq_city": hq_city,
                    "ttwd_district": ttwd_district,
                    "email_syntax_rejected": "; ".join(invalid_notes),
                    "source_page": pno + 1,
                    "source_url": TEABOARD_DIR_URL,
                }
            )

    records.sort(key=lambda r: r["dir_sno"])
    return records


def main():
    parser = argparse.ArgumentParser(description="Extract Assam Tea Directory records.")
    parser.add_argument("--refresh", action="store_true", help="Re-download public source files")
    args = parser.parse_args()

    os.makedirs(SOURCES_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    fetch_url(TEABOARD_DIR_URL, PDF_PATH, refresh=args.refresh)
    fetch_url(TTWD_LIST_URL, TTWD_HTML_PATH, refresh=args.refresh)

    ttwd_records = parse_ttwd_html(TTWD_HTML_PATH)
    ttwd_map = {}
    for rec in ttwd_records:
        k = clean_key(rec["estate_name"])
        if k and k not in ttwd_map:
            ttwd_map[k] = rec["district"]

    with open(OUTPUT_TTWD_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["ttwd_sno", "district", "estate_name", "source_url"])
        writer.writeheader()
        writer.writerows(ttwd_records)

    dir_records = parse_directory_pdf(PDF_PATH, ttwd_map)

    fieldnames = [
        "dir_sno",
        "estate_name",
        "raw_estate_name",
        "has_factory",
        "reg_no",
        "region",
        "district",
        "district_source",
        "company_status",
        "grant_area_ha",
        "tea_area_ha",
        "own_leaf_prod_kg",
        "sourced_leaf_prod_kg",
        "tea_type",
        "association",
        "estate_address",
        "estate_pin",
        "estate_phone",
        "estate_fax",
        "estate_email",
        "owner_entity",
        "owner_address",
        "owner_phone",
        "owner_fax",
        "owner_email",
        "ceo_name",
        "ceo_address",
        "ceo_phone",
        "ceo_fax",
        "ceo_email",
        "hq_city",
        "ttwd_district",
        "email_syntax_rejected",
        "source_page",
        "source_url",
    ]
    with open(OUTPUT_DIR_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(dir_records)

    total = len(dir_records)
    print(f"Extracted {total} records -> {OUTPUT_DIR_CSV}")
    print(f"Extracted {len(ttwd_records)} TTWD records -> {OUTPUT_TTWD_CSV}")
    for col in [
        "estate_address",
        "district",
        "grant_area_ha",
        "tea_area_ha",
        "association",
        "estate_phone",
        "estate_email",
        "owner_entity",
        "owner_address",
        "owner_phone",
        "owner_email",
        "ceo_name",
        "ceo_phone",
        "ceo_email",
        "hq_city",
    ]:
        cnt = sum(1 for r in dir_records if str(r[col]).strip() and str(r[col]).strip() != "None")
        print(f"  {col:18s}: {cnt}/{total} ({cnt*100/total:.1f}%)")
    print("District sources:", Counter(r["district_source"] for r in dir_records).most_common())
    print("Regions:", Counter(r["region"] for r in dir_records).most_common())


if __name__ == "__main__":
    main()
