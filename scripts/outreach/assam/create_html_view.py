#!/usr/bin/env python3
"""
Generate an interactive styled HTML viewer for the Assam Tea Master Registry,
matching the North Bengal Tea Master Registry HTML viewer quality.

Input:  marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.json
Output: marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.html
"""

import json
import os

JSON_FILE = "marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.json"
HTML_FILE = "marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.html"


def main():
    if not os.path.exists(JSON_FILE):
        raise FileNotFoundError(f"{JSON_FILE} not found.")

    with open(JSON_FILE, "r", encoding="utf-8") as f:
        master_rows = json.load(f)

    total_records = len(master_rows)
    estates_count = sum(1 for r in master_rows if r.get("type") == "Organized Estate")
    blf_count = sum(1 for r in master_rows if "Bought Leaf" in (r.get("type") or ""))
    upper_assam = sum(1 for r in master_rows if r.get("region") == "Upper Assam")
    central_assam = sum(1 for r in master_rows if r.get("region") == "Central Assam")
    barak_valley = sum(1 for r in master_rows if r.get("region") == "Barak Valley")
    lower_assam = sum(1 for r in master_rows if r.get("region") == "Lower Assam")
    with_phone = sum(1 for r in master_rows if (r.get("phone") or "").strip() not in ("", "-"))
    with_email = sum(1 for r in master_rows if (r.get("email") or "").strip() not in ("", "-"))
    with_dm = sum(1 for r in master_rows if (r.get("decision_maker") or "").strip() not in ("", "-"))
    with_maps = sum(1 for r in master_rows if (r.get("maps_url") or "").strip() not in ("", "-"))

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Assam Tea Master Registry ({total_records} Units) | GardenSuite</title>
<style>
  :root {{
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    --bg: #F8FAFC;
    --card-bg: #FFFFFF;
    --border: #E2E8F0;
    --text-primary: #0F172A;
    --text-secondary: #475569;
    --text-muted: #64748B;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: var(--font-sans);
    background-color: var(--bg);
    color: var(--text-primary);
    line-height: 1.5;
    padding: 24px;
  }}
  .container {{ max-width: 1680px; margin: 0 auto; }}

  .header {{
    background: #FFFFFF;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 24px 32px;
    margin-bottom: 20px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}
  .header h1 {{ font-size: 24px; font-weight: 700; color: #0F172A; margin-bottom: 6px; }}
  .header p {{ font-size: 14px; color: var(--text-secondary); }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 14px;
    margin-bottom: 20px;
  }}
  .kpi-card {{
    background: #FFFFFF;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}
  .kpi-val {{ font-size: 24px; font-weight: 700; color: #0F172A; line-height: 1.2; }}
  .kpi-label {{ font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-muted); margin-top: 4px; }}
  .kpi-sub {{ font-size: 11px; color: var(--text-muted); margin-top: 2px; }}

  .filter-bar {{
    background: #FFFFFF;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 20px;
    margin-bottom: 18px;
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    align-items: center;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}
  .search-box {{ flex: 1; min-width: 260px; }}
  .search-box input {{
    width: 100%;
    padding: 9px 14px;
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 13px;
    outline: none;
  }}
  .search-box input:focus {{ border-color: #0F172A; }}

  .filter-group {{ display: flex; gap: 8px; align-items: center; }}
  .filter-group label {{ font-size: 11px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; }}
  select {{
    padding: 8px 11px;
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 13px;
    background: #FFF;
    color: var(--text-primary);
    cursor: pointer;
  }}

  .table-wrap {{
    background: #FFFFFF;
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow-x: auto;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;
    text-align: left;
  }}
  thead {{
    background: #0F172A;
    color: #FFFFFF;
    position: sticky;
    top: 0;
    z-index: 10;
  }}
  th {{
    padding: 12px 12px;
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    white-space: nowrap;
  }}
  td {{
    padding: 10px 12px;
    border-bottom: 1px solid #F1F5F9;
    color: var(--text-primary);
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{ background-color: #FAFAFA; }}
  tbody tr:hover td {{ background-color: #F1F5F9; }}

  .badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 600;
    white-space: nowrap;
  }}
  .badge-estate {{ background: #DCFCE7; color: #15803D; }}
  .badge-blf {{ background: #DBEAFE; color: #1E40AF; }}

  .badge-upper {{ background: #EFF6FF; color: #1D4ED8; }}
  .badge-central {{ background: #F3E8FF; color: #7E22CE; }}
  .badge-barak {{ background: #ECFDF5; color: #065F46; }}
  .badge-lower {{ background: #FEF3C7; color: #92400E; }}

  .meta-sub {{ font-size: 11px; color: var(--text-muted); margin-top: 2px; }}
  .link {{ color: #0284C7; text-decoration: none; word-break: break-word; }}
  .link:hover {{ text-decoration: underline; }}
  .muted {{ color: #94A3B8; }}
  .counter {{ font-size: 13px; color: var(--text-muted); margin-left: auto; }}
</style>
</head>
<body>

<div class="container">
  <div class="header">
    <h1>Assam Tea Master Registry</h1>
    <p>Master database of {total_records} tea production units across Assam ({estates_count} Organized Estates + {blf_count} Bought Leaf Factories) | Built by Sarbani Associates &bull; GardenSuite</p>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-val">{total_records}</div>
      <div class="kpi-label">Total Units</div>
      <div class="kpi-sub">{estates_count} Estates + {blf_count} BLFs</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{upper_assam}</div>
      <div class="kpi-label">Upper Assam</div>
      <div class="kpi-sub">Central: {central_assam} | Barak: {barak_valley} | Lower: {lower_assam}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{with_phone}</div>
      <div class="kpi-label">Phone Coverage</div>
      <div class="kpi-sub">Directory, website, pilot, Maps</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{with_email}</div>
      <div class="kpi-label">Email Coverage</div>
      <div class="kpi-sub">Published emails only</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{with_dm}</div>
      <div class="kpi-label">Decision Makers</div>
      <div class="kpi-sub">Named owners / MDs / managers</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{with_maps}</div>
      <div class="kpi-label">HQ / Estate Map links</div>
      <div class="kpi-sub">Verified place / HQ links</div>
    </div>
  </div>

  <div class="filter-bar">
    <div class="search-box">
      <input type="text" id="searchInput" placeholder="Search estate, company, decision maker, phone, email, mark, or city...">
    </div>
    <div class="filter-group">
      <label>Type:</label>
      <select id="typeFilter">
        <option value="">All Types</option>
        <option value="Organized Estate">Organized Estate</option>
        <option value="Bought Leaf">Bought Leaf Factory</option>
      </select>
    </div>
    <div class="filter-group">
      <label>Region:</label>
      <select id="regionFilter">
        <option value="">All Regions</option>
        <option value="Upper Assam">Upper Assam</option>
        <option value="Central Assam">Central Assam</option>
        <option value="Barak Valley">Barak Valley</option>
        <option value="Lower Assam">Lower Assam</option>
      </select>
    </div>
    <div class="filter-group">
      <label>Contact:</label>
      <select id="contactFilter">
        <option value="">All</option>
        <option value="phone">Has Phone</option>
        <option value="email">Has Email</option>
        <option value="maps">Has HQ / Estate Map link</option>
      </select>
    </div>
    <div class="counter" id="recordCounter">Showing {total_records} of {total_records} units</div>
  </div>

  <div class="table-wrap">
    <table id="dataTable">
      <thead>
        <tr>
          <th>#</th>
          <th>Garden / Factory Name</th>
          <th>Type</th>
          <th>Region</th>
          <th>District</th>
          <th>Operating Company / Group</th>
          <th>Decision Maker</th>
          <th>HQ City &amp; Address</th>
          <th>Phone</th>
          <th>Email</th>
          <th>Scale</th>
          <th>Reg No / Marks</th>
          <th>HQ / Estate Map</th>
        </tr>
      </thead>
      <tbody id="tableBody"></tbody>
    </table>
  </div>
</div>

<script>
const rawData = {json.dumps(master_rows, ensure_ascii=False)};

function esc(val) {{
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}}

function renderTable(data) {{
  const tbody = document.getElementById("tableBody");
  const frag = document.createDocumentFragment();

  data.forEach(r => {{
    const tr = document.createElement("tr");
    const isBlf = (r.type || "").includes("Bought Leaf");
    const typeBadge = isBlf
      ? `<span class="badge badge-blf">BLF</span>`
      : `<span class="badge badge-estate">Estate</span>`;

    let regBadge = "badge-upper";
    if (r.region === "Central Assam") regBadge = "badge-central";
    else if (r.region === "Barak Valley") regBadge = "badge-barak";
    else if (r.region === "Lower Assam") regBadge = "badge-lower";

    const phoneOk = r.phone && r.phone !== "-" && /^[0-9+]{{10,13}}$/.test(r.phone);
    const emailOk = r.email && r.email !== "-" && /^[^\s@<>"']+@[^\s@<>"']+\.[A-Za-z]{{2,}}$/.test(r.email);
    const dmOk = r.decision_maker && r.decision_maker !== "-";
    const mapsOk = r.maps_url && r.maps_url !== "-" && /^https:\/\//i.test(r.maps_url);

    const phoneHtml = phoneOk
      ? `<a href="tel:${{esc(r.phone)}}" class="link">${{esc(r.phone)}}</a>`
      : `<span class="muted">-</span>`;
    const emailHtml = emailOk
      ? `<a href="mailto:${{esc(r.email)}}" class="link">${{esc(r.email)}}</a>`
      : `<span class="muted">-</span>`;
    const mapsHtml = mapsOk
      ? `<a href="${{esc(r.maps_url)}}" target="_blank" rel="noopener" class="link">HQ / Estate Map</a>`
      : `<span class="muted">-</span>`;
    const marksHtml = r.marks ? `<div class="meta-sub">${{esc(r.marks)}}</div>` : "";

    tr.innerHTML = `
      <td style="color: #94A3B8; font-weight: 500;">${{esc(r.sl)}}</td>
      <td><strong>${{esc(r.name)}}</strong></td>
      <td>${{typeBadge}}</td>
      <td><span class="badge ${{regBadge}}">${{esc(r.region)}}</span></td>
      <td>${{esc(r.district)}}</td>
      <td>${{esc(r.company)}}</td>
      <td>${{dmOk ? esc(r.decision_maker) : '<span class="muted">-</span>'}}</td>
      <td>
        <div><strong>${{esc(r.hq_city)}}</strong></div>
        <div class="meta-sub">${{esc(r.hq_address)}}</div>
      </td>
      <td>${{phoneHtml}}</td>
      <td>${{emailHtml}}</td>
      <td>${{esc(r.scale)}}</td>
      <td>
        <div><code>${{esc(r.reg_no)}}</code></div>
        ${{marksHtml}}
      </td>
      <td>${{mapsHtml}}</td>
    `;
    frag.appendChild(tr);
  }});

  tbody.innerHTML = "";
  tbody.appendChild(frag);
  document.getElementById("recordCounter").textContent = `Showing ${{data.length}} of ${{rawData.length}} units`;
}}

function applyFilters() {{
  const q = document.getElementById("searchInput").value.toLowerCase().trim();
  const typeFilter = document.getElementById("typeFilter").value;
  const regionFilter = document.getElementById("regionFilter").value;
  const contactFilter = document.getElementById("contactFilter").value;

  const filtered = rawData.filter(r => {{
    const matchesSearch = !q || [r.name, r.company, r.decision_maker, r.hq_city, r.hq_address, r.district, r.marks, r.reg_no, r.phone, r.email]
      .some(val => val && String(val).toLowerCase().includes(q));
    const matchesType = !typeFilter || (r.type || "").includes(typeFilter);
    const matchesRegion = !regionFilter || r.region === regionFilter;
    let matchesContact = true;
    if (contactFilter === "phone") matchesContact = r.phone && r.phone !== "-";
    else if (contactFilter === "email") matchesContact = r.email && r.email !== "-";
    else if (contactFilter === "maps") matchesContact = r.maps_url && r.maps_url !== "-";
    return matchesSearch && matchesType && matchesRegion && matchesContact;
  }});

  renderTable(filtered);
}}

document.getElementById("searchInput").addEventListener("input", applyFilters);
document.getElementById("typeFilter").addEventListener("change", applyFilters);
document.getElementById("regionFilter").addEventListener("change", applyFilters);
document.getElementById("contactFilter").addEventListener("change", applyFilters);

renderTable(rawData);
</script>

</body>
</html>
"""

    with open(HTML_FILE, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"Generated interactive HTML viewer: {HTML_FILE}")


if __name__ == "__main__":
    main()
