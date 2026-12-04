#!/usr/bin/env bun
/**
 * Google Maps Place & HQ Scraper for Assam Tea Estates, BLFs & Owning Companies
 *
 * Targets prioritized Assam units from:
 *   - marketing/outreach/assam-intelligence/data/active_estates.csv (593 priority estates)
 *   - marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.csv (67 BLFs + remaining estates/HQs)
 *   - Optional incremental harvested CSVs (--extra-csv=<path> or --include-harvested)
 *
 * Outputs:
 *   - marketing/outreach/assam-intelligence/data/assam_hqs_scraped.json
 *   - marketing/outreach/assam-intelligence/data/assam_hqs_scraped.csv
 *
 * Usage:
 *   bun run scripts/outreach/assam/scrape_assam_hqs.ts [options]
 *     --dry-run            Show target counts and sample queries without scraping
 *     --force              Ignore existing checkpoint and scrape from scratch
 *     --priority-only      Only scrape active_estates + BLFs + distinct company HQs (skip redundant conglomerate estates)
 *     --include-harvested  Also include new company/HQ targets from raw_directory_assam.csv & raw_marks_assam.csv if present
 *     --extra-csv=<path>   Include additional company/HQ targets from a CSV file
 *     --region=<name>      Filter targets by region (e.g. "Upper Assam", "Barak Valley")
 *     --district=<name>    Filter targets by district
 *     --city=<name>        Filter targets by targetHqCity
 *     --limit=<n>          Process at most N pending targets
 *     --delay=<ms>         Base delay between requests in ms (minimum 1500, default 1600)
 */

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

export interface ScrapedPlace {
  targetKey: string;
  targetType: "estate" | "blf" | "company_hq";
  targetName: string;
  targetCompany: string;
  targetHqCity: string;
  district: string;
  region: string;
  associatedGardens: string[];
  query: string;
  foundName: string;
  formattedAddress: string;
  city: string;
  state: string;
  pincode: string;
  phone: string | null;
  website: string | null;
  latitude: number | null;
  longitude: number | null;
  rating: number | null;
  reviewCount: number | null;
  category: string | null;
  placeId: string | null;
  mapsUrl: string;
  matchStatus: "matched" | "partial" | "not_found";
  matchScore: number;
  scrapedAt: string;
}

interface TargetUnit {
  targetKey: string;
  targetType: "estate" | "blf" | "company_hq";
  targetName: string;
  targetCompany: string;
  targetHqCity: string;
  district: string;
  region: string;
  associatedGardens: string[];
  priority: number; // 1 = active estate, 2 = BLF, 3 = distinct company HQ, 4 = other
  lat: number;
  lon: number;
}

interface ParsedCandidate {
  foundName: string;
  formattedAddress: string;
  city: string;
  state: string;
  pincode: string;
  phone: string | null;
  website: string | null;
  latitude: number | null;
  longitude: number | null;
  rating: number | null;
  reviewCount: number | null;
  category: string | null;
  placeId: string | null;
  mapsUrl: string;
}

const MASTER_CSV = resolve("marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.csv");
const ACTIVE_CSV = resolve("marketing/outreach/assam-intelligence/data/active_estates.csv");
const DIR_HARVESTED_CSV = resolve("marketing/outreach/assam-intelligence/data/raw_directory_assam.csv");
const MARKS_HARVESTED_CSV = resolve("marketing/outreach/assam-intelligence/data/raw_marks_assam.csv");
const OUT_JSON = resolve("marketing/outreach/assam-intelligence/data/assam_hqs_scraped.json");
const OUT_CSV = resolve("marketing/outreach/assam-intelligence/data/assam_hqs_scraped.csv");

// Honest identifying User-Agent (no browser spoofing, no rotation), per AGENTS.md collector rules.
const COLLECTOR_USER_AGENT = "GardenSuite-Assam-Research-Collector/1.0";

// Approximate coordinates for Assam districts & HQ cities to bias Google Maps search locally
const CITY_COORDS: Record<string, [number, number]> = {
  dibrugarh: [27.4728, 94.9120],
  tinsukia: [27.4922, 95.3468],
  sivasagar: [26.9826, 94.6425],
  sibsagar: [26.9826, 94.6425],
  charaideo: [27.0246, 95.0195],
  jorhat: [26.7509, 94.2037],
  golaghat: [26.5239, 93.9623],
  sonitpur: [26.6528, 92.7926],
  tezpur: [26.6528, 92.7926],
  biswanath: [26.7376, 93.1481],
  nagaon: [26.3480, 92.6838],
  morigaon: [26.2524, 92.3408],
  "karbi anglong": [25.8400, 93.4300],
  diphu: [25.8400, 93.4300],
  "dima hasao": [25.1667, 93.0167],
  haflong: [25.1667, 93.0167],
  darrang: [26.4411, 92.0281],
  mangaldai: [26.4411, 92.0281],
  udalguri: [26.7453, 92.0964],
  baksa: [26.6935, 91.4214],
  kamrup: [26.1445, 91.7362],
  guwahati: [26.1445, 91.7362],
  lakhimpur: [27.2360, 94.1036],
  "north lakhimpur": [27.2360, 94.1036],
  dhubri: [26.0207, 89.9743],
  goalpara: [26.1641, 90.6252],
  kokrajhar: [26.4014, 90.2667],
  cachar: [24.8333, 92.7789],
  silchar: [24.8333, 92.7789],
  hailakandi: [24.6833, 92.5667],
  karimganj: [24.8697, 92.3576],
  kolkata: [22.5726, 88.3639],
};

