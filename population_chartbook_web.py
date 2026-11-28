"""
Population Data Chartbook (web version)
Python for Good - Project #96

Double-click this file (or run:  python population_chartbook_web.py)
and the website opens in your browser by itself.

Needs: Python 3.10+ and matplotlib  ->  pip install matplotlib
Data is kept in the  data/population.csv  file next to this script.
"""

import csv
import html
import importlib
import io
import math
import os
import socket
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlparse



def import_matplotlib():
    import matplotlib
    matplotlib.use("Agg")          # draw charts to memory, no popup windows
    import matplotlib.pyplot as pyplot
    return pyplot


try:
    plt = import_matplotlib()
    HAS_PLOT = True
except ImportError:
    # matplotlib is missing for THIS python, so install it here automatically
    print("matplotlib not found - installing it for this Python (needs internet)...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--timeout", "10", "--retries", "1",
                               "matplotlib"], timeout=120)
        importlib.invalidate_caches()
        plt = import_matplotlib()
        HAS_PLOT = True
    except Exception as install_error:
        print("Could not install matplotlib (" + type(install_error).__name__ + "). Using the built-in charts instead.")
        plt = None
        HAS_PLOT = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data", "population.csv")
FIELDS = ["country", "region", "year", "population"]
REGIONS = ["Asia", "Africa", "Europe", "North America", "South America", "Oceania"]
PAGE_SIZE = 10

# starting data (population in millions, approximate)
SEED = [
    ("India", "Asia", 1057, 1234, 1380),
    ("China", "Asia", 1262, 1338, 1411),
    ("USA", "North America", 282, 309, 331),
    ("Indonesia", "Asia", 212, 244, 274),
    ("Pakistan", "Asia", 154, 194, 227),
    ("Brazil", "South America", 175, 196, 213),
    ("Nigeria", "Africa", 123, 160, 206),
    ("Bangladesh", "Asia", 129, 148, 165),
    ("Russia", "Europe", 147, 143, 146),
    ("Japan", "Asia", 127, 128, 126),
    ("Germany", "Europe", 82, 81, 83),
    ("Egypt", "Africa", 69, 87, 102),
]


# ---------------------------------------------------------------
#  data: validation + storage
# ---------------------------------------------------------------

def check_row(row):
    """Returns (clean_row, error_message). One of them is None."""
    try:
        country = str(row["country"]).strip().title()
        region = str(row["region"]).strip().title()
        year = int(str(row["year"]).strip())
        pop = float(str(row["population"]).strip())
    except (KeyError, ValueError, TypeError):
        return None, "missing or non-numeric value"
    if not country:
        return None, "country is blank"
    if not all(ch.isalpha() or ch in " .-'" for ch in country):
        return None, "country should contain letters only"
    if region not in REGIONS:
        return None, f"unknown region '{region}'"
    if not 1950 <= year <= 2100:
        return None, f"year {year} is out of range (1950-2100)"
    if not 0.001 <= pop <= 2000:
        return None, f"population {pop} is out of range (0.001-2000 million)"
    return {"country": country, "region": region, "year": year, "population": pop}, None


def make_seed():
    rows = []
    for country, region, p2000, p2010, p2020 in SEED:
        for year, pop in ((2000, p2000), (2010, p2010), (2020, p2020)):
            rows.append({"country": country, "region": region, "year": year, "population": float(pop)})
    return rows


def save_records(records):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)


def load_records():
    if not os.path.exists(DATA_FILE):
        rows = make_seed()
        save_records(rows)
        return rows
    good = []
    try:
        with open(DATA_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                clean, err = check_row(row)
                if clean:
                    good.append(clean)
    except (OSError, csv.Error, UnicodeDecodeError):
        good = []
    if not good:                       # missing / corrupted / empty file
        good = make_seed()
        save_records(good)
    return good


RECORDS = load_records()


# ---------------------------------------------------------------
#  logic: summary, growth, warnings
# ---------------------------------------------------------------

def latest_by_country(records):
    latest = {}
    for r in records:
        if r["country"] not in latest or r["year"] > latest[r["country"]]["year"]:
            latest[r["country"]] = r
    return latest


def growth_rate(records, country):
    """Average yearly growth % between the first and last record of a country."""
    rows = sorted((r for r in records if r["country"] == country), key=lambda r: r["year"])
    if len(rows) < 2:
        return None
    first, last = rows[0], rows[-1]
    years = last["year"] - first["year"]
    if years == 0:
        return None
    return ((last["population"] / first["population"]) ** (1 / years) - 1) * 100


def build_summary(records):
    if not records:
        return None
    latest = latest_by_country(records)
    total = sum(r["population"] for r in latest.values())
    growth = {}
    for c in latest:
        g = growth_rate(records, c)
        if g is not None:
            growth[c] = g
    return {
        "records": len(records),
        "countries": len(latest),
        "total": total,
        "average": total / len(latest),
        "biggest": max(latest.values(), key=lambda r: r["population"]),
        "smallest": min(latest.values(), key=lambda r: r["population"]),
        "growth": growth,
        "latest": latest,
    }


def find_warnings(records):
    warnings = []
    for c in sorted({r["country"] for r in records}):
        rows = sorted((r for r in records if r["country"] == c), key=lambda r: r["year"])
        for a, b in zip(rows, rows[1:]):
            gap = b["year"] - a["year"]
            if gap == 0:
                continue
            yearly = ((b["population"] / a["population"]) ** (1 / gap) - 1) * 100
            if yearly > 4:
                warnings.append(f"{c}: growth of {yearly:.1f}%/yr between {a['year']} and {b['year']} looks very high")
            elif yearly < -2:
                warnings.append(f"{c}: drop of {yearly:.1f}%/yr between {a['year']} and {b['year']} looks unusual")
    return warnings


# ---------------------------------------------------------------
#  charts (return PNG bytes, or None if there is nothing to draw)
# ---------------------------------------------------------------

def fig_to_png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def trend_chart(records, country):
    rows = sorted((r for r in records if r["country"] == country), key=lambda r: r["year"])
    if len(rows) < 2:
        return None
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot([r["year"] for r in rows], [r["population"] for r in rows], marker="o", color="#2563eb")
    ax.set_title(f"Population trend - {country}")
    ax.set_xlabel("Year")
    ax.set_ylabel("Population (millions)")
    ax.grid(True, alpha=0.3)
    return fig_to_png(fig)


def bar_chart(records, year):
    rows = sorted((r for r in records if r["year"] == year), key=lambda r: r["population"], reverse=True)[:10]
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([r["country"] for r in rows], [r["population"] for r in rows], color="#2563eb")
    ax.set_title(f"Top countries by population, {year}")
    ax.set_ylabel("Population (millions)")
    plt.setp(ax.get_xticklabels(), rotation=40, ha="right")
    return fig_to_png(fig)


def region_chart(records, year):
    totals = {}
    for r in records:
        if r["year"] == year:
            totals[r["region"]] = totals.get(r["region"], 0) + r["population"]
    if not totals:
        return None
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.pie(list(totals.values()), labels=list(totals.keys()), autopct="%1.1f%%")
    ax.set_title(f"Population share by region, {year}")
    return fig_to_png(fig)


# ----- built-in SVG charts (used when matplotlib is not available) -----

PALETTE = ["#2563eb", "#16a34a", "#f59e0b", "#dc2626", "#7c3aed", "#0891b2", "#db2777", "#65a30d"]


def svg_wrap(w, h, inner):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="12">'
            f'<rect width="{w}" height="{h}" fill="white"/>{inner}</svg>')


