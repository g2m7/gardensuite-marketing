#!/usr/bin/env python3
"""
Compile the canonical Assam Tea Master Registry and relational database.

Integrates (following strict source precedence: Tea Board/Govt > Pilot/Company > GTAC/Trustea > Google Maps):
1. raw_teaboard_assam.csv (Tea Board registered planters)
2. raw_directory_assam.csv (Official Tea Board Assam Directory: addresses, hectares, owner, CEO, phone, email)
3. raw_ttwd_assam.csv (Assam TTWD garden-district reference list)
4. sep-2026-pilot/prospects.csv (Audited pilot accounts, contacts, email validation, exclusions)
5. raw_marks_assam.csv (GTAC auction marks, Trustea VC/members, ATEPFO/ATPPF, verified business phones)
6. raw_vc_entities_assam.csv (Trustea 2023 fallback marks/BLFs)
7. assam_phone_audit_2026-11-20.csv (District corrections, group exclusions, active sales & identity holds)
8. assam_hqs_scraped.json (Google Maps place & HQ enrichment)

Outputs in marketing/outreach/assam-intelligence/data/:
- gardens.csv
- garden_aliases.csv
- companies.csv
- contacts.csv
- evidence.csv
- review_queue.csv
- active_estates.csv
- Assam_Tea_Master_Registry.csv
- Assam_Tea_Master_Registry.json
- Assam_Tea_Master_Registry.html (via create_html_view.py)
- Assam_Tea_Master_Registry.xlsx (via create_styled_excel.py)
- build_report.json
"""

import csv
import difflib
import json
import os
import re
from collections import Counter

DATA_DIR = "marketing/outreach/assam-intelligence/data"
TEABOARD_FILE = os.path.join(DATA_DIR, "raw_teaboard_assam.csv")
DIRECTORY_FILE = os.path.join(DATA_DIR, "raw_directory_assam.csv")
TTWD_FILE = os.path.join(DATA_DIR, "raw_ttwd_assam.csv")
MARKS_FILE = os.path.join(DATA_DIR, "raw_marks_assam.csv")
VC_FILE = os.path.join(DATA_DIR, "raw_vc_entities_assam.csv")
MAPS_FILE = os.path.join(DATA_DIR, "assam_hqs_scraped.json")
PILOT_FILE = "marketing/outreach/sep-2026-pilot/prospects.csv"
AUDIT_FILE = "marketing/outreach/filtered/assam_phone_audit_2026-11-20.csv"

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z][A-Za-z0-9.-]*\.[A-Za-z]{2,}$")
BAD_EMAIL_DOMAINS = {
    "amail.com", "gamil.com", "gmial.com", "gmai.com", "yaho.com",
    "yahoo.co", "gmail.co", "hotmail.co", "outlook.co", "rediffmail.co",
    "rediffmai.com", "rediff.com", "hotmai.com", "andrewyule.co",
    "indiatines.com", "indiatime.com", "indiatimes.co",
}

# Known TLD allowlist (last domain label). Rejects merged-text artefacts like "menokatea.comakiroy".
KNOWN_TLDS = {
    "com", "net", "org", "in", "edu", "gov", "info", "biz", "co", "us", "uk", "io", "me",
    "nic", "ac", "mil", "int", "asia", "tv", "cc", "ws", "name", "pro", "tech", "online",
    "site", "store", "app", "dev", "xyz", "de", "fr", "au", "ca", "sg", "ae", "np", "bt",
    "bd", "lk", "nl", "ch", "jp", "cn", "it", "es", "ru", "za", "ke",
}

# Pilot (Sep-2026) emails that external validation marked Invalid. Filled at runtime.
PILOT_INVALID_EMAILS = set()

EMAIL_FINDER_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}")


def strip_variation_selectors(s):
    return re.sub(r"[\ufe00-\ufe0f\u200d\u200b\ufeff]", "", s or "")


def strip_reg_leak(name):
    """Remove registration numbers leaked into a garden name, e.g. 'X G54, G52 (RC-631)'."""
    n = norm_text(name)
    if re.search(r"\(RC-?\s*\d+\)|\bG\d+\s*,\s*G\d+", n, re.IGNORECASE):
        n = re.sub(r"\(\s*RC-?\s*\d+\s*\)", " ", n, flags=re.IGNORECASE)
        n = re.sub(r"\bG\d+(?:\s*,\s*G\d+)*\b", " ", n)
        n = re.sub(r"\s+", " ", n).strip(" ,;-")
    return n


def clean_phone(raw):
    """Split multi-number strings and return the best single valid phone.
    Prefers 10-digit Indian mobiles (returned as 10 digits), else a valid landline with STD (0 + 9-11 digits).
    Truncated fragments (<10 digits) are dropped. Returns '' if nothing valid."""
    s = norm_text(raw)
    if not s or s == "-":
        return ""
    parts = [p for p in re.split(r"[/,;&]|\bor\b|\band\b", s, flags=re.IGNORECASE) if p.strip()]
    mobiles, landlines = [], []
    for p in parts:
        d = re.sub(r"\D", "", p)
        if len(d) == 12 and d.startswith("91"):
            d = d[2:]
        if len(d) == 11 and d.startswith("0") and d[1] in "6789":
            d = d[1:]
        if len(d) == 10 and d[0] in "6789":
            mobiles.append(d)
        elif len(d) in (10, 11, 12) and d.startswith("0") and d[1] != "0" and not (len(d) == 11 and d[1] in "6789"):
            landlines.append(d)
        elif len(d) == 10 and d[0] in "2345":
            landlines.append("0" + d)
    if mobiles:
        return mobiles[0]
    if landlines:
        return landlines[0]
    return ""

REGIONS = {
    "Dibrugarh": "Upper Assam",
    "Tinsukia": "Upper Assam",
    "Sivasagar": "Upper Assam",
    "Charaideo": "Upper Assam",
    "Jorhat": "Upper Assam",
    "Golaghat": "Upper Assam",
    "Majuli": "Upper Assam",
    "Dhemaji": "Upper Assam",
    "Sonitpur": "Central Assam",
    "Biswanath": "Central Assam",
    "Nagaon": "Central Assam",
    "Hojai": "Central Assam",
    "Morigaon": "Central Assam",
    "Karbi Anglong": "Central Assam",
    "Dima Hasao": "Central Assam",
    "Darrang": "Lower Assam",
    "Udalguri": "Lower Assam",
    "Baksa": "Lower Assam",
    "Kamrup": "Lower Assam",
    "Lakhimpur": "Lower Assam",
    "Dhubri": "Lower Assam",
    "Goalpara": "Lower Assam",
    "Kokrajhar": "Lower Assam",
    "Nalbari": "Lower Assam",
    "Barpeta": "Lower Assam",
    "Bajali": "Lower Assam",
    "Tamulpur": "Lower Assam",
    "Bongaigaon": "Lower Assam",
    "Chirang": "Lower Assam",
    "South Salmara": "Lower Assam",
    "Cachar": "Barak Valley",
    "Hailakandi": "Barak Valley",
    "Karimganj": "Barak Valley",
}

DIST_PREFIX = {
    "Dibrugarh": "dib",
    "Tinsukia": "tin",
    "Sivasagar": "siv",
    "Charaideo": "cha",
    "Jorhat": "jor",
    "Golaghat": "gol",
    "Majuli": "maj",
    "Dhemaji": "dhe",
    "Sonitpur": "son",
    "Biswanath": "bis",
    "Nagaon": "nag",
    "Hojai": "hoj",
    "Morigaon": "mor",
    "Karbi Anglong": "kar",
    "Dima Hasao": "dim",
    "Darrang": "dar",
    "Udalguri": "uda",
    "Baksa": "bak",
    "Kamrup": "kam",
    "Lakhimpur": "lak",
    "Dhubri": "dhu",
    "Goalpara": "goa",
    "Kokrajhar": "kok",
    "Nalbari": "nal",
    "Barpeta": "bar",
    "Bajali": "baj",
    "Tamulpur": "tam",
    "Bongaigaon": "bon",
    "Chirang": "chi",
    "South Salmara": "sal",
    "Cachar": "cac",
    "Hailakandi": "hai",
    "Karimganj": "krg",
}

DISTRICT_ALIASES = {
    "SIVSAGAR": "Sivasagar",
    "SIBSAGAR": "Sivasagar",
    "NORTH LAKHIMPUR": "Lakhimpur",
    "KAMRUP METRO": "Kamrup",
    "KAMRUP (M)": "Kamrup",
    "SRIBHUMI": "Karimganj",
    "KARBI ANGLONG WEST": "Karbi Anglong",
    "WEST KARBI ANGLONG": "Karbi Anglong",
}

# Districts that share administrative split history and are compatible across older/newer registries
COMPATIBLE_DISTRICTS = {
    frozenset({"Sivasagar", "Charaideo"}),
    frozenset({"Sonitpur", "Biswanath"}),
    frozenset({"Jorhat", "Majuli"}),
    frozenset({"Jorhat", "Golaghat"}),
    frozenset({"Nagaon", "Hojai"}),
    frozenset({"Darrang", "Udalguri"}),
    frozenset({"Darrang", "Sonitpur"}),
    frozenset({"Lakhimpur", "Dhemaji"}),
    frozenset({"Lakhimpur", "Biswanath"}),
    frozenset({"Lakhimpur", "Sonitpur"}),
    frozenset({"Dibrugarh", "Tinsukia"}),
    frozenset({"Cachar", "Karimganj"}),
    frozenset({"Cachar", "Hailakandi"}),
    frozenset({"Karimganj", "Hailakandi"}),
    frozenset({"Baksa", "Barpeta"}),
    frozenset({"Baksa", "Nalbari"}),
    frozenset({"Baksa", "Kamrup"}),
    frozenset({"Baksa", "Udalguri"}),
    frozenset({"Baksa", "Tamulpur"}),
    frozenset({"Dhubri", "South Salmara"}),
    frozenset({"Barpeta", "Bajali"}),
    frozenset({"Kamrup", "Morigaon"}),
}

# Existing GardenSuite clients (from AGENTS.md / build_outreach_system.py)
# Short/ambiguous names use word-boundary matching; distinct names match anywhere.
CURRENT_CLIENTS_EXACT = {
    "SIMULBARIE", "LONGVIEW", "RHEABARI", "MOGULKATA", "RAHIMPUR", "DEBPARA",
    "KURTI", "LOOKSAN", "SUBHASINI", "CHOIBARI", "CHAPAR", "DOOLAHAT",
    "THANJHORA", "NAXALBARI", "PAHARGOOMIAH", "KAMALPUR", "TINBIGHA",
    "HIMALAYAN AGRO", "HARISHPUR", "BAGRODIA", "BAGRODIA PLANTATIONS",
}
CURRENT_CLIENTS_BOUNDARY = {"ATAL", "CHANDAN"}