const KNOWN_CITIES = [
  "Guwahati", "Dibrugarh", "Tinsukia", "Jorhat", "Sivasagar", "Sibsagar", "Charaideo",
  "Golaghat", "Tezpur", "Sonitpur", "Biswanath Chariali", "Biswanath", "Nagaon",
  "Morigaon", "Diphu", "Karbi Anglong", "Haflong", "Dima Hasao", "Mangaldai", "Darrang",
  "Udalguri", "Baksa", "North Lakhimpur", "Lakhimpur", "Dhubri", "Goalpara", "Kokrajhar",
  "Silchar", "Cachar", "Hailakandi", "Karimganj", "Kolkata", "Digboi", "Margherita",
  "Doomdooma", "Doom Dooma", "Naharkatiya", "Duliajan", "Namrup", "Moran", "Nazira",
  "Sonari", "Chabua", "Bokakhat", "Dergaon", "Mariani", "Titabor", "Tangla",
  "Rangapara", "Dhekiajuli", "Gohpur", "Badarpur", "Hojai", "Lumding", "Nalbari",
  "Barpeta", "Bongaigaon"
];

const STOPWORDS = new Set([
  "tea", "estate", "estates", "garden", "gardens", "te", "tg", "t", "e", "g",
  "company", "co", "private", "pvt", "limited", "ltd", "industries", "industry",
  "agro", "plantation", "plantations", "factory", "stg", "stgs", "blf", "bought",
  "leaf", "udyog", "cha", "india", "assam", "west", "bengal", "the", "and", "of",
  "division", "unit", "office", "head", "hq", "prop", "proprietorship", "partnership",
  "enterprise", "enterprises", "traders", "trading", "exports", "group"
]);

function pickRandom<T>(arr: T[]): T {
  return arr[Math.floor(Math.random() * arr.length)]!;
}

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

function parseCsv(path: string): Record<string, string>[] {
  const text = readFileSync(path, "utf8").replace(/^\uFEFF/, "").trim();
  if (!text) return [];
  const rows: string[][] = [];
  let row: string[] = [];
  let cur = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i]!;
    if (ch === '"') {
      if (inQuotes && text[i + 1] === '"') {
        cur += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      row.push(cur);
      cur = "";
    } else if ((ch === "\n" || ch === "\r") && !inQuotes) {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cur);
      if (row.some((c) => c.length > 0)) rows.push(row);
      row = [];
      cur = "";
    } else {
      cur += ch;
    }
  }
  row.push(cur);
  if (row.some((c) => c.length > 0)) rows.push(row);

  if (rows.length < 2) return [];
  const headers = rows[0]!.map((h) => h.trim());
  return rows.slice(1).map((cols) => {
    const obj: Record<string, string> = {};
    headers.forEach((h, idx) => {
      obj[h] = (cols[idx] ?? "").trim();
    });
    return obj;
  });
}

function getCoords(cityOrDistrict: string, region: string): [number, number] {
  const k = cityOrDistrict.trim().toLowerCase();
  if (CITY_COORDS[k]) return CITY_COORDS[k]!;
  const r = region.trim().toLowerCase();
  if (r.includes("upper")) return [27.25, 94.60];
  if (r.includes("central")) return [26.55, 92.80];
  if (r.includes("lower")) return [26.25, 91.45];
  if (r.includes("barak")) return [24.80, 92.75];
  return [26.40, 92.90];
}

function cleanEntityText(raw: string): string {
  let s = raw.trim().replace(/\s+/g, " ");
  // Collapse exact duplicated prefix like "ABG CHA UDYOGABG CHA UDYOG, JOYA TEA ESTATE"
  const commaParts = s.split(",").map((p) => p.trim()).filter(Boolean);
  if (commaParts.length > 1) {
    // Prefer the specific estate/factory part if the first part is duplicated garbage
    const first = commaParts[0]!;
    const half = Math.floor(first.length / 2);
    if (first.length >= 10 && first.slice(0, half) === first.slice(half)) {
      s = commaParts.slice(1).join(" ");
    } else {
      s = commaParts[0]!;
    }
  } else {
    const half = Math.floor(s.length / 2);
    if (s.length >= 12 && s.slice(0, half).trim() === s.slice(half).trim()) {
      s = s.slice(0, half).trim();
    }
  }
  // Remove parenthetical notes like "(PRITHVI TEA CO PVT LTD)" or "(Tata)"
  s = s.replace(/\([^)]*\)/g, " ").replace(/\s+/g, " ").trim();
  // Remove "& STG", "& SMALL TEA GROWERS", "FACTORY & STG" clutter for cleaner search
  s = s.replace(/\b(AND|&)\s*STG\b/gi, "").replace(/\bSMALL TEA GROWERS\b/gi, "").replace(/\s+/g, " ").trim();
  // Expand T.E / TE / T.G abbreviations
  s = s.replace(/\bT\.?\s*E\.?$/i, "Tea Estate").replace(/\bT\.?\s*G\.?$/i, "Tea Garden");
  return s.trim();
}