def svg_text(x, y, text, size=12, anchor="middle", fill="#374151", weight="normal", rotate=None):
    turn = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{fill}" font-weight="{weight}"{turn}>{html.escape(str(text))}</text>')


def trend_svg(records, country):
    rows = sorted((r for r in records if r["country"] == country), key=lambda r: r["year"])
    if len(rows) < 2:
        return None
    W, H, L, R, T, B = 700, 400, 70, 30, 50, 55
    xs = [r["year"] for r in rows]
    ys = [r["population"] for r in rows]
    pad = (max(ys) - min(ys)) * 0.15 or max(max(ys) * 0.1, 1)
    lo, hi = min(ys) - pad, max(ys) + pad
    xmin, xmax = min(xs), max(xs)

    def px(x):
        return L + (x - xmin) / (xmax - xmin) * (W - L - R) if xmax > xmin else L

    def py(y):
        return T + (hi - y) / (hi - lo) * (H - T - B)

    parts = [svg_text(W / 2, 28, f"Population trend - {country}", 16, weight="bold")]
    for i in range(5):
        value = lo + (hi - lo) * i / 4
        y = py(value)
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        parts.append(svg_text(L - 8, y + 4, f"{value:,.0f}", anchor="end"))
    parts.append(f'<line x1="{L}" y1="{H - B}" x2="{W - R}" y2="{H - B}" stroke="#9ca3af"/>')
    step = max(1, len(rows) // 10 + (1 if len(rows) % 10 else 0))
    for i, r in enumerate(rows):
        if i % step == 0:
            parts.append(svg_text(px(r["year"]), H - B + 18, r["year"]))
    points = " ".join(f"{px(r['year']):.1f},{py(r['population']):.1f}" for r in rows)
    parts.append(f'<polyline points="{points}" fill="none" stroke="#2563eb" stroke-width="2.5"/>')
    for r in rows:
        x, y = px(r["year"]), py(r["population"])
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#2563eb"/>')
        parts.append(svg_text(x, y - 10, f"{r['population']:,.0f}", 11))
    parts.append(svg_text(W / 2, H - 10, "Year"))
    parts.append(svg_text(18, H / 2, "Population (millions)", rotate=-90))
    return svg_wrap(W, H, "".join(parts))


def bar_svg(records, year):
    rows = sorted((r for r in records if r["year"] == year), key=lambda r: r["population"], reverse=True)[:10]
    if not rows:
        return None
    W, H, L, R, T, B = 800, 440, 70, 20, 50, 110
    ymax = max(r["population"] for r in rows) * 1.1
    plot_w, plot_h = W - L - R, H - T - B
    slot = plot_w / len(rows)
    bar_w = slot * 0.65
    parts = [svg_text(W / 2, 28, f"Top countries by population, {year}", 16, weight="bold")]
    for i in range(5):
        value = ymax * i / 4
        y = T + plot_h - value / ymax * plot_h
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        parts.append(svg_text(L - 8, y + 4, f"{value:,.0f}", anchor="end"))
    for i, r in enumerate(rows):
        x = L + i * slot + (slot - bar_w) / 2
        h = r["population"] / ymax * plot_h
        y = T + plot_h - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" fill="#2563eb"/>')
        parts.append(svg_text(x + bar_w / 2, y - 6, f"{r['population']:,.0f}", 11))
        parts.append(svg_text(x + bar_w / 2 + 6, T + plot_h + 16, r["country"], anchor="end", rotate=-40))
    parts.append(svg_text(18, T + plot_h / 2, "Population (millions)", rotate=-90))
    return svg_wrap(W, H, "".join(parts))


def region_svg(records, year):
    totals = {}
    for r in records:
        if r["year"] == year:
            totals[r["region"]] = totals.get(r["region"], 0) + r["population"]
    if not totals:
        return None
    W, H, cx, cy, radius = 640, 420, 190, 225, 150
    whole = sum(totals.values())
    parts = [svg_text(W / 2, 28, f"Population share by region, {year}", 16, weight="bold")]
    angle = -math.pi / 2
    legend_y = 120
    for i, (name, value) in enumerate(sorted(totals.items(), key=lambda x: x[1], reverse=True)):
        colour = PALETTE[i % len(PALETTE)]
        share = value / whole
        if share >= 0.9999:
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{colour}"/>')
        else:
            end = angle + share * 2 * math.pi
            x0, y0 = cx + radius * math.cos(angle), cy + radius * math.sin(angle)
            x1, y1 = cx + radius * math.cos(end), cy + radius * math.sin(end)
            big = 1 if end - angle > math.pi else 0
            parts.append(f'<path d="M{cx} {cy} L{x0:.1f} {y0:.1f} A{radius} {radius} 0 {big} 1 {x1:.1f} {y1:.1f} Z" '
                         f'fill="{colour}" stroke="white" stroke-width="2"/>')
            angle = end
        parts.append(f'<rect x="395" y="{legend_y - 12}" width="16" height="16" fill="{colour}"/>')
        parts.append(svg_text(420, legend_y, f"{name}: {share * 100:.1f}% ({value:,.0f} M)", anchor="start"))
        legend_y += 28
    return svg_wrap(W, H, "".join(parts))


def make_chart(kind, country, year):
    """Returns (bytes, content_type), or None when there is nothing to draw."""
    table = {
        "trend": (trend_chart, trend_svg, country),
        "bar": (bar_chart, bar_svg, year),
        "region": (region_chart, region_svg, year),
    }
    if kind not in table:
        return None
    png_func, svg_func, arg = table[kind]
    if HAS_PLOT:
        try:
            png = png_func(RECORDS, arg)
            return (png, "image/png") if png else None
        except Exception:
            pass                       # matplotlib problem -> use the built-in chart
    svg = svg_func(RECORDS, arg)
    return (svg.encode("utf-8"), "image/svg+xml") if svg else None


# ---------------------------------------------------------------
#  reports
# ---------------------------------------------------------------

def markdown_report():
    s = build_summary(RECORDS)
    if not s:
        return "# Population Data Chartbook Report\n\nNo data.\n"
    out = ["# Population Data Chartbook Report", "",
           f"Generated: {datetime.now():%Y-%m-%d %H:%M}", "",
           f"- Records: {s['records']}",
           f"- Countries: {s['countries']}",
           f"- Combined population (latest): {s['total']:.1f} million",
           f"- Average (latest): {s['average']:.1f} million",
           f"- Largest: {s['biggest']['country']} ({s['biggest']['population']:.1f}M)",
           f"- Smallest: {s['smallest']['country']} ({s['smallest']['population']:.1f}M)", "",
           "| Country | Latest year | Population (M) | Growth %/yr |", "|---|---|---|---|"]
    for c, r in sorted(s["latest"].items()):
        g = s["growth"].get(c)
        out.append(f"| {c} | {r['year']} | {r['population']:.1f} | {'n/a' if g is None else format(g, '.2f')} |")
    warns = find_warnings(RECORDS)
    if warns:
        out += ["", "## Warnings"] + [f"- {w}" for w in warns]
    return "\n".join(out) + "\n"


def csv_report():
    s = build_summary(RECORDS)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["country", "latest_year", "population_millions", "growth_pct_per_year"])
    if s:
        for c, r in sorted(s["latest"].items()):
            g = s["growth"].get(c)
            w.writerow([c, r["year"], r["population"], "" if g is None else round(g, 2)])
    return buf.getvalue()