CONGLOMERATES = {
    "MCLEOD_RUSSEL": {
        "company": "McLeod Russel India Limited",
        "hq_city": "Kolkata",
        "hq_address": "Four Mangoe Lane, Surendra Mohan Ghosh Sarani, Kolkata 700001",
        "gardens": [
            "PERTABGHUR", "MIJICAJAN", "BEHALI", "HALEM", "NYAGOGRA", "MONABARIE",
            "DHULLIE", "ATTAREEKHAT", "CORRAMORE", "BORENGAJULI", "PANEERY", "TARAJULIE",
            "ADDABARIE", "HUNWAL", "MORAN", "LEPETKATTA", "MAHAKALI", "DUFFLAGHUR", "TEZPORE",
            "DIRAI", "BAGHJAN", "DEKORAI", "PHULBARI", "RUPAJULI", "DESAM", "KEYHUNG",
            "MARGHERITA", "NAMDANG", "BOGAPANI", "BORDUBI", "PHILLOBARI", "KOOMSONG",
        ],
    },
    "AMALGAMATED_PLANTATIONS": {
        "company": "Amalgamated Plantations Private Limited (Tata)",
        "hq_city": "Guwahati",
        "hq_address": "1st Floor, GS Road, Christian Basti, Guwahati, Assam 781005",
        "gardens": [
            "HATTIGOR", "CHUBWA", "KELLYDEN", "NONOI", "DIFFLOO", "SAGMOOTEA", "TEOK",
            "BORJAN", "KAKAJAN", "NAHORTOLI", "ACHABAM", "NAMROOP", "MAJULIGHUR", "NAHORANI",
            "BOCHAPATHAR", "POWAI", "BORHAT", "HATHIKULI", "LAMABARI", "LATTAKOOJAN",
        ],
    },
    "GOODRICKE_GROUP": {
        "company": "Goodricke Group Limited",
        "hq_city": "Kolkata",
        "hq_address": "Camellia House, 14 Gurusaday Road, Kolkata 700019",
        "gardens": ["ORANGAJULI", "SINGRIMARI", "BOROI", "DEHING", "NONAIPARA", "HARMUTTY"],
    },
    "ANDREW_YULE": {
        "company": "Andrew Yule & Company Limited (Govt of India)",
        "hq_city": "Kolkata",
        "hq_address": "Yule House, 8 Dr. Rajendra Prasad Sarani, Kolkata 700001",
        "gardens": ["KHOWANG", "BHAMUN", "TINKHONG", "RAJGARH", "BASMATIA", "HOOLUNGOOREE", "MURPHULANI"],
    },
    "APEEJAY_TEA": {
        "company": "Apeejay Tea Limited",
        "hq_city": "Kolkata",
        "hq_address": "Apeejay House, 15 Park Street, Kolkata 700016",
        "gardens": ["TALAP", "TALUP", "HILIKA", "KHARJAN", "PENGAREE", "HOKANGURI", "BUDLABETA", "JABOKA"],
    },
    "WARREN_TEA": {
        "company": "Warren Tea Limited",
        "hq_city": "Kolkata",
        "hq_address": "Suvira House, 4B Hungerford Street, Kolkata 700017",
        "gardens": ["DHOEDAAM", "DEOHALL", "HATIMARA", "SEALKOTEE", "RUPAI", "DUAMARA", "DUWAMARA"],
    },
    "ROSSELL_INDIA": {
        "company": "Rossell India Limited",
        "hq_city": "Kolkata",
        "hq_address": "Jindal Towers, Block B, 4th Floor, 21/1A/3 Darga Road, Kolkata 700017",
        "gardens": ["DIKOM", "NOKHROY", "ROMAI", "NAGRIJULI", "BOKAKHAT"],
    },
    "DHUNSERI_TEA": {
        "company": "Dhunseri Tea & Industries Limited",
        "hq_city": "Kolkata",
        "hq_address": "Dhunseri House, 4A Woodburn Park, Kolkata 700020",
        "gardens": ["DHUNSERI", "BAHADUR", "SANTI", "HAPJAN", "BAHIPOOKRI", "BETTYBARI", "KHAGORIJAN", "HATIBARI"],
    },
    "ASSAM_COMPANY": {
        "company": "Assam Company India Limited",
        "hq_city": "Guwahati",
        "hq_address": "Greenwood Tea Estate, Dibrugarh / GS Road Guwahati",
        "gardens": [
            "MAIJAN", "GREENWOOD", "DINJAN", "RUNGAGORA", "DIGULTURRUNG", "THANAI",
            "HAZELBANK", "NUDWA", "BORBOROOAH", "KONDOLI", "SALONAH", "MOHOKUTIE",
            "DOOMURDULLUNG", "KHOOMTAIE",
        ],
    },
}

CONGLOMERATE_KEYWORDS = [
    "GOODRICKE", "DUNCANS", "MCLEOD RUSSEL", "AMALGAMATED PLANTATIONS",
    "TATA CONSUMER", "TATA TEA", "ANDREW YULE", "APEEJAY", "WARREN TEA",
    "ROSSELL", "DHUNSERI", "ASSAM COMPANY", "JAYSHREE TEA", "JAY SHREE TEA",
    "DIANA TEA", "GILLANDERS", "RYDAK SYNDICATE", "LUXMI TEA", "MOHIJULI",
    "WILLIAMSON MAGOR", "CAMELLIA", "HASIMARA", "BUXA DOOARS",
    "GOVERNMENT OF INDIA", "ASSAM TEA CORP", "BRS GROUP", "CHAMONG",
    "PARRY AGRO", "GROB TEA", "M.K. SHAH", "M K SHAH", "MK SHAH",
    "BAROOAHS & ASSOCIATES", "B & A", "B&A", "SCOTTISH ASSAM", "LIMTEX",
    "LENGRAI", "DPG GROUP", "SURRENDRA", "KANCO TEA",
    "SHAMSHUN", "JALANNAGAR", "ANANDABARI TEA CO",
]

MAPS_BAD_CATEGORIES = {
    "doctor", "nephrologist", "dermatologist", "hospital", "clinic",
    "medical", "pharmacy", "dentist", "diagnostic", "healthcare", "laboratory",
    "tile store", "grocery", "rice mill", "electrical", "electronics",
    "school", "college", "co-ed", "playground", "restaurant", "hotel", "resort",
    "jewelry", "beauty", "salon", "car", "garage", "business banking",
    "hypermarket", "supermarket", "department store", "shopping mall",
}
MAPS_BAD_NAME_WORDS = {
    "grocery", "smart bazaar", "hypermarket", "supermarket", "electricals",
    "diagnostics", "healthcare", "hospital", "clinic", "pharmacy", "school",
}
GENERIC_NAME_TOKENS = {
    "TEA", "ESTATE", "GARDEN", "FACTORY", "ASSAM", "INDIA", "PRIVATE", "PVT",
    "LIMITED", "LTD", "COMPANY", "CO", "LLP", "INDUSTRIES", "INDUSTRY",
    "MANUFACTURING", "SHREE", "SHRI", "MS", "M/S", "GROUP", "ENTERPRISES",
    "ENTERPRISE", "AGRO", "PLANTATIONS", "PLANTATION", "BLF", "STG", "TE", "TG",
    "THE", "AND", "OF", "UNIT", "PROCESSING", "PRODUCTS",
}


def norm_text(val):
    if val is None:
        return ""
    s = re.sub(r"\s+", " ", str(val)).strip()
    return "" if s in ("-", "N/A", "n/a", "None", "null") else s


def norm_district(d):
    d = norm_text(d)
    if not d:
        return ""
    u = d.upper()
    if u in DISTRICT_ALIASES:
        return DISTRICT_ALIASES[u]
    t = d.title()
    if t in REGIONS:
        return t
    for known in REGIONS:
        if known.upper() == u:
            return known
    return t


def districts_compatible(d1, d2):
    d1, d2 = norm_district(d1), norm_district(d2)
    if not d1 or not d2:
        return True
    if d1 == d2:
        return True
    return frozenset({d1, d2}) in COMPATIBLE_DISTRICTS


def clean_key(s):
    s = str(s or "").upper()
    # Keep directional/division tokens inside parens like (NORTH), (SOUTH), (EAST), (WEST)
    s = re.sub(r"\((?!NORTH\b|SOUTH\b|EAST\b|WEST\b)[^)]*\)", " ", s)
    s = re.sub(
        r"\b(TEA\s+ESTATE|TEA\s+GARDEN|TEA\s+ERSTATE|T\s*\.?\s*E\.?|T\s*\.?\s*G\.?|ESTATE|GARDEN|ERSTATE|"
        r"PRIVATE|PVT|LIMITED|LTD|COMPANY|CO|LLP|M/S|MS)\b",
        " ",
        s,
    )
    return re.sub(r"[^A-Z0-9]", "", s)


