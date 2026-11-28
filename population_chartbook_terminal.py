"""
Population Data Chartbook
Python for Good - Project #96

A small terminal app to store, search, summarise and chart
population data (in millions) for a few countries.

Run:  python population_chartbook_terminal.py
Needs: matplotlib  (pip install matplotlib)
"""

import csv
import os
from datetime import datetime

try:
    import matplotlib.pyplot as plt
    HAS_PLOT = True
except ImportError:
    HAS_PLOT = False

DATA_FILE = "data/population.csv"
CHART_DIR = "charts"
REPORT_DIR = "reports"
FIELDS = ["country", "region", "year", "population"]
REGIONS = ["Asia", "Africa", "Europe", "North America", "South America", "Oceania"]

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


# ---------- input helpers ----------

def ask_text(prompt, allow_blank=False):
    while True:
        value = input(prompt).strip()
        if value == "" and allow_blank:
            return ""
        if value == "":
            print("  ! This can't be empty.")
            continue
        if not all(ch.isalpha() or ch in " .-'" for ch in value):
            print("  ! Use letters only (spaces, - and . are fine).")
            continue
        return value.title()


def ask_number(prompt, low, high, kind=float, allow_blank=False):
    while True:
        raw = input(prompt).strip()
        if raw == "" and allow_blank:
            return None
        try:
            num = kind(raw)
        except ValueError:
            print("  ! Please type a valid number.")
            continue
        if num < low or num > high:
            print(f"  ! Must be between {low} and {high}.")
            continue
        return num


def ask_region():
    print("Regions:")
    for i, r in enumerate(REGIONS, 1):
        print(f"  {i}. {r}")
    choice = ask_number("Pick a region number: ", 1, len(REGIONS), int)
    return REGIONS[choice - 1]


# ---------- validation ----------

def check_row(row):
    """Returns (clean_row, error_message). One of them is None."""
    try:
        country = row["country"].strip().title()
        region = row["region"].strip().title()
        year = int(row["year"])
        pop = float(row["population"])
    except (KeyError, ValueError, AttributeError):
        return None, "missing or non-numeric value"
    if not country:
        return None, "country is blank"
    if region not in REGIONS:
        return None, f"unknown region '{region}'"
    if not 1950 <= year <= 2100:
        return None, f"year {year} out of range (1950-2100)"
    if not 0.001 <= pop <= 2000:
        return None, f"population {pop} out of range (0.001-2000 million)"
    return {"country": country, "region": region, "year": year, "population": pop}, None


# ---------- storage ----------

def save_records(records):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)


def make_seed():
    rows = []
    for country, region, p2000, p2010, p2020 in SEED:
        for year, pop in ((2000, p2000), (2010, p2010), (2020, p2020)):
            rows.append({"country": country, "region": region, "year": year, "population": pop})
    return rows