function isCorporateEntityName(name: string): boolean {
  return /\b(co|company|pvt|private|ltd|limited|llp|inc|corp|agro|plantation|plantations|industries|industry|udyog|enterprise|enterprises|traders|trading|exports|farms|mills|cement|syndicate|associates|sons|brothers|bros|holding|holdings|trust|society|foundation|group|commercial|mercantile|investments|resources|products)\b/i.test(
    name
  );
}

function normCompanyKey(s: string): string {
  return s
    .toUpperCase()
    .replace(/\b(PVT|PRIVATE|LIMITED|LTD|CO|COMPANY|M\/S)\b/g, "")
    .replace(/[^A-Z0-9]/g, "");
}

function isDescriptiveCompanyPlaceholder(company: string, estateName: string): boolean {
  const c = company.trim();
  if (!c || c === "-" || c.length < 3) return true;
  if (c.toUpperCase() === estateName.trim().toUpperCase()) return true;
  if (/unverified|unresolved|legal heirs|proprietorship|partnership/i.test(c)) return true;
  return false;
}

function coreTokens(s: string): string[] {
  const words = s
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  const filtered = words.filter((w) => !STOPWORDS.has(w) && w.length >= 2);
  return filtered.length > 0 ? filtered : words.filter((w) => w.length >= 2);
}

function levenshtein(a: string, b: string): number {
  if (a === b) return 0;
  if (!a.length) return b.length;
  if (!b.length) return a.length;
  const dp = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = 0; i <= a.length; i++) dp[i]![0] = i;
  for (let j = 0; j <= b.length; j++) dp[0]![j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dp[i]![j] = Math.min(
        dp[i - 1]![j]! + 1,
        dp[i]![j - 1]! + 1,
        dp[i - 1]![j - 1]! + cost
      );
    }
  }
  return dp[a.length]![b.length]!;
}

function stringSimilarity(a: string, b: string): number {
  if (!a || !b) return 0;
  if (a === b) return 1;
  const maxLen = Math.max(a.length, b.length);
  return 1 - levenshtein(a, b) / maxLen;
}

function isInTargetGeography(cand: ParsedCandidate): boolean {
  const addr = cand.formattedAddress.toLowerCase();
  if (/\b(assam|west bengal|kolkata|calcutta)\b/i.test(addr)) return true;
  if (cand.latitude != null && cand.longitude != null) {
    // Assam (24.0..28.2, 89.7..96.1) + Kolkata/WB (21.5..27.5, 86.5..89.9)
    if (cand.latitude >= 21.5 && cand.latitude <= 28.5 && cand.longitude >= 86.5 && cand.longitude <= 96.5) {
      return true;
    }
  }
  return false;
}

function scoreCandidate(
  target: TargetUnit,
  cand: ParsedCandidate
): { score: number; matchStatus: "matched" | "partial" | "not_found" } {
  const tTokens = coreTokens(cleanEntityText(target.targetName));
  const fTokens = coreTokens(cand.foundName);
  const tJoined = tTokens.join("");
  const fJoined = fTokens.join("");

  let tokenOverlap = 0;
  if (tTokens.length > 0 && fTokens.length > 0) {
    let matchedCount = 0;
    for (const tt of tTokens) {
      const bestTok = Math.max(...fTokens.map((ft) => (ft === tt ? 1 : (ft.includes(tt) || tt.includes(ft)) && Math.min(ft.length, tt.length) >= 4 ? 0.85 : stringSimilarity(tt, ft))));
      if (bestTok >= 0.72) matchedCount += bestTok;
    }
    tokenOverlap = matchedCount / tTokens.length;
  }

  const wholeSim = stringSimilarity(tJoined, fJoined);
  const substringMatch =
    tJoined.length >= 4 && fJoined.length >= 4 && (fJoined.includes(tJoined) || tJoined.includes(fJoined));

  const nameScore = Math.max(tokenOverlap, wholeSim, substringMatch ? 0.92 : 0);
  const inGeo = isInTargetGeography(cand);
  const districtMentioned =
    target.district && cand.formattedAddress.toLowerCase().includes(target.district.toLowerCase());
  const cityMentioned =
    target.targetHqCity && cand.formattedAddress.toLowerCase().includes(target.targetHqCity.toLowerCase());

  const catLower = (cand.category || "").toLowerCase();
  const isTeaOrBizCat = /tea|garden|farm|agricultur|manufacturer|corporate|office|factory|company|plantation|exporter|wholesaler/.test(catLower);
  const isIrrelevantCat = /playground|school|college|temple|mosque|church|hospital|atm|petrol|restaurant|hotel/.test(catLower);

  let totalScore = nameScore * 0.75;
  if (inGeo) totalScore += 0.15;
  if (districtMentioned || cityMentioned) totalScore += 0.05;
  if (isTeaOrBizCat) totalScore += 0.05;
  if (isIrrelevantCat && nameScore < 0.75) totalScore -= 0.15;
  totalScore = Math.max(0, Math.min(1, Number(totalScore.toFixed(3))));

  let matchStatus: "matched" | "partial" | "not_found" = "not_found";
  if (inGeo && (nameScore >= 0.70 || substringMatch)) {
    matchStatus = "matched";
  } else if (inGeo && (nameScore >= 0.53 || ((districtMentioned || cityMentioned) && isTeaOrBizCat && nameScore >= 0.48))) {
    matchStatus = "partial";
  }

  return { score: totalScore, matchStatus };
}