# ---------------------------------------------------------------
#  HTML helpers
# ---------------------------------------------------------------

def esc(value):
    return html.escape(str(value), quote=True)


REGION_COLOURS = {
    "Asia": "#2563eb", "Africa": "#d97706", "Europe": "#7c3aed",
    "North America": "#16a34a", "South America": "#db2777", "Oceania": "#0891b2",
}


def badge(region):
    colour = REGION_COLOURS.get(region, "#64748b")
    return f'<span class="badge" style="background:{colour}1a;color:{colour}">{esc(region)}</span>'


GLOBE = """<svg class="globe" viewBox="0 0 400 400" fill="none" stroke="#9cc2ff" stroke-width="1.1" aria-hidden="true">
<circle cx="200" cy="200" r="180"/>
<ellipse cx="200" cy="200" rx="60" ry="180"/><ellipse cx="200" cy="200" rx="120" ry="180"/>
<line x1="200" y1="20" x2="200" y2="380"/>
<line x1="44" y1="110" x2="356" y2="110"/><line x1="26" y1="155" x2="374" y2="155"/>
<line x1="20" y1="200" x2="380" y2="200"/><line x1="26" y1="245" x2="374" y2="245"/>
<line x1="44" y1="290" x2="356" y2="290"/>
<g fill="#7dd3fc" stroke="none">
<circle cx="150" cy="140" r="4"/><circle cx="230" cy="120" r="3"/><circle cx="262" cy="172" r="5"/>
<circle cx="190" cy="215" r="3"/><circle cx="120" cy="232" r="4"/><circle cx="300" cy="228" r="3"/>
<circle cx="232" cy="282" r="4"/><circle cx="170" cy="302" r="3"/><circle cx="282" cy="104" r="3"/>
<circle cx="96" cy="170" r="3"/><circle cx="210" cy="160" r="6"/><circle cx="318" cy="170" r="3"/>
</g></svg>"""