def load_records():
    if not os.path.exists(DATA_FILE):
        print("No data file found, creating one with sample data...")
        rows = make_seed()
        save_records(rows)
        return rows
    good = []
    skipped = 0
    try:
        with open(DATA_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                clean, err = check_row(row)
                if clean:
                    good.append(clean)
                else:
                    skipped += 1
    except (OSError, csv.Error):
        print("Data file looks corrupted. Starting again with sample data.")
        good = make_seed()
        save_records(good)
        return good
    if skipped:
        print(f"Note: skipped {skipped} bad row(s) in the data file.")
    if not good:
        good = make_seed()
        save_records(good)
    return good


# ---------- display ----------

def print_table(rows, page_size=10):
    if not rows:
        print("  (nothing to show)")
        return
    header = f"{'#':<4}{'Country':<16}{'Region':<16}{'Year':<7}{'Pop (M)':>10}"
    for start in range(0, len(rows), page_size):
        print(header)
        print("-" * len(header))
        for i, r in enumerate(rows[start:start + page_size], start + 1):
            print(f"{i:<4}{r['country']:<16}{r['region']:<16}{r['year']:<7}{r['population']:>10.1f}")
        if start + page_size < len(rows):
            more = input(f"-- {start + page_size}/{len(rows)} shown, Enter for more, q to stop: ")
            if more.strip().lower() == "q":
                break
    print(f"({len(rows)} record(s))")


def latest_by_country(records):
    latest = {}
    for r in records:
        if r["country"] not in latest or r["year"] > latest[r["country"]]["year"]:
            latest[r["country"]] = r
    return latest


def growth_rate(records, country):
    """Average yearly growth % between first and last record of a country."""
    rows = sorted((r for r in records if r["country"] == country), key=lambda r: r["year"])
    if len(rows) < 2:
        return None
    first, last = rows[0], rows[-1]
    years = last["year"] - first["year"]
    if years == 0 or first["population"] == 0:
        return None
    return ((last["population"] / first["population"]) ** (1 / years) - 1) * 100


# ---------- features ----------

def add_record(records):
    print("\n--- Add a record ---")
    country = ask_text("Country: ")
    region = ask_region()
    year = ask_number("Year (1950-2100): ", 1950, 2100, int)
    pop = ask_number("Population in millions (0.001-2000): ", 0.001, 2000, float)

    for r in records:
        if r["country"] == country and r["year"] == year:
            ans = input("That country/year already exists. Overwrite? (y/n): ").lower()
            if ans != "y":
                print("Cancelled.")
                return
            r["region"], r["population"] = region, pop
            save_records(records)
            print("Record updated.")
            return
    records.append({"country": country, "region": region, "year": year, "population": pop})
    save_records(records)
    print("Record saved.")


def search_records(records):
    print("\n--- Search (press Enter to skip any filter) ---")
    keyword = ask_text("Country keyword: ", allow_blank=True).lower()
    region = input("Region (e.g. Asia): ").strip().title()
    year = ask_number("Year: ", 1950, 2100, int, allow_blank=True)
    found = []
    for r in records:
        if keyword and keyword not in r["country"].lower():
            continue
        if region and r["region"] != region:
            continue
        if year and r["year"] != year:
            continue
        found.append(r)
    print_table(found)


def build_summary(records):
    latest = latest_by_country(records)
    total = sum(r["population"] for r in latest.values())
    avg = total / len(latest)
    biggest = max(latest.values(), key=lambda r: r["population"])
    smallest = min(latest.values(), key=lambda r: r["population"])
    growth = {}
    for c in latest:
        g = growth_rate(records, c)
        if g is not None:
            growth[c] = g
    return {
        "records": len(records),
        "countries": len(latest),
        "total": total,
        "average": avg,
        "biggest": biggest,
        "smallest": smallest,
        "growth": growth,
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


def show_summary(records):
    s = build_summary(records)
    print("\n=========== SUMMARY ===========")
    print(f"Records stored   : {s['records']}")
    print(f"Countries        : {s['countries']}")
    print(f"Combined (latest): {s['total']:.1f} million")
    print(f"Average (latest) : {s['average']:.1f} million")
    print(f"Largest          : {s['biggest']['country']} ({s['biggest']['population']:.1f}M, {s['biggest']['year']})")
    print(f"Smallest         : {s['smallest']['country']} ({s['smallest']['population']:.1f}M, {s['smallest']['year']})")
    if s["growth"]:
        ranked = sorted(s["growth"].items(), key=lambda x: x[1], reverse=True)
        print("\nFastest growing:")
        for c, g in ranked[:3]:
            print(f"  {c:<14}{g:>6.2f}% per year")
        print("Slowest growing:")
        for c, g in ranked[-3:]:
            print(f"  {c:<14}{g:>6.2f}% per year")
    warns = find_warnings(records)
    if warns:
        print("\n\033[33mWarnings:\033[0m")
        for w in warns:
            print("  ! " + w)
    print("===============================")


# ---------- charts ----------

def finish_chart(filename):
    os.makedirs(CHART_DIR, exist_ok=True)
    path = os.path.join(CHART_DIR, filename)
    plt.tight_layout()
    plt.savefig(path, dpi=120)
    print(f"Chart saved to {path}")
    try:
        plt.show()
    except Exception:
        pass
    plt.close()
    return path


def pick_year(records):
    years = sorted({r["year"] for r in records})
    print("Available years:", ", ".join(str(y) for y in years))
    while True:
        y = ask_number("Year: ", 1950, 2100, int)
        if y in years:
            return y
        print("  ! No data for that year.")


def trend_chart(records):
    country = ask_text("Country for trend line: ")
    rows = sorted((r for r in records if r["country"] == country), key=lambda r: r["year"])
    if len(rows) < 2:
        print("Need at least 2 records for that country.")
        return None
    plt.figure(figsize=(7, 4))
    plt.plot([r["year"] for r in rows], [r["population"] for r in rows], marker="o")
    plt.title(f"Population trend - {country}")
    plt.xlabel("Year")
    plt.ylabel("Population (millions)")
    plt.grid(True, alpha=0.3)
    return finish_chart(f"trend_{country.lower().replace(' ', '_')}.png")


def bar_chart(records, year=None):
    year = year or pick_year(records)
    rows = sorted((r for r in records if r["year"] == year), key=lambda r: r["population"], reverse=True)[:10]
    plt.figure(figsize=(8, 4.5))
    plt.bar([r["country"] for r in rows], [r["population"] for r in rows], color="steelblue")
    plt.title(f"Top countries by population, {year}")
    plt.ylabel("Population (millions)")
    plt.xticks(rotation=40, ha="right")
    return finish_chart(f"top_countries_{year}.png")


def region_chart(records, year=None):
    year = year or pick_year(records)
    totals = {}
    for r in records:
        if r["year"] == year:
            totals[r["region"]] = totals.get(r["region"], 0) + r["population"]
    plt.figure(figsize=(6, 6))
    plt.pie(list(totals.values()), labels=list(totals.keys()), autopct="%1.1f%%")
    plt.title(f"Population share by region, {year}")
    return finish_chart(f"regions_{year}.png")


def chart_menu(records):
    if not HAS_PLOT:
        print("Matplotlib isn't installed. Run: pip install matplotlib")
        return
    print("\n1. Trend line for a country\n2. Bar chart (top 10 for a year)\n3. Region pie chart")
    choice = input("Choose: ").strip()
    if choice == "1":
        trend_chart(records)
    elif choice == "2":
        bar_chart(records)
    elif choice == "3":
        region_chart(records)
    else:
        print("Not a valid chart option.")


# ---------- export / import ----------

def export_report(records):
    os.makedirs(REPORT_DIR, exist_ok=True)
    s = build_summary(records)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    md_path = os.path.join(REPORT_DIR, f"report_{stamp}.md")
    csv_path = os.path.join(REPORT_DIR, f"summary_{stamp}.csv")
    latest = latest_by_country(records)

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Population Data Chartbook Report\n\n")
        f.write(f"Generated: {datetime.now():%Y-%m-%d %H:%M}\n\n")
        f.write(f"- Records: {s['records']}\n- Countries: {s['countries']}\n")
        f.write(f"- Combined population (latest): {s['total']:.1f} million\n")
        f.write(f"- Average (latest): {s['average']:.1f} million\n")
        f.write(f"- Largest: {s['biggest']['country']} ({s['biggest']['population']:.1f}M)\n")
        f.write(f"- Smallest: {s['smallest']['country']} ({s['smallest']['population']:.1f}M)\n\n")
        f.write("| Country | Latest year | Population (M) | Growth %/yr |\n|---|---|---|---|\n")
        for c, r in sorted(latest.items()):
            g = s["growth"].get(c)
            f.write(f"| {c} | {r['year']} | {r['population']:.1f} | {'n/a' if g is None else f'{g:.2f}'} |\n")
        warns = find_warnings(records)
        if warns:
            f.write("\n## Warnings\n")
            for w in warns:
                f.write(f"- {w}\n")

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["country", "latest_year", "population_millions", "growth_pct_per_year"])
        for c, r in sorted(latest.items()):
            g = s["growth"].get(c)
            w.writerow([c, r["year"], r["population"], "" if g is None else round(g, 2)])

    print(f"Report saved: {md_path}")
    print(f"CSV saved   : {csv_path}")
    if HAS_PLOT:
        bar_chart(records, year=max(r["year"] for r in records))


def import_csv(records):
    path = input("Path of CSV file to import: ").strip().strip('"')
    if not os.path.exists(path):
        print("File not found.")
        return
    added, errors = 0, []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for line_no, row in enumerate(csv.DictReader(f), start=2):
                clean, err = check_row(row)
                if err:
                    errors.append(f"line {line_no}: {err}")
                    continue
                exists = any(r["country"] == clean["country"] and r["year"] == clean["year"] for r in records)
                if exists:
                    errors.append(f"line {line_no}: duplicate {clean['country']} {clean['year']}")
                    continue
                records.append(clean)
                added += 1
    except (OSError, csv.Error, UnicodeDecodeError):
        print("Couldn't read that file as CSV.")
        return
    save_records(records)
    print(f"Imported {added} row(s), {len(errors)} problem(s).")
    if errors:
        with open("import_errors.log", "w", encoding="utf-8") as log:
            log.write("\n".join(errors))
        print("Details written to import_errors.log")


# ---------- main loop ----------

BANNER = r"""
 ============================================
   POPULATION DATA CHARTBOOK
   Python for Good  |  Project #96
 ============================================"""

MENU = """
 1. View all records
 2. Add / update a record
 3. Search records
 4. Summary report
 5. Draw a chart
 6. Export report (Markdown + CSV + chart)
 7. Import records from CSV
 0. Exit
"""


def main():
    print(BANNER)
    records = load_records()
    print(f"Loaded {len(records)} records.")
    while True:
        print(MENU)
        choice = input("Your choice: ").strip()
        if choice == "1":
            print_table(sorted(records, key=lambda r: (r["country"], r["year"])))
        elif choice == "2":
            add_record(records)
        elif choice == "3":
            search_records(records)
        elif choice == "4":
            show_summary(records)
        elif choice == "5":
            chart_menu(records)
        elif choice == "6":
            export_report(records)
        elif choice == "7":
            import_csv(records)
        elif choice == "0":
            save_records(records)
            print("Data saved. Goodbye!")
            break
        else:
            print("Please pick a number from the menu.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Bye!")