function buildSearchUrl(query: string, lat: number, lon: number, zoom = 8): string {
  const params = new URLSearchParams({
    tbm: "map",
    authuser: "0",
    hl: "en",
    q: query,
    pb: `!4m12!1m3!1d3826.902183192154!2d${lon.toFixed(4)}!3d${lat.toFixed(4)}!2m3!1f0!2f0!3f0!3m2!1i600!2i800!4f${zoom.toFixed(1)}!7i20!8i0!10b1!12m22!1m3!18b1!30b1!34e1!2m3!5m1!6e2!20e3!4b0!10b1!12b1!13b1!16b1!17m1!3e1!20m3!5e2!6b1!14b1!46m1!1b0!96b1!19m4!2m3!1i360!2i120!4i8`,
  });
  return `https://maps.google.com/search?${params.toString()}`;
}

function extractCityAndState(formattedAddress: string, fallbackCity: string): { city: string; state: string } {
  const addrLower = formattedAddress.toLowerCase();
  let state = "";
  if (/\bwest bengal\b|\bkolkata\b|\bcalcutta\b/i.test(formattedAddress)) {
    state = "West Bengal";
  } else if (/\bassam\b/i.test(formattedAddress)) {
    state = "Assam";
  } else if (/\barunachal\b/i.test(formattedAddress)) {
    state = "Arunachal Pradesh";
  } else if (/\bmeghalaya\b/i.test(formattedAddress)) {
    state = "Meghalaya";
  }

  let city = "";
  for (const c of KNOWN_CITIES) {
    if (addrLower.includes(c.toLowerCase())) {
      city = c;
      break;
    }
  }
  if (!city) city = fallbackCity;
  if (!state) state = city.toLowerCase() === "kolkata" ? "West Bengal" : "Assam";
  return { city, state };
}

function extractPlaceFromBiz(biz: any, fallbackCity: string): ParsedCandidate | null {
  if (!Array.isArray(biz)) return null;
  const name = biz[11];
  if (!name || typeof name !== "string" || name.trim().length < 2) return null;

  const addrParts = biz[2];
  const formattedAddress = String(biz[18] || (Array.isArray(addrParts) ? addrParts.map(String).join(", ") : "")).trim();
  const website = biz[7] && typeof biz[7][0] === "string" ? biz[7][0].trim() : null;
  const latitude = biz[9] && typeof biz[9][2] === "number" ? biz[9][2] : null;
  const longitude = biz[9] && typeof biz[9][3] === "number" ? biz[9][3] : null;
  const ratingRaw = biz[4] ? biz[4][7] : null;
  const reviewRaw = biz[4] ? biz[4][8] : null;
  const placeId = biz[78] || biz[10] || null;
  const mapsUrl = biz[42] || (placeId ? `https://www.google.com/maps/place/?q=place_id:${placeId}` : "");

  const categoriesArr = biz[13];
  const category = Array.isArray(categoriesArr) && categoriesArr.length > 0 ? String(categoriesArr[0]) : null;

  let phone: string | null = null;
  try {
    if (biz[178] && biz[178][0]) {
      const pRaw = biz[178][0][0] || biz[178][0][3];
      if (typeof pRaw === "string" && pRaw.trim()) {
        phone = pRaw.trim();
      }
    }
  } catch {
    // ignore malformed phone block
  }

  const pinMatch = formattedAddress.match(/\b\d{6}\b/);
  const pincode = pinMatch ? pinMatch[0] : "";
  const { city, state } = extractCityAndState(formattedAddress, fallbackCity);

  return {
    foundName: name.trim(),
    formattedAddress,
    city,
    state,
    pincode,
    phone,
    website,
    latitude,
    longitude,
    rating: typeof ratingRaw === "number" && ratingRaw >= 1 && ratingRaw <= 5 ? ratingRaw : null,
    reviewCount: typeof reviewRaw === "number" ? Math.round(reviewRaw) : null,
    category,
    placeId: placeId ? String(placeId) : null,
    mapsUrl: String(mapsUrl || ""),
  };
}