CSS = """
:root{--blue:#1d4ed8;--ink:#1f2937;--muted:#64748b;--line:#e2e8f4;--bg:#eef2f9}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:flex;flex-direction:column;color:var(--ink);
 font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;background-color:var(--bg);
 background-image:radial-gradient(1100px 480px at 90% -8%,#d6e4ff 0,rgba(214,228,255,0) 65%),
 radial-gradient(800px 420px at -8% 8%,#dff1ff 0,rgba(223,241,255,0) 60%),radial-gradient(#c7d4ec 1px,transparent 1px);
 background-size:auto,auto,24px 24px;background-attachment:fixed}
.hero{position:relative;overflow:hidden;color:#fff;background:linear-gradient(115deg,#071633 0%,#0d2a73 52%,#1d4ed8 100%)}
.hero::after{content:"";position:absolute;inset:0;pointer-events:none;
 background:radial-gradient(600px 220px at 20% 125%,rgba(56,189,248,.28),transparent 70%)}
.globe{position:absolute;right:-70px;top:-95px;width:450px;height:450px;opacity:.42}
.hero .inner{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:28px 24px;display:flex;
 justify-content:space-between;align-items:center;gap:18px;flex-wrap:wrap}
.brand{display:flex;gap:16px;align-items:center}
.logo{width:56px;height:56px;border-radius:15px;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.28);
 display:flex;align-items:center;justify-content:center;font-size:28px}
.hero h1{margin:0;font-size:29px;letter-spacing:.2px}
.hero p{margin:5px 0 0;color:#bcd2ff;font-size:14px}
.pill{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.28);padding:9px 18px;border-radius:999px;font-size:13px}
.nav{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.93);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.nav .inner{max-width:1180px;margin:0 auto;padding:0 14px;display:flex;flex-wrap:wrap}
.nav a{padding:14px 16px;text-decoration:none;color:#334155;font-weight:600;font-size:14px;border-bottom:3px solid transparent}
.nav a:hover{color:var(--blue);background:#f4f7ff}
.nav a.on{color:var(--blue);border-bottom-color:var(--blue)}
main{flex:1;width:100%;max-width:1180px;margin:26px auto;padding:0 20px}
footer{text-align:center;color:var(--muted);font-size:12.5px;padding:22px 10px 28px}
h2{margin:0 0 14px;font-size:19px;color:#0f2a63}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px;margin-bottom:22px;box-shadow:0 8px 24px rgba(15,35,80,.06)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(176px,1fr));gap:16px;margin-bottom:22px}
.stat{background:#fff;border:1px solid var(--line);border-top:4px solid var(--blue);border-radius:14px;padding:16px;
 display:flex;gap:12px;align-items:center;box-shadow:0 8px 24px rgba(15,35,80,.06)}
.stat:nth-child(2){border-top-color:#16a34a}.stat:nth-child(3){border-top-color:#7c3aed}
.stat:nth-child(4){border-top-color:#d97706}.stat:nth-child(5){border-top-color:#db2777}.stat:nth-child(6){border-top-color:#0891b2}
.ico{font-size:26px;width:46px;height:46px;border-radius:12px;background:#eef3ff;display:flex;align-items:center;justify-content:center;flex:none}
.stat span{display:block;font-size:11.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.stat b{font-size:20px;color:#0f2a63;display:block;line-height:1.25}
.stat small{color:var(--muted);font-size:12px}
.tablewrap{overflow-x:auto;max-height:520px}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:10px 12px;border-bottom:1px solid #edf1f8;text-align:left;white-space:nowrap}
th{background:#eef3ff;color:#0f2a63;position:sticky;top:0;font-size:13px}
th a{color:inherit;text-decoration:none}
th a:hover{text-decoration:underline}
tbody tr:hover{background:#f6f9ff}
td.num,th.num{text-align:right}
.badge{padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600}
.pos{color:#15803d;font-weight:600}.neg{color:#b91c1c;font-weight:600}
label{display:block;font-weight:600;font-size:13px;margin:14px 0 5px;color:#334155}
input,select,textarea{padding:10px 11px;border:1px solid #c7d2e6;border-radius:8px;font-size:14px;width:100%;
 font-family:inherit;background:#fff}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--blue);box-shadow:0 0 0 3px rgba(29,78,216,.15)}
input[readonly]{background:#f1f5f9;color:#64748b}
.row{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-end}
.row>div{flex:1;min-width:150px}
button,.btn{background:var(--blue);color:#fff;border:0;border-radius:8px;padding:10px 18px;font-size:14px;cursor:pointer;
 text-decoration:none;display:inline-block;font-weight:600;font-family:inherit;margin:2px 4px 2px 0}
button:hover,.btn:hover{background:#1e40af}
.grey{background:#64748b!important}.grey:hover{background:#475569!important}
.green{background:#15803d!important}.green:hover{background:#166534!important}
.sm{padding:5px 11px;font-size:12.5px}
.red{background:#dc2626!important}.red:hover{background:#b91c1c!important}
.msg{padding:12px 16px;border-radius:9px;margin-bottom:16px;font-size:14px}
.ok{background:#dcfce7;color:#166534}.bad{background:#fee2e2;color:#991b1b}
.warn{background:#fef9c3;color:#854d0e;padding:10px 14px;border-radius:8px;margin:7px 0;font-size:14px}
.toast{position:fixed;top:16px;right:16px;z-index:50;padding:13px 18px;border-radius:10px;font-size:14px;font-weight:600;
 box-shadow:0 10px 30px rgba(0,0,0,.2);cursor:pointer;transition:opacity .4s,transform .4s}
.toast.hide{opacity:0;transform:translateY(-12px);pointer-events:none}
img.chart{max-width:100%;height:auto;border-radius:10px;border:1px solid var(--line);background:#fff}
.pager{margin-top:16px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:14px;color:var(--muted)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:18px}
.actions{display:flex;flex-wrap:wrap;gap:4px;align-items:center}
.inline{display:inline}
small.hint{color:var(--muted)}
.printonly{display:none}
@media print{
 .nav,.hero,.noprint,footer,.toast{display:none!important}
 body{background:#fff}.printonly{display:block}
 .card,.stat{box-shadow:none;break-inside:avoid}
}
"""