def core_blf_key(s):
    s = str(s or "").upper()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(
        r"\b(M/S|MS|PVT|PRIVATE|LTD|LIMITED|LLP|TEA|ESTATE|GARDEN|FACTORY|"
        r"INDUSTRIES|INDUSTRY|INDUTRIES|PROCESSING|UNIT|UDYOG|CHA|AGRO|"
        r"ENTERPRISES|ENTERPRISE|MERCANTILE|PLANTERS|PLANTATIONS|PLANTATION|COMPANY|CO|BLF|STG|STGS|SHG|"
        r"AND|THE|OF|ERSTATE)\b",
        " ",
        s,
    )
    s = re.sub(r"[^A-Z0-9]", "", s)
    if len(s) >= 6 and len(s) % 2 == 0 and s[: len(s) // 2] == s[len(s) // 2 :]:
        s = s[: len(s) // 2]
    return s


def norm_reg(reg, estate_name=""):
    r = norm_text(reg).upper()
    name = norm_text(estate_name).upper()
    # Fix Tea Board Final Notice split like "ADDABARIE N" + "24" -> "N24"
    m = re.search(r"\s+([A-Z])$", name)
    if m and r.isdigit():
        r = m.group(1) + r
    # Extract RC-xxx if combined like "1764 (RC-530)"
    cleaned = re.sub(r"[^A-Z0-9]", "", r)
    return cleaned


def extract_all_regs(reg_str, estate_name=""):
    regs = set()
    raw = norm_text(reg_str).upper()
    if not raw:
        return regs
    # Split on slash, parens, whitespace-separated tokens like "1764 (RC-530)"
    for part in re.split(r"[/()]+", raw):
        c = re.sub(r"[^A-Z0-9]", "", part)
        if len(c) >= 2:
            regs.add(c)
    full = norm_reg(raw, estate_name)
    if len(full) >= 2:
        regs.add(full)
    return regs


def tb_stripped_name(estate_name, reg_no):
    name = norm_text(estate_name)
    reg = norm_text(reg_no)
    if re.search(r"\s+[A-Z]$", name.upper()) and reg.isdigit():
        return re.sub(r"\s+[A-Z]$", "", name).strip()
    return name


def valid_email(em):
    em = norm_text(em).lower()
    if not em or not EMAIL_RE.match(em):
        return ""
    domain = em.split("@")[-1]
    if domain.rsplit(".", 1)[-1] not in KNOWN_TLDS:
        return ""
    if domain in BAD_EMAIL_DOMAINS or domain.endswith((".con", ".cm", ".om")):
        return ""
    if any(lbl and lbl[0].isdigit() for lbl in domain.split(".")):
        return ""
    return em


def looks_corporate(name):
    u = norm_text(name).upper()
    return any(
        tok in u
        for tok in ["PVT", "PRIVATE", "LTD", "LIMITED", "LLP", "CO.", "COMPANY", "INDUSTRIES", "PLANTATIONS", "CORP", "SOCIETY"]
    )


def find_conglomerate_by_garden(estate_name):
    ck = clean_key(estate_name)
    if not ck:
        return None
    for _, info in CONGLOMERATES.items():
        for g in info["gardens"]:
            if ck == g:
                return info
    return None


def match_current_client(name, company):
    for text in (norm_text(name).upper(), norm_text(company).upper()):
        if not text:
            continue
        for c in CURRENT_CLIENTS_EXACT:
            if c in text:
                return c
        for c in CURRENT_CLIENTS_BOUNDARY:
            if re.search(rf"\b{re.escape(c)}\b", text):
                return c
    return ""


def check_corporate_exclusion(name, company, company_status="", owner_address=""):
    client_hit = match_current_client(name, company)
    if client_hit:
        return "excluded_current_client", f"Current GardenSuite client ({client_hit})"

    combined = " | ".join([norm_text(name).upper(), norm_text(company).upper(), norm_text(owner_address).upper()])
    for kw in CONGLOMERATE_KEYWORDS:
        if kw in combined:
            return "excluded_large_group", f"Conglomerate / group match ({kw})"

    if "PUBLIC SECTOR UNDERTAKING" in norm_text(company_status).upper():
        return "excluded_large_group", "Public Sector Undertaking (PSU)"

    comp_u = norm_text(company).upper()
    if comp_u and ("LIMITED" in comp_u or re.search(r"\bLTD\.?\b", comp_u)):
        if not any(m in comp_u for m in ["PRIVATE", "PVT", "(P)", "LLP"]):
            return "excluded_large_group", "Public limited company"

    return "", ""


def infer_hq_city(address, fallback_city):
    addr_u = norm_text(address).upper()
    for city in [
        "KOLKATA", "CALCUTTA", "GUWAHATI", "GAUHATI", "DIBRUGARH", "TINSUKIA",
        "JORHAT", "SIVASAGAR", "GOLAGHAT", "SILCHAR", "TEZPUR", "NAGAON",
        "MORAN", "DOOMDOOMA", "DOOM DOOMA", "MARGHERITA", "DIGBOI", "NAHARKATIA",
        "SILIGURI", "DELHI", "NEW DELHI", "MUMBAI",
    ]:
        if city in addr_u:
            if city == "CALCUTTA":
                return "Kolkata"
            if city == "GAUHATI":
                return "Guwahati"
            if city == "DOOM DOOMA":
                return "Doomdooma"
            if city == "NEW DELHI":
                return "New Delhi"
            return city.title()
    return fallback_city or "Assam"


def choose_clean_blf_name(candidates):
    def score(n):
        s = norm_text(n)
        u = s.upper()
        # Penalize concatenated OCR strings like "ABC TEA INDUSTRIESABC TEA FACTORY"
        pen = 0
        if len(s) > 65:
            pen += 40
        if re.search(r"[A-Z]{4,}[A-Z]{4,}", s.replace(" ", "")) and s.count("TEA") >= 3:
            pen += 30
        if s.isupper():
            pen += 5
        return (pen, len(s))

    return min(candidates, key=score)


def read_csv_safe(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    os.makedirs(DATA_DIR, exist_ok=True)

    tb_rows = read_csv_safe(TEABOARD_FILE)
    dir_rows = read_csv_safe(DIRECTORY_FILE)
    ttwd_rows = read_csv_safe(TTWD_FILE)
    marks_rows = read_csv_safe(MARKS_FILE)
    vc_rows = read_csv_safe(VC_FILE)
    pilot_rows = read_csv_safe(PILOT_FILE)
    audit_rows = read_csv_safe(AUDIT_FILE)

    # --- Pilot invalid emails (all 34 rows, incl. alternates quoted in notes) ---
    for pr in pilot_rows:
        st = (norm_text(pr.get("snov_status")) + "|" + norm_text(pr.get("external_validation_status"))).lower()
        if "invalid" in st:
            blob = " ".join(norm_text(pr.get(k)) for k in ("contact_email", "notes"))
            for em in EMAIL_FINDER_RE.findall(blob):
                PILOT_INVALID_EMAILS.add(em.lower())

    # --- Pilot holds: anything not fully cleared stays out of target_candidate ---
    pilot_holds = {}  # clean_key(estate_name)+district -> (tag, reason)
    seen_owner_dm = {}
    for pr in pilot_rows:
        pk = (clean_key(pr.get("estate_name", "")), norm_district(pr.get("district")))
        notes_l = norm_text(pr.get("notes")).lower()
        reasons = []
        tag = "hold_account"
        if norm_text(pr.get("corporate_review")) != "Pass":
            reasons.append(f"pilot corporate_review={norm_text(pr.get('corporate_review')) or 'blank'}")
        if norm_text(pr.get("owner_approved")).lower() == "no":
            reasons.append("pilot owner_approved=No")
        if "dispute" in notes_l or "legal heirs" in norm_text(pr.get("ownership")).lower() or "unresolved" in norm_text(pr.get("ownership")).lower():
            reasons.append("ownership dispute / unresolved buying authority")
            tag = "hold_identity"
        od = (clean_key(pr.get("ownership", "")), (norm_text(pr.get("contact_first_name")) + norm_text(pr.get("contact_last_name"))).lower())
        if od[0] and od[1] and "unverified" not in norm_text(pr.get("ownership")).lower():
            if od in seen_owner_dm or "shares owner" in notes_l:
                reasons.append(f"shares owner/decision-maker with pilot account {seen_owner_dm.get(od, 'another pilot account')}")
            else:
                seen_owner_dm[od] = norm_text(pr.get("estate_name"))
        if reasons:
            pilot_holds[pk] = (tag, "Sep-2026 pilot hold: " + "; ".join(reasons))

    maps_places = []
    if os.path.exists(MAPS_FILE):
        with open(MAPS_FILE, "r", encoding="utf-8") as f:
            maps_places = json.load(f)

    # Index TTWD by clean_key
    ttwd_by_ck = {}
    for t in ttwd_rows:
        ck = clean_key(t.get("estate_name", ""))
        if ck:
            ttwd_by_ck.setdefault(ck, []).append(t)

    # Build canonical organized estate records starting from Tea Board 669
    units = []  # unified list of dicts before relational export

    for r in tb_rows:
        raw_name = norm_text(r["estate_name"])
        reg_raw = norm_text(r["tb_reg_no"])
        clean_disp = tb_stripped_name(raw_name, reg_raw)
        # Reconstruct full reg_no if split
        m_split = re.search(r"\s+([A-Z])$", raw_name.upper())
        full_reg = f"{m_split.group(1)}-{reg_raw}" if (m_split and reg_raw.isdigit()) else reg_raw
        # Registration numbers leaked into the name (e.g. "X G54, G52 (RC-631)"): strip from name, keep as reg_no
        stripped = strip_reg_leak(clean_disp)
        if stripped != clean_disp:
            leaked = norm_text(re.sub(re.escape(stripped), "", clean_disp, count=1, flags=re.IGNORECASE)).strip(" ,;-")
            if leaked and full_reg.strip().upper() in ("", "NOT AVAILABLE", "-"):
                full_reg = leaked
            clean_disp = stripped
        dist = norm_district(r["district"]) or "Dibrugarh"
        region = REGIONS.get(dist, "Upper Assam")

        u = {
            "unit_type": "Organized Estate",
            "name": clean_disp,
            "raw_tb_name": raw_name,
            "district": dist,
            "region": region,
            "reg_no": full_reg,
            "regs_set": extract_all_regs(full_reg),
            "clean_key": clean_key(clean_disp),
            "core_key": core_blf_key(clean_disp),
            "aliases": [(raw_name, "tea_board_registered_planters_2019")],
            "company": "",
            "company_sources": [],
            "company_status": "",
            "decision_maker": "",
            "dm_title": "",
            "hq_city": "",
            "hq_address": "",
            "estate_address": "",
            "phone": "",
            "phone_status": "",
            "email": "",
            "email_status": "",
            "all_contacts": [],
            "tea_area_ha": None,
            "grant_area_ha": None,
            "scale": "",
            "marks": set(),
            "atepfo_code": "",
            "trustea_vc_no": "",
            "maps_url": "",
            "evidence": [
                (
                    "teaboard_final_notice",
                    f"Registered tea garden #{full_reg} in {dist}, Assam.",
                    "https://www.teaboard.gov.in/pdf/Final_Notice_to_all_registered_tea_planters_pdf2724.pdf",
                )
            ],
            "sources_used": {"tea_board_registered_planters_2019"},
            "pilot": None,
            "audit": None,
            "maps": None,
            "dir_row": None,
            "marks_rows": [],
            "exclusion_tag": "",
            "exclusion_reason": "",
            "review_items": [],
            "status_confirmed": False,
        }
        units.append(u)

    def build_indexes(unit_list):
        by_reg = {}
        by_ck = {}
        by_dist = {}
        for idx, u in enumerate(unit_list):
            for rk in u["regs_set"]:
                by_reg.setdefault(rk, []).append(idx)
            if u["clean_key"]:
                by_ck.setdefault(u["clean_key"], []).append(idx)
            by_dist.setdefault(u["district"], []).append(idx)
        return by_reg, by_ck, by_dist

    def compat_indices(dist):
        d = norm_district(dist)
        if not d:
            return range(len(units))
        out = list(by_dist.get(d, []))
        for pair in COMPATIBLE_DISTRICTS:
            if d in pair:
                other = next(iter(pair - {d}))
                out.extend(by_dist.get(other, []))
        return out

    def find_matching_estate(name, dist="", reg_str="", allow_same_dist_diff_reg=False, owner_hint="", cross_dist_if_exact_reg=False):
        ck = clean_key(name)
        ck_core = core_blf_key(name)
        regs = extract_all_regs(reg_str, name)
        d = norm_district(dist)

        # 1. Registration number match + compatible name or district (or exact reg+name across districts)
        for rk in regs:
            for idx in by_reg.get(rk, []):
                u = units[idx]
                compat_dist = districts_compatible(d, u["district"])
                if not compat_dist and not (cross_dist_if_exact_reg and len(rk) >= 3 and ck == u["clean_key"]):
                    continue
                sim = difflib.SequenceMatcher(None, ck, u["clean_key"]).ratio() if (ck and u["clean_key"]) else 0.0
                sim_core = difflib.SequenceMatcher(None, ck_core, u["core_key"]).ratio() if (ck_core and u["core_key"]) else 0.0
                if ck == u["clean_key"] or sim >= 0.75 or sim_core >= 0.72:
                    return idx
                contained = bool(ck and u["clean_key"] and (ck in u["clean_key"] or u["clean_key"] in ck))
                if (sim >= 0.60 or contained) and d and d == u["district"]:
                    # Low-confidence: reg no + exact district agree, name only loosely similar. Accept but log for review.
                    u["review_items"].append(f"Loose reg-number match: '{name}' ({dist or '-'}) ~ '{u['name']}' via reg {rk} (name sim {sim:.2f})")
                    return idx

        # 2. Exact clean_key + compatible district
        if ck in by_ck:
            compat_hits = [idx for idx in by_ck[ck] if districts_compatible(d, units[idx]["district"])]
            for idx in compat_hits:
                u = units[idx]
                if regs and u["regs_set"] and regs.isdisjoint(u["regs_set"]):
                    both_numeric = any(x.isdigit() for x in regs) and any(x.isdigit() for x in u["regs_set"])
                    if both_numeric:
                        same_dist = (d == u["district"])
                        same_owner = bool(owner_hint and u["company"] and clean_key(owner_hint) == clean_key(u["company"]))
                        reg_sim = max(
                            (difflib.SequenceMatcher(None, r1, r2).ratio() for r1 in regs for r2 in u["regs_set"]),
                            default=0.0,
                        )
                        if not (allow_same_dist_diff_reg and len(compat_hits) == 1 and (same_dist or same_owner or reg_sim >= 0.75 or not u["company"])):
                            continue
                return idx

        # 3. High-confidence fuzzy match (>=0.87) within compatible district
        if ck and len(ck) >= 4:
            best_score, best_idx = 0.0, None
            for idx in compat_indices(d):
                u = units[idx]
                if not u["clean_key"]:
                    continue
                score = difflib.SequenceMatcher(None, ck, u["clean_key"]).ratio()
                if score > best_score:
                    best_score, best_idx = score, idx
            if best_score >= 0.87 and best_idx is not None:
                u = units[best_idx]
                if regs and u["regs_set"] and regs.isdisjoint(u["regs_set"]):
                    both_numeric = any(x.isdigit() for x in regs) and any(x.isdigit() for x in u["regs_set"])
                    if both_numeric:
                        same_dist = (d == u["district"])
                        same_owner = bool(owner_hint and u["company"] and clean_key(owner_hint) == clean_key(u["company"]))
                        if not (allow_same_dist_diff_reg and (same_dist or same_owner)):
                            return None
                return best_idx
        return None

    # Step B: Merge raw_directory_assam.csv (761 official Tea Board Directory rows)
    by_reg, by_ck, by_dist = build_indexes(units)
    dir_matched = 0
    dir_added = 0

    for dr in dir_rows:
        d_name = strip_reg_leak(dr["estate_name"])
        d_dist = norm_district(dr["district"])
        d_reg = norm_text(dr["reg_no"])
        d_owner = norm_text(dr.get("owner_entity", ""))
        idx = find_matching_estate(d_name, d_dist, d_reg, allow_same_dist_diff_reg=True, owner_hint=d_owner, cross_dist_if_exact_reg=True)

        if idx is not None:
            dir_matched += 1
            u = units[idx]
            u["dir_row"] = dr
            u["sources_used"].add("tea_board_directory_assam")
            if d_name != u["name"]:
                u["aliases"].append((d_name, "tea_board_directory_assam"))
            if d_reg and not u["reg_no"]:
                u["reg_no"] = d_reg
            u["regs_set"] |= extract_all_regs(d_reg)
        else:
            dir_added += 1
            dist = d_dist or "Dibrugarh"
            u = {
                "unit_type": "Organized Estate",
                "name": d_name,
                "raw_tb_name": d_name,
                "district": dist,
                "region": REGIONS.get(dist, "Upper Assam"),
                "reg_no": d_reg or "-",
                "regs_set": extract_all_regs(d_reg),
                "clean_key": clean_key(d_name),
                "core_key": core_blf_key(d_name),
                "aliases": [(d_name, "tea_board_directory_assam")],
                "company": "",
                "company_sources": [],
                "company_status": "",
                "decision_maker": "",
                "dm_title": "",
                "hq_city": "",
                "hq_address": "",
                "estate_address": "",
                "phone": "",
                "phone_status": "",
                "email": "",
                "email_status": "",
                "all_contacts": [],
                "tea_area_ha": None,
                "grant_area_ha": None,
                "scale": "",
                "marks": set(),
                "atepfo_code": "",
                "trustea_vc_no": "",
                "maps_url": "",
                "evidence": [],
                "sources_used": {"tea_board_directory_assam"},
                "pilot": None,
                "audit": None,
                "maps": None,
                "dir_row": dr,
                "marks_rows": [],
                "exclusion_tag": "",
                "exclusion_reason": "",
                "review_items": [],
                "status_confirmed": True,
            }
            units.append(u)
            by_reg, by_ck, by_dist = build_indexes(units)

        # Apply directory fields to u
        u["company_status"] = norm_text(dr.get("company_status", ""))
        u["estate_address"] = norm_text(dr.get("estate_address", ""))
        try:
            ta = float(dr["tea_area_ha"]) if norm_text(dr.get("tea_area_ha")) else None
        except ValueError:
            ta = None
        try:
            ga = float(dr["grant_area_ha"]) if norm_text(dr.get("grant_area_ha")) else None
        except ValueError:
            ga = None
        if ta and ta > 0:
            u["tea_area_ha"] = ta
        if ga and ga > 0:
            u["grant_area_ha"] = ga

        owner_ent = strip_reg_leak(dr.get("owner_entity", ""))
        owner_addr = norm_text(dr.get("owner_address", ""))
        ceo_name = norm_text(dr.get("ceo_name", ""))
        if owner_ent:
            u["company"] = owner_ent
            u["company_sources"].append(("tea_board_directory", owner_ent))
        if owner_addr:
            u["hq_address"] = owner_addr
        elif u["estate_address"] and not u["hq_address"]:
            u["hq_address"] = u["estate_address"]

        if norm_text(dr.get("hq_city")):
            u["hq_city"] = norm_text(dr["hq_city"])
        elif u["hq_address"]:
            u["hq_city"] = infer_hq_city(u["hq_address"], u["district"])

        if ceo_name and not looks_corporate(ceo_name):
            u["decision_maker"] = ceo_name.title()
            u["dm_title"] = "CEO / Manager"
        elif owner_ent and not looks_corporate(owner_ent):
            u["decision_maker"] = owner_ent.title()
            u["dm_title"] = "Proprietor / Owner"

        # Directory contacts (preserve all in all_contacts)
        dir_url = norm_text(dr.get("source_url")) or "https://www.teaboard.gov.in/pdf/notice/Tea%20Directory-Assam.pdf"
        owner_ph = norm_text(dr.get("owner_phone"))
        ceo_ph = norm_text(dr.get("ceo_phone"))
        est_ph = norm_text(dr.get("estate_phone"))
        owner_em = valid_email(dr.get("owner_email"))
        ceo_em = valid_email(dr.get("ceo_email"))
        est_em = valid_email(dr.get("estate_email"))

        best_dir_ph = owner_ph or ceo_ph or est_ph
        best_dir_em = owner_em or ceo_em or est_em
        if best_dir_ph and not u["phone"]:
            u["phone"] = best_dir_ph
            u["phone_status"] = "directory_official_needs_corroboration"
        if best_dir_em and not u["email"]:
            u["email"] = best_dir_em
            u["email_status"] = "directory_syntax_valid_unverified"

        if best_dir_em or best_dir_ph:
            u["all_contacts"].append({
                "contact_name": u["decision_maker"] or owner_ent or "-",
                "title": u["dm_title"] or "Owner / Office",
                "phone": best_dir_ph,
                "phone_status": "directory_official_needs_corroboration" if best_dir_ph else "",
                "email": best_dir_em,
                "email_status": "directory_syntax_valid_unverified" if best_dir_em else "",
                "source": dir_url,
            })

        assoc = norm_text(dr.get("association"))
        scale_txt = f"{ta:.2f} Ha tea" if ta else (f"{ga:.2f} Ha grant" if ga else "")
        u["evidence"].append((
            "teaboard_directory_assam",
            f"Tea Board Assam Directory (p.{dr.get('source_page','')}, Reg #{d_reg or '-'}): {scale_txt}. Owner: {owner_ent or '-'}. Assoc: {assoc or '-'}.",
            dir_url,
        ))

    # Step C: TTWD corroboration
    for u in units:
        hits = ttwd_by_ck.get(u["clean_key"], [])
        for h in hits:
            if districts_compatible(u["district"], h["district"]):
                u["sources_used"].add("ttwd_assam_list")
                if norm_text(h["estate_name"]) != u["name"]:
                    u["aliases"].append((norm_text(h["estate_name"]), "ttwd_assam_list"))
                u["evidence"].append((
                    "ttwd_assam_list",
                    f"Listed in Assam Tea Tribes Welfare Dept (TTWD) directory under {h['district']} district.",
                    h["source_url"],
                ))
                break

    # Rebuild indexes after Step B
    by_reg, by_ck, by_dist = build_indexes(units)

    # Step D: Merge Pilot Data (strict compatible district; add unmatched pilot estates cleanly)
    pilot_matched = 0
    pilot_added = 0
    for pr in pilot_rows:
        p_name = norm_text(pr["estate_name"])
        p_dist = norm_district(pr["district"]) or "Dibrugarh"
        idx = find_matching_estate(p_name, p_dist)
        if idx is None:
            pilot_added += 1
            p_name = strip_reg_leak(p_name)
            units.append({
                "unit_type": "Organized Estate",
                "name": p_name,
                "raw_tb_name": p_name,
                "district": p_dist,
                "region": REGIONS.get(p_dist, "Upper Assam"),
                "reg_no": "-",
                "regs_set": set(),
                "clean_key": clean_key(p_name),
                "core_key": core_blf_key(p_name),
                "aliases": [(p_name, "pilot_research_202609")],
                "company": "",
                "company_sources": [],
                "company_status": "",
                "decision_maker": "",
                "dm_title": "",
                "hq_city": "",
                "hq_address": "",
                "estate_address": "",
                "phone": "",
                "phone_status": "",
                "email": "",
                "email_status": "",
                "all_contacts": [],
                "tea_area_ha": None,
                "grant_area_ha": None,
                "scale": "",
                "marks": set(),
                "atepfo_code": "",
                "trustea_vc_no": "",
                "maps_url": "",
                "evidence": [],
                "sources_used": {"pilot_research_202609"},
                "pilot": None,
                "audit": None,
                "maps": None,
                "dir_row": None,
                "marks_rows": [],
                "exclusion_tag": "",
                "exclusion_reason": "",
                "review_items": [],
                "status_confirmed": True,
            })
            idx = len(units) - 1
            by_reg, by_ck, by_dist = build_indexes(units)
        else:
            pilot_matched += 1
        u = units[idx]
        u["pilot"] = pr
        u["status_confirmed"] = True
        u["sources_used"].add("pilot_research_202609")
        if p_name != u["name"]:
            u["aliases"].append((p_name, "pilot_research_202609"))

        ownership = norm_text(pr.get("ownership"))
        if ownership and "unverified" not in ownership.lower():
            u["company"] = ownership
            u["company_sources"].append(("pilot_audit", ownership))

        dm = f"{norm_text(pr.get('contact_first_name'))} {norm_text(pr.get('contact_last_name'))}".strip()
        if dm:
            u["decision_maker"] = dm
            u["dm_title"] = norm_text(pr.get("contact_title")) or "Owner / Director"

        if norm_text(pr.get("location")):
            u["hq_address"] = norm_text(pr["location"])
            u["hq_city"] = infer_hq_city(u["hq_address"], u["district"])

        try:
            pha = float(pr["hectares"]) if norm_text(pr.get("hectares")) else None
        except ValueError:
            pha = None
        if pha and pha > 0:
            u["tea_area_ha"] = pha

        p_email = valid_email(pr.get("contact_email"))
        ext_status = norm_text(pr.get("external_validation_status")).lower()
        ext_sub = norm_text(pr.get("external_validation_substatus")).lower()
        snov_st = norm_text(pr.get("snov_status"))
        email_st = ext_sub or snov_st or "unverified"
        if ext_status == "invalid" or snov_st.lower() == "invalid":
            email_st = f"invalid_{ext_sub or 'bounced'}"

        if p_email:
            u["all_contacts"].append({
                "contact_name": dm or u["decision_maker"] or "-",
                "title": u["dm_title"] or "Owner / Director",
                "phone": "",
                "phone_status": "",
                "email": p_email,
                "email_status": email_st,
                "source": norm_text(pr.get("contact_source_url")) or norm_text(pr.get("account_source_urls")) or "sep-2026-pilot/prospects.csv",
            })
            # Only promote to master email if NOT invalid!
            if not email_st.startswith("invalid"):
                u["email"] = p_email
                u["email_status"] = email_st

        u["evidence"].append((
            "official_pilot_audit",
            f"Pilot research ({pr.get('account_verified_date','')}). Ownership: {ownership or '-'}. Corporate review: {pr.get('corporate_review','')}. Active sales: {pr.get('active_sales_discussion','')}.",
            norm_text(pr.get("account_source_urls")) or "marketing/outreach/sep-2026-pilot/prospects.csv",
        ))

    # Step E: Merge raw_marks_assam.csv onto Organized Estates, and collect standalone BLFs/GTAC units
    unmatched_marks = []
    marks_matched = 0

    for mr in marks_rows:
        m_name = norm_text(mr["estate_name"])
        m_dist = norm_district(mr["district"])
        m_reg = norm_text(mr["gtac_reg_no"])
        m_comp_hint = norm_text(mr.get("owning_company"))
        idx = find_matching_estate(m_name, m_dist, m_reg, owner_hint=m_comp_hint)

        # Fallback: match if clean_key matches uniquely when m_dist is empty OR came from placeholder Assam_Tea_Master_Registry/missing source
        if idx is None and (not m_dist or mr.get("district_source") in ("", "Assam_Tea_Master_Registry")):
            ck = clean_key(m_name)
            if ck in by_ck and len(by_ck[ck]) == 1:
                idx = by_ck[ck][0]
            elif ck in by_ck and m_comp_hint:
                for cand_i in by_ck[ck]:
                    if clean_key(m_comp_hint) == clean_key(units[cand_i]["company"]):
                        idx = cand_i
                        break
            elif m_comp_hint and not m_dist:
                # Match corporate-named row like "LANKASHI TEA & SEEDS ESTATES PVT. LTD" to its unique estate company
                comp_ck = core_blf_key(m_comp_hint)
                comp_hits = [i for i, u in enumerate(units) if u["company"] and (clean_key(u["company"]) == clean_key(m_comp_hint) or (comp_ck and difflib.SequenceMatcher(None, comp_ck, core_blf_key(u["company"])).ratio() >= 0.90))]
                if len(comp_hits) == 1:
                    idx = comp_hits[0]

        if idx is not None:
            marks_matched += 1
            u = units[idx]
            u["marks_rows"].append(mr)
            u["sources_used"].add("gtac_trustea_atepfo")
            if m_name != u["name"]:
                u["aliases"].append((m_name, "gtac_trustea_atepfo"))
            if m_reg:
                u["regs_set"] |= extract_all_regs(m_reg)
                if u["reg_no"] in ("", "-") or (m_reg not in u["reg_no"] and len(u["reg_no"]) < 20):
                    u["reg_no"] = f"{u['reg_no']} ({m_reg})" if u["reg_no"] not in ("", "-") else m_reg
            for mk in [x.strip() for x in norm_text(mr.get("marks")).split(",") if x.strip()]:
                u["marks"].add(mk)
            if norm_text(mr.get("atepfo_code")) and not u["atepfo_code"]:
                u["atepfo_code"] = norm_text(mr["atepfo_code"])
            if norm_text(mr.get("trustea_vc_no")) and not u["trustea_vc_no"]:
                u["trustea_vc_no"] = norm_text(mr["trustea_vc_no"])

            m_comp = norm_text(mr.get("owning_company"))
            if m_comp:
                u["company_sources"].append(("gtac_trustea", m_comp))
                # Use GTAC/Trustea company if Tea Board missing OR Tea Board listed an individual while GTAC lists corporate entity
                if not u["company"] or (not looks_corporate(u["company"]) and looks_corporate(m_comp)):
                    u["company"] = m_comp

            m_ph = norm_text(mr.get("phone"))
            m_ph_st = norm_text(mr.get("phone_verification_status"))
            if m_ph and m_ph_st in ("verified_public_business_line", "pilot_research_verified"):
                u["phone"] = m_ph
                u["phone_status"] = m_ph_st
                u["all_contacts"].append({
                    "contact_name": norm_text(mr.get("decision_maker")) or u["decision_maker"] or "-",
                    "title": norm_text(mr.get("decision_maker_role")) or "Office / Management",
                    "phone": m_ph,
                    "phone_status": m_ph_st,
                    "email": "",
                    "email_status": "",
                    "source": norm_text(mr.get("phone_source")) or norm_text(mr.get("source_urls")),
                })

            m_em = valid_email(mr.get("email"))
            m_em_st = norm_text(mr.get("email_verification_status")).lower()
            if m_em:
                u["all_contacts"].append({
                    "contact_name": norm_text(mr.get("decision_maker")) or u["decision_maker"] or "-",
                    "title": norm_text(mr.get("decision_maker_role")) or "Office",
                    "phone": "",
                    "phone_status": "",
                    "email": m_em,
                    "email_status": m_em_st or "unverified",
                    "source": norm_text(mr.get("source_urls")),
                })
                if not u["email"] and "invalid" not in m_em_st:
                    u["email"] = m_em
                    u["email_status"] = m_em_st or "unverified"

            if norm_text(mr.get("decision_maker")) and not u["decision_maker"]:
                u["decision_maker"] = norm_text(mr["decision_maker"])
                u["dm_title"] = norm_text(mr.get("decision_maker_role")) or "Owner / Manager"

            if u["tea_area_ha"] is None and norm_text(mr.get("hectares")):
                try:
                    u["tea_area_ha"] = float(mr["hectares"])
                except ValueError:
                    pass

            if norm_text(mr.get("source_urls")):
                u["evidence"].append((
                    "gtac_trustea_atepfo",
                    f"Marks/Reg: {m_reg or '-'}; ATEPFO: {mr.get('atepfo_code') or '-'}; Operator: {m_comp or '-'}; Marks: {mr.get('marks') or '-'}.",
                    norm_text(mr["source_urls"]),
                ))
        else:
            unmatched_marks.append(mr)

    # Step F: Deduplicate standalone BLFs / GTAC factories from unmatched_marks
    blf_clusters = []  # list of dicts representing clustered standalone BLFs
    for mr in unmatched_marks:
        ut = mr["unit_type"]
        m_name = norm_text(mr["estate_name"])
        m_reg = norm_text(mr["gtac_reg_no"])
        srcs = norm_text(mr.get("sources"))
        is_blf_type = ut in ("Bought Leaf Factory (BLF)", "Tea Unit / Factory (GTAC)")
        # Include standalone BLFs/GTAC units, or Estate+BLF units that have GTAC/Trustea proof
        if not is_blf_type and not (ut == "Estate + BLF" and (m_reg or "trustea" in srcs)):
            continue
        # Skip low-signal ATEPFO-only rows with no company, no marks, no reg_no, and not in Trustea/audit
        if not m_reg and "trustea" not in srcs and "assam_phone_audit" not in srcs and not norm_text(mr.get("owning_company")):
            continue

        ck_blf = core_blf_key(m_name)
        rc_set = extract_all_regs(m_reg)
        m_dist = norm_district(mr["district"])

        # Find existing cluster
        target_cluster = None
        for cl in blf_clusters:
            if rc_set and cl["regs_set"] and not rc_set.isdisjoint(cl["regs_set"]):
                target_cluster = cl
                break
            if ck_blf and ck_blf == cl["core_key"]:
                # Don't merge if both have conflicting GTAC reg numbers
                if rc_set and cl["regs_set"] and rc_set.isdisjoint(cl["regs_set"]):
                    continue
                if districts_compatible(m_dist, cl["district"]):
                    target_cluster = cl
                    break

        if target_cluster is None:
            target_cluster = {
                "names": [m_name],
                "core_key": ck_blf,
                "clean_key": clean_key(m_name),
                "regs_set": set(rc_set),
                "district": m_dist,
                "rows": [mr],
                "unit_type": "Bought Leaf Factory (BLF)",
            }
            blf_clusters.append(target_cluster)
        else:
            target_cluster["names"].append(m_name)
            target_cluster["regs_set"] |= rc_set
            if not target_cluster["district"] and m_dist:
                target_cluster["district"] = m_dist
            target_cluster["rows"].append(mr)

    # Also check legacy raw_vc_entities_assam.csv for any BLF not already covered
    existing_core_keys = {u["core_key"] for u in units if u["core_key"]} | {c["core_key"] for c in blf_clusters if c["core_key"]}
    existing_comp_keys = {clean_key(u["company"]) for u in units if u["company"]}
    for vr in vc_rows:
        v_name = norm_text(vr["entity_name"])
        if not any(term in v_name.upper() for term in ["BLF", "BOUGHT LEAF", "UDYOG", "INDUSTRIES", "CHA UDYOG", "AGRO", "FACTORY"]):
            continue
        ck_v = core_blf_key(v_name)
        if clean_key(v_name) in existing_comp_keys:
            continue
        if ck_v and ck_v not in existing_core_keys and len(ck_v) >= 4:
            # Make sure it's not a substring of an existing organized estate key
            if any(len(u["clean_key"]) >= 5 and (u["clean_key"] in clean_key(v_name) or clean_key(v_name) in u["clean_key"]) for u in units):
                continue
            existing_core_keys.add(ck_v)
            blf_clusters.append({
                "names": [v_name],
                "core_key": ck_v,
                "clean_key": clean_key(v_name),
                "regs_set": set(),
                "district": "",
                "rows": [{
                    "estate_name": v_name,
                    "owning_company": v_name,
                    "marks": norm_text(vr.get("marks")),
                    "gtac_reg_no": "",
                    "atepfo_code": "",
                    "trustea_vc_no": "",
                    "district": "",
                    "post_office": "",
                    "pin_code": "",
                    "certified_volume_mkg": "",
                    "phone": "",
                    "phone_verification_status": "",
                    "email": "",
                    "email_verification_status": "",
                    "decision_maker": "",
                    "decision_maker_role": "",
                    "source_urls": "marketing/outreach/north-bengal-intelligence/sources/scribd/VC_entities_list_180723.pdf",
                    "sources": "trustea_vc_2023",
                }],
                "unit_type": "Bought Leaf Factory (BLF)",
            })

    blf_start_idx = len(units)
    for cl in blf_clusters:
        disp_name = choose_clean_blf_name(cl["names"])
        dist = cl["district"] or "Dibrugarh"
        dist_inferred = not bool(cl["district"])
        if dist_inferred:
            for d_known in REGIONS:
                if d_known.upper() in disp_name.upper():
                    dist = d_known
                    dist_inferred = False
                    break

        region = REGIONS.get(dist, "Upper Assam")
        comp = ""
        reg_nos = []
        marks_set = set()
        atepfo = ""
        vc_no = ""
        vol_mkg = ""
        po_addr = ""
        phone = ""
        phone_st = ""
        email = ""
        email_st = ""
        dm = ""
        dm_role = ""
        ev_list = []
        all_c = []
        aliases = [(n, "gtac_trustea_blf") for n in dict.fromkeys(cl["names"])]

        for r in cl["rows"]:
            if norm_text(r.get("owning_company")) and not comp:
                comp = norm_text(r["owning_company"])
            if norm_text(r.get("gtac_reg_no")) and r["gtac_reg_no"] not in reg_nos:
                reg_nos.append(norm_text(r["gtac_reg_no"]))
            for mk in [x.strip() for x in norm_text(r.get("marks")).split(",") if x.strip()]:
                marks_set.add(mk)
            if norm_text(r.get("atepfo_code")) and not atepfo:
                atepfo = norm_text(r["atepfo_code"])
            if norm_text(r.get("trustea_vc_no")) and not vc_no:
                vc_no = norm_text(r["trustea_vc_no"])
            if norm_text(r.get("certified_volume_mkg")) and not vol_mkg:
                vol_mkg = norm_text(r["certified_volume_mkg"])
            if norm_text(r.get("post_office")) and not po_addr:
                pin = norm_text(r.get("pin_code"))
                po_addr = f"P.O. {norm_text(r['post_office'])}, {dist}, Assam" + (f" {pin}" if pin else "")
            if norm_text(r.get("phone")) and norm_text(r.get("phone_verification_status")) in ("verified_public_business_line", "pilot_research_verified"):
                phone = norm_text(r["phone"])
                phone_st = norm_text(r["phone_verification_status"])
                all_c.append({
                    "contact_name": norm_text(r.get("decision_maker")) or "-",
                    "title": norm_text(r.get("decision_maker_role")) or "Factory Office",
                    "phone": phone,
                    "phone_status": phone_st,
                    "email": "",
                    "email_status": "",
                    "source": norm_text(r.get("phone_source")) or norm_text(r.get("source_urls")),
                })
            em = valid_email(r.get("email"))
            if em:
                em_st = norm_text(r.get("email_verification_status")) or "unverified"
                all_c.append({
                    "contact_name": norm_text(r.get("decision_maker")) or "-",
                    "title": norm_text(r.get("decision_maker_role")) or "Factory Office",
                    "phone": "",
                    "phone_status": "",
                    "email": em,
                    "email_status": em_st,
                    "source": norm_text(r.get("source_urls")),
                })
                if not email and "invalid" not in em_st.lower():
                    email = em
                    email_st = em_st
            if norm_text(r.get("decision_maker")) and not dm:
                dm = norm_text(r["decision_maker"])
                dm_role = norm_text(r.get("decision_maker_role")) or "Owner / Director"
            if norm_text(r.get("source_urls")):
                ev_list.append((
                    "gtac_trustea_blf",
                    f"BLF unit ({r.get('sources','')}). Reg: {r.get('gtac_reg_no') or '-'}. Operator: {r.get('owning_company') or '-'}. Marks: {r.get('marks') or '-'}.",
                    norm_text(r["source_urls"]),
                ))

        reg_display = " / ".join(reg_nos) if reg_nos else (atepfo or "Trustea Certified")
        units.append({
            "unit_type": "Bought Leaf Factory (BLF)",
            "name": disp_name,
            "raw_tb_name": disp_name,
            "district": dist,
            "district_inferred": dist_inferred,
            "region": region,
            "reg_no": reg_display,
            "regs_set": cl["regs_set"],
            "clean_key": clean_key(disp_name),
            "core_key": cl["core_key"],
            "aliases": aliases,
            "company": comp or disp_name,
            "company_sources": [("gtac_trustea", comp)] if comp else [],
            "company_status": "",
            "decision_maker": dm,
            "dm_title": dm_role,
            "hq_city": infer_hq_city(po_addr, dist),
            "hq_address": po_addr or f"{dist}, Assam",
            "estate_address": po_addr,
            "phone": phone,
            "phone_status": phone_st,
            "email": email,
            "email_status": email_st,
            "all_contacts": all_c,
            "tea_area_ha": None,
            "grant_area_ha": None,
            "scale": f"BLF ({vol_mkg} M kg)" if vol_mkg else "BLF Processing",
            "marks": marks_set,
            "atepfo_code": atepfo,
            "trustea_vc_no": vc_no,
            "maps_url": "",
            "evidence": ev_list,
            "sources_used": {"gtac_trustea_blf"},
            "pilot": None,
            "audit": None,
            "maps": None,
            "dir_row": None,
            "marks_rows": cl["rows"],
            "exclusion_tag": "",
            "exclusion_reason": "",
            "review_items": [],
            "status_confirmed": True,
        })

    # Step G: Apply assam_phone_audit_2026-11-20.csv (district fixes, exclusions, active_sales, holds)
    by_reg, by_ck, by_dist = build_indexes(units)
    for ar in audit_rows:
        a_name = norm_text(ar["estate"])
        a_sup_dist = norm_district(ar.get("supported_district"))
        a_reg_dist = norm_district(ar.get("registry_district"))
        a_rc = norm_text(ar.get("identity_reference"))
        a_op = norm_text(ar.get("published_operator"))
        a_unit = norm_text(ar.get("auction_or_published_unit"))

        # Find matching unit carefully: prefer exact raw_tb_name / canonical name match first
        # so "PADUMANI" (380) matches "PADUMANI" rather than "PADUMANI TEA ESTATE" (1437/RC-535)
        idx = None
        a_name_u = a_name.upper()
        for i, u in enumerate(units):
            if u["raw_tb_name"].upper() == a_name_u and (districts_compatible(a_sup_dist or a_reg_dist, u["district"]) or u.get("district_inferred")):
                idx = i
                break
        if idx is None:
            idx = find_matching_estate(a_name, a_sup_dist or a_reg_dist, a_rc)
        if idx is None and a_unit:
            idx = find_matching_estate(a_unit, a_sup_dist or a_reg_dist, a_rc)
        if idx is None:
            # Try core_blf_key match for BLFs where registry_district was placeholder Dibrugarh
            ck_b = core_blf_key(a_name)
            for i, u in enumerate(units):
                if ck_b and u["core_key"] == ck_b and (districts_compatible(a_sup_dist, u["district"]) or u.get("district_inferred") or a_reg_dist == u["district"]):
                    idx = i
                    break
        if idx is None:
            continue

        u = units[idx]
        u["audit"] = ar
        if a_sup_dist and (u.get("district_inferred") or u["unit_type"] == "Bought Leaf Factory (BLF)"):
            u["district"] = a_sup_dist
            u["region"] = REGIONS.get(a_sup_dist, u["region"])
            if not u["hq_city"] or u["hq_city"] == "Dibrugarh":
                u["hq_city"] = a_sup_dist
            if u["hq_address"] == "Dibrugarh, Assam":
                u["hq_address"] = f"{a_sup_dist}, Assam"

        if a_op and (not u["company"] or u["company"] == u["name"]):
            u["company"] = a_op
            u["company_sources"].append(("phone_audit", a_op))
        if a_rc and a_rc.startswith("RC-") and a_rc not in u["reg_no"]:
            u["reg_no"] = f"{u['reg_no']} ({a_rc})" if u["reg_no"] not in ("", "-") else a_rc

        ev_src = norm_text(ar.get("reason_source")) or norm_text(ar.get("identity_source")) or norm_text(ar.get("district_source")) or "marketing/outreach/filtered/assam_phone_audit_2026-11-20.csv"
        u["evidence"].append((
            "phone_audit_2026_11_20",
            f"Audit status={ar.get('calling_status','')}: {ar.get('reason','') or ar.get('published_operator','')}",
            ev_src,
        ))

    # Step G2: Resolve duplicate reg_no pairs (merge stub rows into richer rows; log the rest)
    def primary_reg(u):
        r = norm_text(u["reg_no"]).upper()
        if not r or r in ("-", "NOT AVAILABLE", "NOT REGISTERED", "TRUSTEA CERTIFIED") or u["unit_type"] != "Organized Estate":
            return ""
        return re.sub(r"[^A-Z0-9]", "", re.split(r"[/(]", r)[0])

    def is_stub(u):
        return (not u["dir_row"] and not u["pilot"] and not u["marks_rows"]
                and (not u["company"] or u["company"] == u["name"]) and not u["tea_area_ha"])

    reg_groups = {}
    for i, u in enumerate(units):
        pr_ = primary_reg(u)
        if pr_:
            reg_groups.setdefault(pr_, []).append(i)
    drop_idx = set()
    dup_merged = 0
    dup_logged = 0
    for rk, idxs in reg_groups.items():
        if len(idxs) < 2:
            continue
        rich = [i for i in idxs if not is_stub(units[i])]
        stubs = [i for i in idxs if is_stub(units[i])]
        if rich and stubs:
            keep = rich[0]
            for si in stubs:
                s_u, k_u = units[si], units[keep]
                same_name = s_u["clean_key"] == k_u["clean_key"] or (s_u["clean_key"] and k_u["clean_key"] and (s_u["clean_key"] in k_u["clean_key"] or k_u["clean_key"] in s_u["clean_key"]))
                if same_name or districts_compatible(s_u["district"], k_u["district"]) and s_u["district"] == k_u["district"]:
                    k_u["aliases"].extend(s_u["aliases"])
                    k_u["evidence"].extend(s_u["evidence"])
                    k_u["all_contacts"].extend(s_u["all_contacts"])
                    k_u["regs_set"] |= s_u["regs_set"]
                    k_u["sources_used"] |= s_u["sources_used"]
                    k_u["review_items"].append(f"Merged duplicate stub row '{s_u['name']}' ({s_u['district']}) sharing reg {rk}")
                    drop_idx.add(si)
                    dup_merged += 1
        remaining = [i for i in idxs if i not in drop_idx]
        if len(remaining) > 1:
            dup_logged += 1
            names = "; ".join(f"{units[i]['name']} ({units[i]['district']}, {units[i]['company']})" for i in remaining)
            for i in remaining:
                units[i]["review_items"].append(f"Reg no {rk} shared by distinct rows (source-registry reuse, not merged): {names}")
    units[:] = [u for i, u in enumerate(units) if i not in drop_idx]
    by_reg, by_ck, by_dist = build_indexes(units)

    # Same name + same district with different reg/company: flag for review (not merged)
    nd_groups = {}
    for u in units:
        if u["clean_key"]:
            nd_groups.setdefault((u["clean_key"], u["district"]), []).append(u)
    same_name_flagged = 0
    for grp in nd_groups.values():
        if len(grp) > 1:
            same_name_flagged += 1
            for u in grp:
                u["review_items"].append("Same name+district as " + ", ".join(f"reg {x['reg_no']} / {x['company']}" for x in grp if x is not u) + " (distinct estates, verify)")

    # Step H: Merge Google Maps HQ data (assam_hqs_scraped.json)
    def non_generic_tokens(s):
        return {
            t for t in re.findall(r"[A-Z0-9]{2,}", norm_text(s).upper())
            if t not in GENERIC_NAME_TOKENS
        }

    def is_valid_maps_place(mp):
        ms = mp.get("matchStatus", "")
        if ms == "not_found":
            return False
        if float(mp.get("matchScore") or 0) < 0.72:
            return False
        cat = (mp.get("category") or "").lower()
        found_name = norm_text(mp.get("foundName"))
        found_l = found_name.lower()
        if any(bad in cat for bad in MAPS_BAD_CATEGORIES):
            return False
        if any(bad in found_l for bad in MAPS_BAD_NAME_WORDS):
            return False
        if "wholesaler" in cat and "tea" not in found_l and "tea" not in cat:
            return False
        # Require >= 1 non-generic token overlap between targetName/targetCompany and foundName
        target_tokens = non_generic_tokens(mp.get("targetName", "")) | non_generic_tokens(mp.get("targetCompany", ""))
        found_tokens = non_generic_tokens(found_name)
        if not target_tokens:
            # If target name is entirely generic words, require exact clean_key or >= 2 non-location shared words
            stop_generic = {"PVT", "PRIVATE", "LTD", "LIMITED", "AND", "TEA", "ASSAM", "MANUFACTURING", "INDUSTRIES", "COMPANY"}
            t_all = {t for t in re.findall(r"[A-Z0-9]{3,}", (norm_text(mp.get("targetName", "")) + " " + norm_text(mp.get("targetCompany", ""))).upper()) if t not in stop_generic}
            f_all = {t for t in re.findall(r"[A-Z0-9]{3,}", found_name.upper()) if t not in stop_generic}
            if len(t_all & f_all) < 2 and clean_key(mp.get("targetName", "")) != clean_key(found_name):
                return False
        elif found_tokens and target_tokens.isdisjoint(found_tokens):
            return False
        # Ignore generic city-only addresses with no street
        addr = norm_text(mp.get("formattedAddress"))
        if addr.count(",") <= 1 and len(addr) < 25:
            return False
        return True

    maps_matched_count = 0
    if maps_places:
        # Index maps results by clean targetName and clean targetCompany
        maps_by_garden_ck = {}
        maps_by_comp_ck = {}
        for mp in maps_places:
            if not is_valid_maps_place(mp):
                continue

            tn_ck = clean_key(mp.get("targetName", ""))
            if tn_ck:
                maps_by_garden_ck.setdefault(tn_ck, []).append(mp)
            for ag in mp.get("associatedGardens", []) or []:
                ag_ck = clean_key(ag)
                if ag_ck:
                    maps_by_garden_ck.setdefault(ag_ck, []).append(mp)
            tc_ck = clean_key(mp.get("targetCompany", ""))
            if tc_ck:
                maps_by_comp_ck.setdefault(tc_ck, []).append(mp)

        def pick_best_map(candidates, u_dist):
            if not candidates:
                return None
            # Prefer matched over partial, and compatible district/Assam/Kolkata
            def rank(mp):
                s1 = 1 if mp.get("matchStatus") == "matched" else 0
                s2 = 1 if districts_compatible(u_dist, mp.get("district", "")) else 0
                s3 = 1 if mp.get("phone") else 0
                s4 = float(mp.get("matchScore") or 0)
                return (s1, s2, s3, s4)
            return max(candidates, key=rank)

        for u in units:
            cands = maps_by_garden_ck.get(u["clean_key"], [])
            if not cands and u["company"] and u["company"] != u["name"]:
                cands = maps_by_comp_ck.get(clean_key(u["company"]), [])
            mp = pick_best_map(cands, u["district"])
            if not mp:
                continue

            maps_matched_count += 1
            u["maps"] = mp
            u["sources_used"].add("google_maps_hq")
            if norm_text(mp.get("mapsUrl")):
                u["maps_url"] = norm_text(mp["mapsUrl"])

            # Maps is lowest precedence: only fill phone/address/city if missing from higher official/pilot sources
            mp_phone = norm_text(mp.get("phone"))
            if mp_phone and not u["phone"]:
                u["phone"] = mp_phone
                u["phone_status"] = "google_maps_matched"
                u["all_contacts"].append({
                    "contact_name": u["decision_maker"] or mp.get("foundName") or "-",
                    "title": "Google Maps Business Listing",
                    "phone": mp_phone,
                    "phone_status": "google_maps_matched",
                    "email": "",
                    "email_status": "",
                    "source": u["maps_url"] or "google_maps_hq",
                })

            mp_addr = norm_text(mp.get("formattedAddress"))
            if mp_addr and (not u["hq_address"] or u["hq_address"] == f"{u['district']}, Assam"):
                u["hq_address"] = mp_addr
                if norm_text(mp.get("city")):
                    u["hq_city"] = norm_text(mp["city"])
                else:
                    u["hq_city"] = infer_hq_city(mp_addr, u["district"])

            u["evidence"].append((
                "google_maps_hq",
                f"Google Maps ({mp.get('matchStatus')}): {mp.get('foundName','')} | {mp_addr}",
                u["maps_url"] or "google_maps_search",
            ))

    # Step H2: Maps URL hygiene. A URL shared by >2 distinct companies is a generic HQ listing, not an estate; drop it.
    url_companies = {}
    for u in units:
        if u["maps_url"]:
            url_companies.setdefault(u["maps_url"], set()).add(clean_key(u["company"]) or u["clean_key"])
    maps_generic_dropped = 0
    for u in units:
        if u["maps_url"] and len(url_companies[u["maps_url"]]) > 2:
            u["maps_url"] = ""
            u["maps"] = None
            maps_generic_dropped += 1

    # Step H3: Contact hygiene (phones, blocked/invalid emails)
    phones_dropped = 0
    phones_split = 0
    emails_blocked = 0
    for u in units:
        raw_ph = norm_text(u["phone"])
        if raw_ph:
            cp = clean_phone(raw_ph)
            if re.search(r"[/;,&]", raw_ph) and cp:
                phones_split += 1
            if not cp:
                phones_dropped += 1
                u["phone_status"] = ""
            u["phone"] = cp
        for c in u["all_contacts"]:
            if c["phone"]:
                c["phone"] = clean_phone(c["phone"])
            if c["email"] and c["email"].lower() in PILOT_INVALID_EMAILS:
                c["email_status"] = "invalid_pilot_blocked"
        if u["email"] and u["email"].lower() in PILOT_INVALID_EMAILS:
            emails_blocked += 1
            u["review_items"].append(f"Blocked email {u['email']} (Invalid in Sep-2026 pilot validation)")
            u["email"] = ""
            u["email_status"] = ""
        u["hq_address"] = strip_variation_selectors(u["hq_address"])
    all_contacts_dropped_empty = 0
    for u in units:
        before = len(u["all_contacts"])
        u["all_contacts"] = [c for c in u["all_contacts"] if c["phone"] or c["email"]]
        all_contacts_dropped_empty += before - len(u["all_contacts"])

    # Step I: Finalize Company, Exclusions, Conglomerates, Multi-estate counts
    for u in units:
        conglom = find_conglomerate_by_garden(u["name"])
        if conglom and not u["company"]:
            u["company"] = conglom["company"]
            u["hq_city"] = u["hq_city"] or conglom["hq_city"]
            u["hq_address"] = u["hq_address"] or conglom["hq_address"]
        if not u["company"]:
            u["company"] = u["name"]
        if not u["hq_city"]:
            u["hq_city"] = infer_hq_city(u["hq_address"], u["district"]) if u["hq_address"] else u["district"]
        if not u["hq_address"]:
            u["hq_address"] = f"{u['district']}, Assam"

        if not u["scale"]:
            if u["tea_area_ha"]:
                u["scale"] = f"{u['tea_area_ha']:.2f} Ha"
            elif u["grant_area_ha"]:
                u["scale"] = f"{u['grant_area_ha']:.2f} Ha (Grant)"
            else:
                u["scale"] = "Organized Plantation" if u["unit_type"] == "Organized Estate" else "BLF Processing"

        # Determine eligibility & exclusion reason
        owner_addr_for_check = norm_text(u["dir_row"].get("owner_address")) if u["dir_row"] else u["hq_address"]
        ex_tag, ex_reason = check_corporate_exclusion(u["name"], u["company"], u["company_status"], owner_addr_for_check)
        if not ex_tag and conglom:
            ex_tag, ex_reason = "excluded_large_group", f"Conglomerate ({conglom['company']})"

        # Also check all company_sources + marks_rows owning companies & pre-computed exclusion_status flags
        if not ex_tag:
            for _, cs_comp in u["company_sources"]:
                t_tag, t_reason = check_corporate_exclusion(u["name"], cs_comp)
                if t_tag:
                    ex_tag, ex_reason = t_tag, t_reason
                    break
        if not ex_tag:
            for mr in u["marks_rows"]:
                t_tag, t_reason = check_corporate_exclusion(mr.get("estate_name", ""), mr.get("owning_company", ""))
                if t_tag:
                    ex_tag, ex_reason = t_tag, t_reason
                    break
                m_ex = norm_text(mr.get("exclusion_status")).lower()
                m_rs = norm_text(mr.get("exclusion_reason"))
                if m_ex == "current_client":
                    ex_tag, ex_reason = "excluded_current_client", m_rs or "Current GardenSuite client"
                    break
                if m_ex == "excluded_large_group_or_plc":
                    ex_tag, ex_reason = "excluded_large_group", m_rs or "Excluded large group / PLC"
                    break
                if m_ex == "active_sales_discussion":
                    ex_tag, ex_reason = "excluded_active_sales", m_rs or "Active sales discussion in CRM"
                    break
                if m_ex == "hold_or_duplicate":
                    if "duplicate" in m_rs.lower():
                        ex_tag, ex_reason = "excluded_duplicate", m_rs
                    else:
                        ex_tag, ex_reason = "hold_identity", m_rs or "Ownership / identity hold"
                    break

        # Pilot gates
        if not ex_tag and u["pilot"]:
            pr = u["pilot"]
            ph = pilot_holds.get((clean_key(pr.get("estate_name", "")), norm_district(pr.get("district"))))
            if norm_text(pr.get("corporate_review")) == "Fail":
                ex_tag, ex_reason = "excluded_large_group", "Pilot corporate review failed (public/group)"
            elif norm_text(pr.get("active_sales_discussion")) == "Yes":
                ex_tag, ex_reason = "excluded_active_sales", "Active sales discussion in pilot/CRM"
            elif norm_text(pr.get("previously_rejected")) == "Yes":
                ex_tag, ex_reason = "excluded_rejected", "Previously rejected"
            elif norm_text(pr.get("suppressed")) == "Yes":
                ex_tag, ex_reason = "excluded_suppressed", "Suppressed / Do Not Contact"
            elif ph:
                ex_tag, ex_reason = ph

        # Audit gates
        if not ex_tag and u["audit"]:
            cs = norm_text(u["audit"].get("calling_status")).lower()
            rs = norm_text(u["audit"].get("reason"))
            if cs == "excluded_group":
                ex_tag, ex_reason = "excluded_large_group", rs or "Audit excluded group"
            elif cs == "active_sales":
                ex_tag, ex_reason = "excluded_active_sales", rs or "Active sales discussion"
            elif cs == "duplicate":
                ex_tag, ex_reason = "excluded_duplicate", rs or "Duplicate estate label"
            elif cs == "hold_identity":
                ex_tag, ex_reason = "hold_identity", rs or "Identity conflict pending review"
            elif cs == "hold_account":
                ex_tag, ex_reason = "hold_account", rs or "Account group-fit hold pending review"
            elif cs == "follow_up_only":
                ex_tag, ex_reason = "follow_up_only", rs or "Prior outreach recorded (follow-up only)"

        # Gate already_contacted_sep2026 from marks_rows if not otherwise excluded
        if not ex_tag:
            for mr in u["marks_rows"]:
                if norm_text(mr.get("exclusion_status")).lower() == "already_contacted_sep2026":
                    ex_tag = "already_contacted_sep2026"
                    ex_reason = norm_text(mr.get("exclusion_reason")) or "Already contacted in Sep 2026 campaign"
                    break

        u["exclusion_tag"] = ex_tag
        u["exclusion_reason"] = ex_reason

    # Multi-garden count (>2 gardens under same normalized company)
    comp_garden_counts = Counter()
    for u in units:
        ck_comp = re.sub(r"[^A-Z0-9]", "", u["company"].upper())
        if ck_comp and u["company"] != u["name"]:
            comp_garden_counts[ck_comp] += 1

    for u in units:
        if not u["exclusion_tag"]:
            ck_comp = re.sub(r"[^A-Z0-9]", "", u["company"].upper())
            if comp_garden_counts.get(ck_comp, 0) > 2:
                u["exclusion_tag"] = "excluded_large_group"
                u["exclusion_reason"] = f"Multi-garden group ({comp_garden_counts[ck_comp]} units)"

    # Shared buying-group detection: same email/phone used by >2 distinct estates (or >2 distinct companies)
    def comp_key(u):
        return re.sub(r"[^A-Z0-9]", "", u["company"].upper())

    em_units, ph_units = {}, {}
    for i, u in enumerate(units):
        if u["email"]:
            em_units.setdefault(u["email"].lower(), []).append(i)
        if u["phone"]:
            ph_units.setdefault(u["phone"], []).append(i)
    shared_held = 0
    shared_pairs = 0
    shared_contact_report = {"emails_gt2": 0, "phones_gt2": 0, "emails_2_distinct_companies": 0}
    for kind, table in (("email", em_units), ("phone", ph_units)):
        for val, idxs in table.items():
            comps = {comp_key(units[i]) for i in idxs}
            if len(idxs) > 2:
                shared_contact_report[f"{kind}s_gt2"] += 1
                for i in idxs:
                    u = units[i]
                    u["review_items"].append(f"Shared {kind} {val} across {len(idxs)} estates / {len(comps)} companies (multi-estate buying group)")
                    if not u["exclusion_tag"]:
                        u["exclusion_tag"] = "hold_account"
                        u["exclusion_reason"] = f"Shared {kind} across {len(idxs)} estates (multi-estate buying group, verify)"
                        shared_held += 1
            elif len(idxs) == 2 and len(comps) == 2 and kind == "email":
                shared_contact_report["emails_2_distinct_companies"] += 1
                for i in idxs:
                    units[i]["review_items"].append(f"Email {val} shared with another estate/company ({', '.join(units[j]['name'] for j in idxs if j != i)})")

    # Company-wide exclusions propagate to sibling gardens of the same company
    GROUP_TAGS = {"excluded_large_group", "excluded_current_client", "excluded_suppressed"}
    comp_group_tag = {}
    for u in units:
        if u["exclusion_tag"] in GROUP_TAGS and u["company"] != u["name"]:
                comp_group_tag.setdefault(comp_key(u), (u["exclusion_tag"], u["exclusion_reason"]))
    propagated = 0
    for u in units:
        if not u["exclusion_tag"] and comp_key(u) in comp_group_tag:
            t, r = comp_group_tag[comp_key(u)]
            u["exclusion_tag"], u["exclusion_reason"] = t, f"Sibling of excluded company: {r}"
            propagated += 1

    # Assign stable garden_ids, build relational tables & Master Registry
    gardens = []
    aliases_out = []
    companies = {}
    contacts_out = []
    evidence_out = []
    review_queue = []
    active_estates = []
    master_rows = []

    dist_counters = Counter()
    company_id_counter = 1

    for sl, u in enumerate(units, start=1):
        dist = u["district"]
        dist_code = DIST_PREFIX.get(dist, "as")
        dist_counters[dist] += 1
        garden_id = f"gs-as-{dist_code}-{dist_counters[dist]:03d}"

        comp_name = u["company"]
        is_excluded = bool(u["exclusion_tag"])
        eligibility = u["exclusion_tag"] if is_excluded else "target_candidate"

        if comp_name not in companies:
            cu = comp_name.upper()
            if u["exclusion_tag"] == "excluded_large_group" and any(k in cu for k in CONGLOMERATE_KEYWORDS):
                c_type = "Corporate Conglomerate"
            elif "PUBLIC SECTOR" in norm_text(u["company_status"]).upper() or "GOVT" in cu:
                c_type = "Government / PSU"
            elif ("LIMITED" in cu or re.search(r"\bLTD\.?\b", cu)) and not any(m in cu for m in ["PVT", "PRIVATE", "(P)", "LLP"]):
                c_type = "Public Limited Company"
            elif "LLP" in cu:
                c_type = "LLP"
            elif any(m in cu for m in ["PVT", "PRIVATE", "(P)"]):
                c_type = "Private Limited Company"
            elif "PARTNERSHIP" in norm_text(u["company_status"]).upper() or "PARTNERSHIP" in cu:
                c_type = "Partnership Firm"
            elif "PROPRIETOR" in norm_text(u["company_status"]).upper() or "PROPRIETORSHIP" in cu:
                c_type = "Proprietorship / Family Estate"
            elif u["unit_type"] == "Bought Leaf Factory (BLF)":
                c_type = "BLF Processor"
            else:
                c_type = "Private Limited Company"

            companies[comp_name] = {
                "company_id": f"gs-as-co-{company_id_counter:03d}",
                "company_name": comp_name,
                "type": c_type,
                "hq_city": u["hq_city"],
                "hq_address": u["hq_address"],
                "exclusion_flag": "yes" if is_excluded else "no",
                "gardens_count": 1,
            }
            company_id_counter += 1
        else:
            companies[comp_name]["gardens_count"] += 1
            if is_excluded:
                companies[comp_name]["exclusion_flag"] = "yes"

        company_id = companies[comp_name]["company_id"]
        marks_str = ", ".join(sorted(u["marks"]))

        garden_rec = {
            "garden_id": garden_id,
            "canonical_name": u["name"],
            "normalized_name": u["clean_key"].lower() or core_blf_key(u["name"]).lower(),
            "current_status": "active_confirmed" if u["status_confirmed"] else "likely_active",
            "status_confidence": "high" if (u["pilot"] or u["dir_row"] or u["marks_rows"]) else "medium",
            "district": dist,
            "region": u["region"],
            "tea_board_registration": u["reg_no"] or "-",
            "company_id": company_id,
            "company_name": comp_name,
            "scale": u["scale"],
            "marks": marks_str,
            "prospect_eligibility": eligibility,
            "exclusion_reason": u["exclusion_reason"],
            "source": ";".join(sorted(u["sources_used"])),
        }
        gardens.append(garden_rec)
        if eligibility == "target_candidate":
            active_estates.append(garden_rec)

        # Deduplicated aliases
        seen_alias = set()
        for a_name, a_src in u["aliases"]:
            ak = (a_name.upper(), a_src)
            if a_name and ak not in seen_alias:
                seen_alias.add(ak)
                aliases_out.append({"garden_id": garden_id, "alias_name": a_name, "source": a_src})

        # Deduplicated contacts
        seen_contacts = set()
        for c in u["all_contacts"]:
            ck_tup = (c["email"].lower(), c["phone"], c["contact_name"])
            if ck_tup in seen_contacts:
                continue
            seen_contacts.add(ck_tup)
            contacts_out.append({
                "garden_id": garden_id,
                "company_name": comp_name,
                "contact_name": c["contact_name"] or "-",
                "title": c["title"] or "-",
                "phone": c["phone"] or "-",
                "phone_status": c["phone_status"] or "none",
                "email": c["email"] or "",
                "email_status": c["email_status"] or "none",
                "source": c["source"],
            })

        # Evidence (guarantee non-empty source_urls)
        for ev_type, ev_claim, ev_urls in u["evidence"]:
            evidence_out.append({
                "garden_id": garden_id,
                "evidence_type": ev_type,
                "claim": ev_claim,
                "source_urls": ev_urls or "Tea Board / Assam Public Registry",
            })

        # Review queue tasks for target candidates or holds
        if u["exclusion_tag"] in ("hold_identity", "hold_account"):
            review_queue.append({
                "garden_id": garden_id,
                "garden_name": u["name"],
                "district": dist,
                "action_needed": "resolve_identity_conflict" if u["exclusion_tag"] == "hold_identity" else "resolve_group_fit_hold",
                "details": u["exclusion_reason"],
            })
        elif eligibility == "target_candidate":
            if comp_name == u["name"]:
                review_queue.append({
                    "garden_id": garden_id,
                    "garden_name": u["name"],
                    "district": dist,
                    "action_needed": "mca_company_lookup",
                    "details": f"Find owning entity and directors for Reg #{u['reg_no']}",
                })
            elif u["email"] and u["email_status"] == "directory_syntax_valid_unverified":
                review_queue.append({
                    "garden_id": garden_id,
                    "garden_name": u["name"],
                    "district": dist,
                    "action_needed": "email_deliverability_check",
                    "details": f"Verify {u['email']} via external validator / Snov before campaign import",
                })

        # Low-confidence matches, merges, duplicate-reg and shared-contact notes
        for item in dict.fromkeys(u["review_items"]):
            review_queue.append({
                "garden_id": garden_id,
                "garden_name": u["name"],
                "district": dist,
                "action_needed": "data_quality_review",
                "details": item,
            })

        master_rows.append({
            "sl": sl,
            "name": u["name"],
            "type": u["unit_type"],
            "region": u["region"],
            "district": dist,
            "company": comp_name,
            "decision_maker": u["decision_maker"] or "-",
            "hq_city": u["hq_city"],
            "hq_address": u["hq_address"],
            "phone": u["phone"] or "-",
            "email": u["email"] or "-",
            "scale": u["scale"],
            "reg_no": u["reg_no"] or "-",
            "marks": marks_str,
            "maps_url": u["maps_url"] or "",
        })

    # Reconcile company exclusion_flag with garden eligibility: 'yes' only when every garden under the company is non-target
    comp_targets = Counter(g["company_name"] for g in gardens if g["prospect_eligibility"] == "target_candidate")
    for cname, crec in companies.items():
        crec["exclusion_flag"] = "no" if comp_targets.get(cname, 0) > 0 else "yes"

    # Write outputs
    def write_csv(filename, rows, fieldnames):
        path = os.path.join(DATA_DIR, filename)
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    garden_fields = [
        "garden_id", "canonical_name", "normalized_name", "current_status", "status_confidence",
        "district", "region", "tea_board_registration", "company_id", "company_name", "scale",
        "marks", "prospect_eligibility", "exclusion_reason", "source",
    ]
    write_csv("gardens.csv", gardens, garden_fields)
    write_csv("garden_aliases.csv", aliases_out, ["garden_id", "alias_name", "source"])
    write_csv(
        "companies.csv",
        list(companies.values()),
        ["company_id", "company_name", "type", "hq_city", "hq_address", "exclusion_flag", "gardens_count"],
    )
    write_csv(
        "contacts.csv",
        contacts_out,
        ["garden_id", "company_name", "contact_name", "title", "phone", "phone_status", "email", "email_status", "source"],
    )
    write_csv("evidence.csv", evidence_out, ["garden_id", "evidence_type", "claim", "source_urls"])
    write_csv("review_queue.csv", review_queue, ["garden_id", "garden_name", "district", "action_needed", "details"])
    write_csv("active_estates.csv", active_estates, garden_fields)

    master_fields = [
        "sl", "name", "type", "region", "district", "company", "decision_maker",
        "hq_city", "hq_address", "phone", "email", "scale", "reg_no", "marks", "maps_url",
    ]
    write_csv("Assam_Tea_Master_Registry.csv", master_rows, master_fields)

    with open(os.path.join(DATA_DIR, "Assam_Tea_Master_Registry.json"), "w", encoding="utf-8") as f:
        json.dump(master_rows, f, indent=2, ensure_ascii=False)

    estates_total = sum(1 for m in master_rows if m["type"] == "Organized Estate")
    blf_total = sum(1 for m in master_rows if "BLF" in m["type"])
    map_url_counts = Counter(m["maps_url"] for m in master_rows if m["maps_url"])

    report = {
        "total_master_records": len(master_rows),
        "organized_estates": estates_total,
        "standalone_blfs": blf_total,
        "eligible_prospect_targets": len(active_estates),
        "excluded_or_held": len(gardens) - len(active_estates),
        "exclusion_breakdown": dict(Counter(g["prospect_eligibility"] for g in gardens if g["prospect_eligibility"] != "target_candidate")),
        "review_queue_items": len(review_queue),
        "contacts_rows": len(contacts_out),
        "evidence_rows": len(evidence_out),
        "coverage": {
            "company_known": sum(1 for m in master_rows if m["company"].strip() not in ("", "-") and m["company"].strip().upper() != m["name"].strip().upper()),
            "decision_maker": sum(1 for m in master_rows if m["decision_maker"] not in ("", "-")),
            "phone": sum(1 for m in master_rows if m["phone"] not in ("", "-")),
            "email": sum(1 for m in master_rows if m["email"] not in ("", "-")),
            "scale_hectares": sum(1 for m in master_rows if "Ha" in m["scale"]),
            "hq_address_meaningful": sum(1 for m in master_rows if m["hq_address"] not in ("", "-", f"{m['district']}, Assam")),
            "marks": sum(1 for m in master_rows if m["marks"].strip() != ""),
            "maps_url": sum(1 for m in master_rows if m["maps_url"].strip() != ""),
        },
        "source_merge_stats": {
            "directory_matched_to_tb669": dir_matched,
            "directory_new_estates_added": dir_added,
            "pilot_matched": pilot_matched,
            "pilot_new_estates_added": pilot_added,
            "marks_matched_to_estates": marks_matched,
            "maps_places_matched": maps_matched_count,
        },
        "region_distribution": dict(Counter(m["region"] for m in master_rows).most_common()),
        "distinct_companies": len(companies),
        "hygiene": {
            "pilot_rows_loaded": len(pilot_rows),
            "pilot_invalid_emails_blocked": sorted(PILOT_INVALID_EMAILS),
            "master_emails_cleared_by_pilot_block": emails_blocked,
            "pilot_holds": len(pilot_holds),
            "phones_split_from_multi_number": phones_split,
            "phones_dropped_invalid_or_truncated": phones_dropped,
            "duplicate_stub_rows_merged": dup_merged,
            "duplicate_reg_groups_logged": dup_logged,
            "same_name_same_district_groups_flagged": same_name_flagged,
            "shared_contacts": shared_contact_report,
            "shared_contact_holds": shared_held,
            "company_exclusion_propagated_to_siblings": propagated,
        },
        "maps_url_breakdown": {
            "rows_with_maps_url": sum(1 for m in master_rows if m["maps_url"]),
            "distinct_maps_urls": len(map_url_counts),
            "rows_sharing_url_with_other_rows_hq_level": sum(1 for m in master_rows if m["maps_url"] and map_url_counts[m["maps_url"]] > 1),
            "rows_with_unique_url_estate_level": sum(1 for m in master_rows if m["maps_url"] and map_url_counts[m["maps_url"]] == 1),
            "generic_hq_urls_dropped_shared_by_gt2_companies": maps_generic_dropped,
            "note": "maps_url is an HQ / Estate Map link. Shared URLs point to the owner HQ, not the garden.",
        },
    }

    with open(os.path.join(DATA_DIR, "build_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("=== Assam Registry Build Complete ===")
    print(json.dumps(report, indent=2))

    # Regenerate interactive HTML and styled Excel workbook
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import create_html_view
    import create_styled_excel
    create_html_view.main()
    create_styled_excel.main()


if __name__ == "__main__":
    main()