function parseMapsResponse(jsonStr: string, fallbackCity: string): ParsedCandidate[] {
  let data: any[];
  try {
    data = JSON.parse(jsonStr);
  } catch {
    return [];
  }
  if (!Array.isArray(data) || data.length === 0) return [];
  const container = data[0];
  if (!Array.isArray(container) || !Array.isArray(container[1])) return [];
  const items = container[1];

  const results: ParsedCandidate[] = [];
  for (const item of items) {
    if (!Array.isArray(item)) continue;
    const place = extractPlaceFromBiz(item[14], fallbackCity);
    if (place) results.push(place);
  }
  return results;
}

async function searchGoogleMaps(
  query: string,
  lat: number,
  lon: number,
  fallbackCity: string,
  retries = 2
): Promise<ParsedCandidate[]> {
  const url = buildSearchUrl(query, lat, lon, 8);
  const ua = COLLECTOR_USER_AGENT;

  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(url, {
        headers: {
          "User-Agent": ua,
          "Accept-Language": "en-US,en;q=0.9",
        },
      });

      if (res.status === 429 || res.status === 503) {
        const waitMs = 10000 * (attempt + 1);
        console.warn(`  [Rate limited HTTP ${res.status}] Backing off ${waitMs / 1000}s...`);
        await sleep(waitMs);
        continue;
      }
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }

      const text = await res.text();
      // Detect HTML/CAPTCHA block instead of JSON response
      if (text.trimStart().startsWith("<")) {
        throw new Error("Received HTML/interstitial response instead of Maps JSON; stopping safely.");
      }
      const firstNewline = text.indexOf("\n");
      if (firstNewline === -1) return [];
      const jsonStr = text.substring(firstNewline + 1);
      return parseMapsResponse(jsonStr, fallbackCity);
    } catch (err: any) {
      if (err?.message?.includes("HTML/interstitial")) {
        throw err;
      }
      if (attempt === retries) {
        console.error(`  [Error] Query "${query}" failed: ${err?.message || err}`);
        return [];
      }
      await sleep(3000 * (attempt + 1));
    }
  }
  return [];
}

function buildQueriesForTarget(target: TargetUnit): string[] {
  const cleanName = cleanEntityText(target.targetName);
  const loc = target.district || target.targetHqCity || "Assam";
  const queries: string[] = [];

  if (target.targetType === "company_hq") {
    const city = target.targetHqCity || "Assam";
    if (city.toLowerCase() === "kolkata") {
      queries.push(`${cleanName} Kolkata`);
    } else if (city.toLowerCase() === "guwahati") {
      queries.push(`${cleanName} Guwahati Assam`);
    } else {
      queries.push(`${cleanName} ${city} Assam`);
    }
    queries.push(`${cleanName}`);
  } else if (target.targetType === "blf") {
    const hasTeaWord = /\b(tea|cha|factory|udyog|agro)\b/i.test(cleanName);
    queries.push(hasTeaWord ? `${cleanName} ${loc} Assam` : `${cleanName} Tea Factory ${loc} Assam`);
    queries.push(`${cleanName} Assam`);
  } else {
    const hasTeaWord = /\b(tea|estate|garden)\b/i.test(cleanName);
    queries.push(hasTeaWord ? `${cleanName} ${loc} Assam` : `${cleanName} Tea Estate ${loc} Assam`);
    if (cleanName.includes("&")) {
      const firstPart = cleanName.split("&")[0]!.trim();
      if (firstPart.length >= 3) {
        queries.push(`${firstPart} Tea Estate ${loc} Assam`);
      }
    }
    queries.push(hasTeaWord ? `${cleanName} Assam` : `${cleanName} Tea Estate Assam`);
  }

  return Array.from(new Set(queries.map((q) => q.replace(/\s+/g, " ").trim())));
}