SCRIPT = """
var t = document.getElementById('toast');
if (t) {
  setTimeout(function () { t.classList.add('hide'); }, 4500);
  t.onclick = function () { t.classList.add('hide'); };
}
"""

NAV = [("/", "\U0001F4CA", "Dashboard"), ("/records", "\U0001F5C2\uFE0F", "Records"),
       ("/add", "\u2795", "Add record"), ("/charts", "\U0001F4C8", "Charts"),
       ("/import", "\U0001F4E5", "Import CSV")]

FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
           "%3Ccircle cx='32' cy='32' r='30' fill='%231d4ed8'/%3E"
           "%3Cpath d='M12 42h8V30h-8zm14 0h8V18h-8zm14 0h8V25h-8z' fill='white'/%3E%3C/svg%3E")


def page(title, body, active="", msg="", kind="ok"):
    links = ""
    for href, icon, text in NAV:
        cls = "on" if href == active else ""
        links += f'<a class="{cls}" href="{href}">{icon} {text}</a>'
    toast = f'<div class="toast {kind}" id="toast">{esc(msg)}</div>' if msg else ""
    note = ""
    if not HAS_PLOT:
        note = ('<div class="warn noprint" style="margin-bottom:16px">Charts are drawn with the built-in chart engine '
                'because matplotlib is not installed. Everything still works.</div>')
    countries = len({r["country"] for r in RECORDS})
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} | Population Data Chartbook</title>
<link rel="icon" href="{FAVICON}">
<style>{CSS}</style></head>
<body>
<header class="hero">{GLOBE}
  <div class="inner">
    <div class="brand"><div class="logo">&#127757;</div>
      <div><h1>Population Data Chartbook</h1><p>Python for Good &middot; Project #96 &middot; population in millions</p></div></div>
    <div class="pill">{len(RECORDS)} records &middot; {countries} countries</div>
  </div>
</header>
<nav class="nav"><div class="inner">{links}</div></nav>
<main>{note}{body}</main>
<footer>Population Data Chartbook &middot; built with Python &amp; Matplotlib &middot; data file: data/population.csv</footer>
{toast}
<script>{SCRIPT}</script>
</body></html>"""


def region_options(selected="", blank=""):
    opts = f'<option value="">{esc(blank)}</option>' if blank else ""
    for r in REGIONS:
        sel = " selected" if r == selected else ""
        opts += f'<option value="{esc(r)}"{sel}>{esc(r)}</option>'
    return opts


def year_options(selected="", blank=""):
    opts = f'<option value="">{esc(blank)}</option>' if blank else ""
    for y in sorted({r["year"] for r in RECORDS}):
        sel = " selected" if str(y) == str(selected) else ""
        opts += f'<option value="{y}"{sel}>{y}</option>'
    return opts


def country_options(selected=""):
    opts = ""
    for c in sorted({r["country"] for r in RECORDS}):
        sel = " selected" if c == selected else ""
        opts += f'<option value="{esc(c)}"{sel}>{esc(c)}</option>'
    return opts


def records_to_csv(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def filter_records(qs):
    keyword = qs.get("q", [""])[0].strip()
    region = qs.get("region", [""])[0].strip()
    year = qs.get("year", [""])[0].strip()
    sort = qs.get("sort", ["country"])[0]
    direction = qs.get("dir", ["asc"])[0]
    if sort not in ("country", "region", "year", "population"):
        sort = "country"
    if direction not in ("asc", "desc"):
        direction = "asc"
    rows = [r for r in RECORDS
            if (not keyword or keyword.lower() in r["country"].lower())
            and (not region or r["region"] == region)
            and (not year or str(r["year"]) == year)]
    if sort in ("country", "region"):
        rows.sort(key=lambda r: (r[sort].lower(), r["year"]), reverse=(direction == "desc"))
    else:
        rows.sort(key=lambda r: (r[sort], r["country"]), reverse=(direction == "desc"))
    return rows, keyword, region, year, sort, direction


# ---------------------------------------------------------------
#  pages
# ---------------------------------------------------------------

def growth_cell(g):
    if g is None:
        return "<span>n/a</span>"
    cls = "pos" if g >= 0 else "neg"
    arrow = "&#9650;" if g >= 0 else "&#9660;"
    return f'<span class="{cls}">{arrow} {abs(g):.2f}%</span>'


def dashboard_page(qs, msg="", kind="ok"):
    s = build_summary(RECORDS)
    if not s:
        body = """<div class="card"><h2>No data yet</h2>
        <p>Add a record, import a CSV file, or load the sample data.</p>
        <a class="btn" href="/add">Add record</a> <a class="btn grey" href="/import">Import CSV</a>
        <form method="post" action="/reset" class="inline"><button class="green">Load sample data</button></form></div>"""
        return page("Dashboard", body, "/", msg, kind)

    years = sorted({r["year"] for r in RECORDS})
    try:
        chart_year = int(qs.get("year", [""])[0])
    except ValueError:
        chart_year = years[-1]
    if chart_year not in years:
        chart_year = years[-1]

    big, small = s["biggest"], s["smallest"]
    cards = [("\U0001F30D", "Countries", s["countries"], "tracked"),
             ("\U0001F5C3\uFE0F", "Records", s["records"], "saved rows"),
             ("\U0001F465", "Combined (latest)", f"{s['total']:,.0f} M", "sum of latest values"),
             ("\U0001F4CA", "Average (latest)", f"{s['average']:,.0f} M", "per country"),
             ("\U0001F3C6", "Largest", big["country"], f"{big['population']:,.0f} M in {big['year']}"),
             ("\U0001F53B", "Smallest", small["country"], f"{small['population']:,.0f} M in {small['year']}")]
    stats = "".join(f'<div class="stat"><div class="ico">{i}</div><div><span>{esc(k)}</span>'
                    f'<b>{esc(v)}</b><small>{esc(sub)}</small></div></div>' for i, k, v, sub in cards)

    ranked = sorted(s["growth"].items(), key=lambda x: x[1], reverse=True)
    fast = "".join(f"<tr><td>{esc(c)}</td><td class='num'>{growth_cell(g)}</td></tr>" for c, g in ranked[:5])
    slow = "".join(f"<tr><td>{esc(c)}</td><td class='num'>{growth_cell(g)}</td></tr>"
                   for c, g in sorted(s["growth"].items(), key=lambda x: x[1])[:5])

    snap = ""
    for c, r in sorted(s["latest"].items()):
        snap += (f"<tr><td>{esc(c)}</td><td>{badge(r['region'])}</td><td>{r['year']}</td>"
                 f"<td class='num'>{r['population']:,.1f}</td><td class='num'>{growth_cell(s['growth'].get(c))}</td></tr>")

    warns = find_warnings(RECORDS)
    warn_html = ""
    if warns:
        warn_html = ('<div class="card"><h2>&#9888;&#65039; Warnings</h2>'
                     + "".join(f'<div class="warn">{esc(w)}</div>' for w in warns) + "</div>")

    body = f"""<div class="printonly"><h2>Population Data Chartbook Report</h2><p>Generated {datetime.now():%Y-%m-%d %H:%M}</p></div>
    <div class="stats">{stats}</div>
    {warn_html}
    <div class="grid2">
      <div class="card"><h2>&#128640; Fastest growing</h2><table><tr><th>Country</th><th class="num">Growth per year</th></tr>{fast}</table></div>
      <div class="card"><h2>&#128012; Slowest growing</h2><table><tr><th>Country</th><th class="num">Growth per year</th></tr>{slow}</table></div>
    </div>
    <div class="card"><h2>Charts for {chart_year}</h2>
      <form method="get" action="/" class="noprint" style="max-width:260px;margin-bottom:14px">
        <label>Show year</label><select name="year" onchange="this.form.submit()">{year_options(chart_year)}</select></form>
      <div class="grid2">
        <img class="chart" src="/chart?type=bar&year={chart_year}" alt="Top countries bar chart">
        <img class="chart" src="/chart?type=region&year={chart_year}" alt="Region share chart"></div></div>
    <div class="card"><h2>Country snapshot (latest record)</h2><div class="tablewrap">
      <table><tr><th>Country</th><th>Region</th><th>Year</th><th class="num">Population (M)</th><th class="num">Growth / yr</th></tr>{snap}</table></div></div>
    <div class="card noprint"><h2>Reports &amp; tools</h2>
      <div class="actions">
      <a class="btn" href="/export.md">&#11015; Markdown report</a>
      <a class="btn" href="/export.csv">&#11015; Summary CSV</a>
      <a class="btn" href="/data.csv">&#11015; All data CSV</a>
      <button class="grey" onclick="window.print()">&#128424; Print / Save as PDF</button>
      <form method="post" action="/reset" class="inline" onsubmit="return confirm('Replace ALL data with the original sample data?')">
        <button class="red">&#8635; Reset to sample data</button></form></div></div>"""
    return page("Dashboard", body, "/", msg, kind)


def records_page(qs, msg="", kind="ok"):
    rows, keyword, region, year, sort, direction = filter_records(qs)
    try:
        pg = max(1, int(qs.get("page", ["1"])[0]))
    except ValueError:
        pg = 1
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    pg = min(pg, pages)
    start = (pg - 1) * PAGE_SIZE
    chunk = rows[start:start + PAGE_SIZE]

    def link(**changes):
        params = {"q": keyword, "region": region, "year": year, "sort": sort, "dir": direction}
        params.update(changes)
        return "/records?" + urlencode(params)

    def head(col, label, cls=""):
        nxt = "desc" if (sort == col and direction == "asc") else "asc"
        arrow = ""
        if sort == col:
            arrow = " &#9650;" if direction == "asc" else " &#9660;"
        return f'<th class="{cls}"><a href="{link(sort=col, dir=nxt, page=1)}">{label}{arrow}</a></th>'

    body_rows = ""
    for r in chunk:
        edit = "/add?" + urlencode({"country": r["country"], "year": r["year"]})
        body_rows += f"""<tr><td>{esc(r['country'])}</td><td>{badge(r['region'])}</td><td>{r['year']}</td>
        <td class="num">{r['population']:,.1f}</td>
        <td><div class="actions"><a class="btn sm grey" href="{edit}">Edit</a>
        <form method="post" action="/delete" class="inline" onsubmit="return confirm('Delete this record?')">
        <input type="hidden" name="country" value="{esc(r['country'])}"><input type="hidden" name="year" value="{r['year']}">
        <button class="sm red">Delete</button></form></div></td></tr>"""
    if not body_rows:
        body_rows = '<tr><td colspan="5">No records match your search.</td></tr>'

    prev_link = f'<a class="btn sm grey" href="{link(page=pg - 1)}">&laquo; Prev</a>' if pg > 1 else ""
    next_link = f'<a class="btn sm grey" href="{link(page=pg + 1)}">Next &raquo;</a>' if pg < pages else ""
    shown = f"{start + 1}-{start + len(chunk)}" if chunk else "0"
    csv_link = "/records.csv?" + urlencode({"q": keyword, "region": region, "year": year, "sort": sort, "dir": direction})

    body = f"""<div class="card"><h2>&#128269; Search records</h2>
    <form method="get" action="/records"><div class="row">
      <div><label>Country keyword</label><input name="q" value="{esc(keyword)}" placeholder="e.g. ind"></div>
      <div><label>Region</label><select name="region">{region_options(region, "All regions")}</select></div>
      <div><label>Year</label><select name="year">{year_options(year, "All years")}</select></div>
      <div><button>Search</button><a class="btn grey" href="/records">Clear</a></div></div></form></div>
    <div class="card"><h2>Records ({len(rows)})</h2><div class="tablewrap">
    <table><tr>{head("country", "Country")}{head("region", "Region")}{head("year", "Year")}{head("population", "Population (M)", "num")}<th>Actions</th></tr>
    {body_rows}</table></div>
    <div class="pager">{prev_link}<span>Showing {shown} of {len(rows)} &middot; page {pg} of {pages}</span>{next_link}
      <a class="btn sm green" href="{csv_link}">&#11015; Download these rows (CSV)</a></div></div>"""
    return page("Records", body, "/records", msg, kind)