function buildTargets(options: {
  priorityOnly: boolean;
  includeHarvested: boolean;
  extraCsvPath: string | null;
}): TargetUnit[] {
  if (!existsSync(MASTER_CSV) || !existsSync(ACTIVE_CSV)) {
    throw new Error(`Required registry files not found: ${MASTER_CSV}, ${ACTIVE_CSV}`);
  }

  const masterRows = parseCsv(MASTER_CSV);
  const activeRows = parseCsv(ACTIVE_CSV);

  const activeNames = new Set(activeRows.map((r) => (r["canonical_name"] || "").trim().toUpperCase()));
  const targetMap = new Map<string, TargetUnit>();

  const addOrMergeTarget = (t: TargetUnit) => {
    const existing = targetMap.get(t.targetKey);
    if (!existing) {
      targetMap.set(t.targetKey, t);
    } else {
      for (const g of t.associatedGardens) {
        if (!existing.associatedGardens.includes(g)) {
          existing.associatedGardens.push(g);
        }
      }
      if (t.priority < existing.priority) existing.priority = t.priority;
    }
  };

  for (const r of masterRows) {
    const name = (r["name"] || "").trim();
    const type = (r["type"] || "").trim();
    const region = (r["region"] || "").trim() || "Upper Assam";
    const district = (r["district"] || "").trim();
    const company = (r["company"] || "").trim() || name;
    const hqCity = (r["hq_city"] || "").trim() || district;
    if (!name) continue;

    const isBlf = /blf|bought leaf/i.test(type);
    const isActive = activeNames.has(name.toUpperCase());

    if (isActive || (isBlf && !options.priorityOnly) || !options.priorityOnly) {
      if (isActive || isBlf) {
        const tType = isBlf ? "blf" : "estate";
        const key = `${tType.toUpperCase()}||${name.toUpperCase()}||${district.toUpperCase()}`;
        const [lat, lon] = getCoords(district || hqCity, region);
        addOrMergeTarget({
          targetKey: key,
          targetType: tType,
          targetName: name,
          targetCompany: company,
          targetHqCity: hqCity || district,
          district,
          region,
          associatedGardens: [name],
          priority: isActive ? 1 : 2,
          lat,
          lon,
        });
      }
    }

    // If owning company is distinct, corporate-named, and belongs to an active unit (or non-priority mode), queue company HQ lookup
    if (
      (isActive || !options.priorityOnly) &&
      !isDescriptiveCompanyPlaceholder(company, name) &&
      isCorporateEntityName(company) &&
      normCompanyKey(company) !== normCompanyKey(name)
    ) {
      const hqKey = `COMPANY_HQ||${company.toUpperCase()}||${(hqCity || district || "Assam").toUpperCase()}`;
      const [lat, lon] = getCoords(hqCity || district, region);
      addOrMergeTarget({
        targetKey: hqKey,
        targetType: "company_hq",
        targetName: company,
        targetCompany: company,
        targetHqCity: hqCity || district,
        district,
        region,
        associatedGardens: [name],
        priority: 3,
        lat,
        lon,
      });
    } else if (!isActive && !isBlf && !options.priorityOnly) {
      // Non-active estate with no distinct company
      const key = `ESTATE||${name.toUpperCase()}||${district.toUpperCase()}`;
      const [lat, lon] = getCoords(district || hqCity, region);
      addOrMergeTarget({
        targetKey: key,
        targetType: "estate",
        targetName: name,
        targetCompany: company,
        targetHqCity: hqCity || district,
        district,
        region,
        associatedGardens: [name],
        priority: 4,
        lat,
        lon,
      });
    }
  }

  // Track normalized keys already covered by master targets so harvested HQs don't duplicate
  const coveredNormKeys = new Set<string>();
  for (const t of targetMap.values()) {
    coveredNormKeys.add(normCompanyKey(t.targetName));
    if (t.targetCompany) coveredNormKeys.add(normCompanyKey(t.targetCompany));
  }

  // Optional incremental targets from dir-harvester / marks-harvester or extra CSV
  const extraFiles: { path: string; source: "dir" | "marks" | "extra" }[] = [];
  if (options.includeHarvested) {
    if (existsSync(DIR_HARVESTED_CSV)) extraFiles.push({ path: DIR_HARVESTED_CSV, source: "dir" });
    if (existsSync(MARKS_HARVESTED_CSV)) extraFiles.push({ path: MARKS_HARVESTED_CSV, source: "marks" });
  }
  if (options.extraCsvPath) {
    extraFiles.push({ path: resolve(options.extraCsvPath), source: "extra" });
  }

  const harvestedByNorm = new Map<string, TargetUnit>();

  for (const { path: csvPath, source } of extraFiles) {
    if (!existsSync(csvPath)) continue;
    const rows = parseCsv(csvPath);
    for (const r of rows) {
      if (source === "marks") {
        const excl = (r["exclusion_status"] || "").trim();
        if (excl === "excluded_large_group_or_plc" || excl === "current_client" || excl === "hold_or_duplicate") {
          continue;
        }
      }
      const estate = (r["estate_name"] || r["garden_name"] || r["entity_name"] || r["name"] || "").trim();
      const company = (r["owning_company"] || r["company"] || r["company_name"] || r["owner_entity"] || "").trim();
      const hqCity = (r["hq_city"] || r["owner_city"] || r["city"] || r["district"] || "Assam").trim();
      const district = (r["district"] || "").trim();
      const region = (r["region"] || "").trim();

      if (isDescriptiveCompanyPlaceholder(company, estate)) continue;
      if (!isCorporateEntityName(company)) continue;

      const nk = normCompanyKey(company);
      if (!nk || coveredNormKeys.has(nk)) continue;

      const existing = harvestedByNorm.get(nk);
      if (existing) {
        if (estate && !existing.associatedGardens.includes(estate)) {
          existing.associatedGardens.push(estate);
        }
        continue;
      }

      const hqKey = `COMPANY_HQ||${company.toUpperCase()}||${hqCity.toUpperCase()}`;
      const [lat, lon] = getCoords(hqCity || district, region);
      harvestedByNorm.set(nk, {
        targetKey: hqKey,
        targetType: "company_hq",
        targetName: company,
        targetCompany: company,
        targetHqCity: hqCity,
        district,
        region,
        associatedGardens: estate ? [estate] : [],
        priority: 3,
        lat,
        lon,
      });
    }
  }

  for (const t of harvestedByNorm.values()) {
    addOrMergeTarget(t);
  }

  const targets = Array.from(targetMap.values());
  targets.sort((a, b) => a.priority - b.priority || a.region.localeCompare(b.region) || a.targetName.localeCompare(b.targetName));
  return targets;
}