def add_page(values=None, errors=None, editing=False):
    v = values or {}
    err_html = ""
    if errors:
        err_html = '<div class="msg bad">' + "<br>".join(esc(e) for e in errors) + "</div>"
    ro = " readonly" if editing else ""
    title = "Edit record" if editing else "Add or update a record"
    button = "Update record" if editing else "Save record"
    cancel = '<a class="btn grey" href="/records">Cancel</a>' if editing else ""
    hidden = '<input type="hidden" name="editing" value="1">' if editing else ""
    body = f"""<div class="card" style="max-width:640px"><h2>{title}</h2>{err_html}
    <form method="post" action="/add">{hidden}
      <label>Country</label>
      <input name="country" value="{esc(v.get('country', ''))}" placeholder="e.g. Nepal" required maxlength="40"
             pattern="[A-Za-z][A-Za-z .'-]*" title="Letters only"{ro}>
      <label>Region</label><select name="region">{region_options(v.get('region', ''))}</select>
      <div class="row">
        <div><label>Year (1950-2100)</label>
          <input type="number" name="year" value="{esc(v.get('year', ''))}" min="1950" max="2100" step="1" placeholder="2020" required{ro}></div>
        <div><label>Population in millions (0.001-2000)</label>
          <input type="number" name="population" value="{esc(v.get('population', ''))}" min="0.001" max="2000" step="any" placeholder="29.1" required></div>
      </div><br>
      <button>{button}</button>{cancel}</form>
      <p><small class="hint">If the country and year already exist, the old value is replaced. The server re-checks every value too.</small></p></div>"""
    return page("Edit record" if editing else "Add record", body, "/add")


def charts_page(qs):
    kind = qs.get("type", ["trend"])[0]
    if kind not in ("trend", "bar", "region"):
        kind = "trend"
    countries = sorted({r["country"] for r in RECORDS})
    years = sorted({r["year"] for r in RECORDS})
    country = qs.get("country", [countries[0] if countries else ""])[0]
    year = qs.get("year", [str(years[-1]) if years else ""])[0]

    def sel(value):
        return " selected" if kind == value else ""

    if kind == "trend":
        picker = (f'<div><label>Country</label><select name="country" onchange="this.form.submit()">{country_options(country)}</select></div>'
                  f'<input type="hidden" name="year" value="{esc(year)}">')
    else:
        picker = (f'<div><label>Year</label><select name="year" onchange="this.form.submit()">{year_options(year)}</select></div>'
                  f'<input type="hidden" name="country" value="{esc(country)}">')

    try:
        ok = make_chart(kind, country, int(year) if year.isdigit() else 0) is not None
    except Exception:
        ok = False
    if ok:
        ext = "png" if HAS_PLOT else "svg"
        url = "/chart?" + urlencode({"type": kind, "country": country, "year": year})
        chart = (f'<img class="chart" src="{esc(url)}" alt="chart">'
                 f'<p><a class="btn green" href="{esc(url)}" download="chart.{ext}">&#11015; Download this chart ({ext.upper()})</a></p>')
    else:
        chart = "<p>Not enough data for that chart. Trend lines need at least 2 records for the country.</p>"

    body = f"""<div class="card"><h2>&#128200; Draw a chart</h2>
    <form method="get" action="/charts"><div class="row">
      <div><label>Chart type</label><select name="type" onchange="this.form.submit()">
        <option value="trend"{sel('trend')}>Trend line (one country)</option>
        <option value="bar"{sel('bar')}>Top 10 countries (one year)</option>
        <option value="region"{sel('region')}>Region share (one year)</option></select></div>
      {picker}
      <div><button>Show chart</button></div></div></form></div>
    <div class="card">{chart}</div>"""
    return page("Charts", body, "/charts")


def import_page(result=None):
    res = ""
    if result:
        added, errors = result
        res = f'<div class="msg {"ok" if added else "bad"}">Imported {added} row(s), {len(errors)} problem(s).</div>'
        if errors:
            res += ('<div class="card"><h2>Row-by-row errors</h2>'
                    + "".join(f'<div class="warn">{esc(e)}</div>' for e in errors) + "</div>")
    body = f"""{res}<div class="card" style="max-width:760px"><h2>&#128229; Import records from CSV</h2>
    <p>The file needs these columns: <b>country, region, year, population</b>.
       <a href="/template.csv">Download a template</a>.</p>
    <form method="post" action="/import">
      <label>Choose a CSV file</label>
      <input type="file" accept=".csv,text/csv" onchange="readFile(this)">
      <label>...or paste CSV text here</label>
      <textarea id="csvtext" name="csvtext" rows="10" placeholder="country,region,year,population&#10;Nepal,Asia,2020,29.1"></textarea><br><br>
      <button>Import</button>
      <button type="button" class="grey" onclick="document.getElementById('csvtext').value=''">Clear</button></form></div>
    <script>
    function readFile(input) {{
      var f = input.files[0]; if (!f) return;
      var reader = new FileReader();
      reader.onload = function (e) {{ document.getElementById('csvtext').value = e.target.result; }};
      reader.readAsText(f);
    }}
    </script>"""
    return page("Import CSV", body, "/import")