function saveCheckpoint(results: ScrapedPlace[]) {
  mkdirSync(dirname(OUT_JSON), { recursive: true });
  writeFileSync(OUT_JSON, JSON.stringify(results, null, 2));

  const csvHeaders = [
    "Target Key",
    "Target Type",
    "Target Name",
    "Target Company",
    "Target HQ City",
    "District",
    "Region",
    "Associated Gardens",
    "Query",
    "Match Status",
    "Match Score",
    "Found Place Name",
    "Formatted Address",
    "City",
    "State",
    "PIN Code",
    "Phone",
    "Website",
    "Latitude",
    "Longitude",
    "Rating",
    "Reviews",
    "Category",
    "Place ID",
    "Google Maps URL",
    "Scraped At",
  ];

  const escapeCsv = (val: unknown): string => {
    if (val == null) return "";
    const s = String(val).replace(/"/g, '""');
    return `"${s}"`;
  };

  const rows = [csvHeaders.join(",")];
  for (const r of results) {
    rows.push(
      [
        escapeCsv(r.targetKey),
        escapeCsv(r.targetType),
        escapeCsv(r.targetName),
        escapeCsv(r.targetCompany),
        escapeCsv(r.targetHqCity),
        escapeCsv(r.district),
        escapeCsv(r.region),
        escapeCsv(r.associatedGardens.join("; ")),
        escapeCsv(r.query),
        escapeCsv(r.matchStatus),
        r.matchScore ?? "",
        escapeCsv(r.foundName),
        escapeCsv(r.formattedAddress),
        escapeCsv(r.city),
        escapeCsv(r.state),
        escapeCsv(r.pincode),
        escapeCsv(r.phone),
        escapeCsv(r.website),
        r.latitude ?? "",
        r.longitude ?? "",
        r.rating ?? "",
        r.reviewCount ?? "",
        escapeCsv(r.category),
        escapeCsv(r.placeId),
        escapeCsv(r.mapsUrl),
        escapeCsv(r.scrapedAt),
      ].join(",")
    );
  }
  writeFileSync(OUT_CSV, rows.join("\n") + "\n");
}

async function main() {
  const args = process.argv.slice(2);
  const dryRun = args.includes("--dry-run");
  const force = args.includes("--force");
  const priorityOnly = args.includes("--priority-only");
  const includeHarvested = args.includes("--include-harvested");
  const getArgVal = (prefix: string): string | null => {
    const found = args.find((a) => a.startsWith(prefix));
    return found ? found.slice(prefix.length) : null;
  };
  const limit = parseInt(getArgVal("--limit=") || "0", 10) || 0;
  const filterRegion = getArgVal("--region=")?.toLowerCase() || null;
  const filterDistrict = getArgVal("--district=")?.toLowerCase() || null;
  const filterCity = getArgVal("--city=")?.toLowerCase() || null;
  const extraCsvPath = getArgVal("--extra-csv=");
  const baseDelayMs = Math.max(1500, parseInt(getArgVal("--delay=") || "1600", 10) || 1600);

  let targets = buildTargets({ priorityOnly, includeHarvested, extraCsvPath });

  if (filterRegion) targets = targets.filter((t) => t.region.toLowerCase() === filterRegion);
  if (filterDistrict) targets = targets.filter((t) => t.district.toLowerCase() === filterDistrict);
  if (filterCity) targets = targets.filter((t) => t.targetHqCity.toLowerCase() === filterCity);

  const countByType = {
    estate: targets.filter((t) => t.targetType === "estate").length,
    blf: targets.filter((t) => t.targetType === "blf").length,
    company_hq: targets.filter((t) => t.targetType === "company_hq").length,
  };
  console.log(`Prepared ${targets.length} total Assam target units:`, countByType);

  const existingResults: ScrapedPlace[] =
    !force && existsSync(OUT_JSON) ? JSON.parse(readFileSync(OUT_JSON, "utf8")) : [];
  const completedKeys = new Set(existingResults.map((r) => r.targetKey));

  const pending = targets.filter((t) => !completedKeys.has(t.targetKey));
  const toProcess = limit > 0 ? pending.slice(0, limit) : pending;

  if (dryRun) {
    console.log(`\n[DRY RUN] Existing: ${existingResults.length} | Pending: ${pending.length} | Sample (${Math.min(15, toProcess.length)}):`);
    for (const t of toProcess.slice(0, 15)) {
      const qs = buildQueriesForTarget(t);
      console.log(`  [${t.targetType}] "${t.targetName}" (${t.district || t.targetHqCity}, ${t.region}) -> query="${qs[0]}"`);
    }
    return;
  }

  console.log(`Resuming from ${existingResults.length} checkpointed records. Processing ${toProcess.length} pending targets...\n`);

  const results: ScrapedPlace[] = [...existingResults];
  let processed = 0;

  for (const item of toProcess) {
    processed++;
    const queries = buildQueriesForTarget(item);
    let chosenQuery = queries[0]!;
    let bestCand: ParsedCandidate | null = null;
    let bestEval: { score: number; matchStatus: "matched" | "partial" | "not_found" } = {
      score: 0,
      matchStatus: "not_found",
    };

    for (let qi = 0; qi < queries.length; qi++) {
      const q = queries[qi]!;
      if (qi > 0) {
        await sleep(baseDelayMs + Math.random() * 500);
      }
      const candidates = await searchGoogleMaps(q, item.lat, item.lon, item.targetHqCity || item.district);
      for (const c of candidates) {
        const ev = scoreCandidate(item, c);
        if (ev.score > bestEval.score) {
          bestEval = ev;
          bestCand = c;
          chosenQuery = q;
        }
      }
      // Only run fallback query if primary query yielded no matched result and either 0 candidates or a partial/multi-part name
      if (bestEval.matchStatus === "matched") break;
      if (candidates.length > 0 && qi === 0 && !item.targetName.includes("&") && bestEval.score >= 0.45) {
        break;
      }
    }

    const keepCandidate = bestCand && bestEval.matchStatus !== "not_found";
    const entry: ScrapedPlace = {
      targetKey: item.targetKey,
      targetType: item.targetType,
      targetName: item.targetName,
      targetCompany: item.targetCompany,
      targetHqCity: item.targetHqCity,
      district: item.district,
      region: item.region,
      associatedGardens: item.associatedGardens,
      query: chosenQuery,
      foundName: keepCandidate ? bestCand!.foundName : "",
      formattedAddress: keepCandidate ? bestCand!.formattedAddress : "",
      city: keepCandidate ? bestCand!.city : item.targetHqCity,
      state: keepCandidate ? bestCand!.state : item.targetHqCity.toLowerCase() === "kolkata" ? "West Bengal" : "Assam",
      pincode: keepCandidate ? bestCand!.pincode : "",
      phone: keepCandidate ? bestCand!.phone : null,
      website: keepCandidate ? bestCand!.website : null,
      latitude: keepCandidate ? bestCand!.latitude : null,
      longitude: keepCandidate ? bestCand!.longitude : null,
      rating: keepCandidate ? bestCand!.rating : null,
      reviewCount: keepCandidate ? bestCand!.reviewCount : null,
      category: keepCandidate ? bestCand!.category : null,
      placeId: keepCandidate ? bestCand!.placeId : null,
      mapsUrl: keepCandidate ? bestCand!.mapsUrl : "",
      matchStatus: bestEval.matchStatus,
      matchScore: bestEval.score,
      scrapedAt: new Date().toISOString(),
    };

    results.push(entry);

    if (processed % 10 === 0 || processed === toProcess.length) {
      const matchedSoFar = results.filter((r) => r.matchStatus === "matched").length;
      const phoneSoFar = results.filter((r) => r.phone).length;
      console.log(`[${processed}/${toProcess.length}] ${item.targetName} -> ${entry.matchStatus} (${entry.matchScore}) | Total matched=${matchedSoFar}, phones=${phoneSoFar}`);
    }

    if (processed % 5 === 0) {
      saveCheckpoint(results);
    }

    await sleep(baseDelayMs + Math.random() * 350);
  }

  saveCheckpoint(results);

  const matched = results.filter((r) => r.matchStatus === "matched").length;
  const partial = results.filter((r) => r.matchStatus === "partial").length;
  const notFound = results.filter((r) => r.matchStatus === "not_found").length;
  const phones = results.filter((r) => Boolean(r.phone)).length;
  const websites = results.filter((r) => Boolean(r.website)).length;

  console.log(`\n=== Assam Maps Scrape Complete ===`);
  console.log(`Total records: ${results.length}`);
  console.log(`Matched: ${matched} | Partial: ${partial} | Not Found: ${notFound}`);
  console.log(`With Phone: ${phones} | With Website: ${websites}`);
  console.log(`JSON: ${OUT_JSON}`);
  console.log(`CSV:  ${OUT_CSV}`);
}

main().catch((err) => {
  console.error("Fatal error:", err);
  process.exit(1);
});