# ---------------------------------------------------------------
#  web server
# ---------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):

    def log_message(self, *args):      # keep the console quiet
        pass

    def reply(self, body, status=200, ctype="text/html; charset=utf-8", headers=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def download(self, text, filename, ctype="text/csv; charset=utf-8"):
        self.reply(text, ctype=ctype, headers={"Content-Disposition": f"attachment; filename={filename}"})

    def redirect(self, where):
        self.send_response(303)
        self.send_header("Location", where)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def read_form(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}

    # ---------- GET ----------
    def do_GET(self):
        try:
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            msg = qs.get("msg", [""])[0]
            kind = qs.get("kind", ["ok"])[0]
            path = url.path

            if path == "/":
                self.reply(dashboard_page(qs, msg, kind))
            elif path == "/records":
                self.reply(records_page(qs, msg, kind))
            elif path == "/add":
                country = qs.get("country", [""])[0]
                year = qs.get("year", [""])[0]
                found = next((r for r in RECORDS if r["country"] == country and str(r["year"]) == year), None)
                if found:
                    self.reply(add_page(found, editing=True))
                else:
                    self.reply(add_page())
            elif path == "/charts":
                self.reply(charts_page(qs))
            elif path == "/import":
                self.reply(import_page())
            elif path in ("/chart", "/chart.png"):
                year = qs.get("year", ["0"])[0]
                result = make_chart(qs.get("type", [""])[0], qs.get("country", [""])[0],
                                    int(year) if year.isdigit() else 0)
                if result:
                    self.reply(result[0], ctype=result[1])
                else:
                    self.reply("No chart", 404, "text/plain")
            elif path == "/export.md":
                self.download(markdown_report(), "population_report.md", "text/markdown; charset=utf-8")
            elif path == "/export.csv":
                self.download(csv_report(), "population_summary.csv")
            elif path == "/data.csv":
                rows = sorted(RECORDS, key=lambda r: (r["country"], r["year"]))
                self.download(records_to_csv(rows), "population_data.csv")
            elif path == "/records.csv":
                self.download(records_to_csv(filter_records(qs)[0]), "population_filtered.csv")
            elif path == "/template.csv":
                self.download("country,region,year,population\nNepal,Asia,2020,29.1\nKenya,Africa,2020,53.8\nPeru,South America,2020,33.0\n",
                              "import_template.csv")
            elif path == "/favicon.ico":
                self.reply("", 204, "text/plain")
            else:
                self.reply(page("Not found", "<div class='card'><h2>Page not found</h2><a class='btn' href='/'>Back to dashboard</a></div>"), 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as err:
            self.reply(page("Error", f"<div class='msg bad'>Something went wrong: {esc(err)}</div>"), 500)

    # ---------- POST ----------
    def do_POST(self):
        try:
            path = urlparse(self.path).path
            form = self.read_form()

            if path == "/add":
                editing = form.get("editing") == "1"
                clean, err = check_row(form)
                if err:
                    self.reply(add_page(form, [err], editing))
                    return
                for r in RECORDS:
                    if r["country"] == clean["country"] and r["year"] == clean["year"]:
                        r.update(clean)
                        save_records(RECORDS)
                        self.redirect("/records?q=" + quote(clean["country"]) + "&msg=" + quote("Record updated."))
                        return
                RECORDS.append(clean)
                save_records(RECORDS)
                self.redirect("/records?q=" + quote(clean["country"]) + "&msg=" + quote("Record saved."))

            elif path == "/delete":
                country = form.get("country", "")
                year = form.get("year", "")
                before = len(RECORDS)
                RECORDS[:] = [r for r in RECORDS if not (r["country"] == country and str(r["year"]) == year)]
                if len(RECORDS) < before:
                    save_records(RECORDS)
                    self.redirect("/records?msg=" + quote("Record deleted."))
                else:
                    self.redirect("/records?kind=bad&msg=" + quote("Record not found."))

            elif path == "/import":
                text = form.get("csvtext", "").strip()
                if not text:
                    self.reply(import_page((0, ["nothing to import - choose a file or paste some CSV text"])))
                    return
                added, errors = 0, []
                try:
                    reader = csv.DictReader(io.StringIO(text))
                    for line_no, row in enumerate(reader, start=2):
                        clean, err = check_row(row)
                        if err:
                            errors.append(f"line {line_no}: {err}")
                            continue
                        if any(r["country"] == clean["country"] and r["year"] == clean["year"] for r in RECORDS):
                            errors.append(f"line {line_no}: duplicate {clean['country']} {clean['year']}")
                            continue
                        RECORDS.append(clean)
                        added += 1
                except csv.Error:
                    errors.append("the text could not be read as CSV")
                if added:
                    save_records(RECORDS)
                self.reply(import_page((added, errors)))

            elif path == "/reset":
                RECORDS[:] = make_seed()
                save_records(RECORDS)
                self.redirect("/?msg=" + quote("Sample data loaded."))

            else:
                self.reply(page("Not found", "<div class='card'><h2>Page not found</h2></div>"), 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as err:
            self.reply(page("Error", f"<div class='msg bad'>Something went wrong: {esc(err)}</div>"), 500)


def find_free_port(start=8000):
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


def main():
    port = find_free_port()
    server = HTTPServer(("127.0.0.1", port), Handler)
    address = f"http://127.0.0.1:{port}"
    print("=" * 46)
    print("  Population Data Chartbook is running")
    print(f"  Open: {address}")
    print("  (close this window or press Ctrl+C to stop)")
    print("=" * 46)
    if not HAS_PLOT:
        print("Note: matplotlib not found - using the built-in charts (the site works the same).")
    threading.Timer(1.0, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Bye!")
    finally:
        server.server_close()


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print("Could not start the app:", err)
        input("Press Enter to close...")
