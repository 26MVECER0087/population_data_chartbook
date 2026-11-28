# Population Data Chartbook
**Python for Good - Project #96 (Data & Visualization)**

A small web dashboard (runs locally, no server setup) for storing, validating, searching,
summarising and charting population data (in millions). A terminal version is included too.

## Quick start
1. Install Python 3.10 or newer.
2. Double-click `run_chartbook.bat` (Windows) or run `./run_chartbook.sh` (Mac/Linux).
   Or from a terminal in this folder:
   ```
   python population_chartbook_web.py
   ```
3. Your browser opens the site at http://127.0.0.1:8000 by itself. Close the black console window to stop it.

Charts use **Matplotlib**. If it is missing the app tries `pip install matplotlib` automatically; if that is
not possible it falls back to a built-in chart engine, so every page still works.
Manual install: `python -m pip install matplotlib`

## Files
| File | What it is |
|---|---|
| `population_chartbook_web.py` | Main app (website). Only the standard library + optional Matplotlib |
| `population_chartbook_terminal.py` | Same project as a menu-driven terminal app |
| `data/population.csv` | Live data file (36 sample records, 12 countries x 2000/2010/2020) |
| `data/population.json` | Same sample data in JSON |
| `run_chartbook.bat` / `.sh` | One-click launchers |
| `requirements.txt` | `matplotlib` |

If `data/population.csv` is deleted or corrupted, the app rebuilds it from the sample data automatically.

## Feature checklist (from the brief)
**Must-have**
- Interactive interface: dashboard, records, add/edit, charts, import
- Defensive validation: letters-only country, region list, year 1950-2100, population 0.001-2000 M (browser + server side)
- Core logic: latest values, combined/average, largest/smallest, yearly growth rate (compound)
- Persistence: every change is saved to `data/population.csv` and survives restarts
- Search & filter: keyword, region, year; sortable columns; pagination; filtered CSV download
- Executive summary: totals, averages, fastest/slowest growing, country snapshot table
- Plotting: trend line, top-10 bar chart, region pie chart (PNG download)

**Stretch**
- Export: Markdown report, summary CSV, full data CSV, Print / Save as PDF
- Threshold warnings: flags growth above 4% per year or drops below -2% per year
- Bulk import: upload or paste CSV, row-by-row error list (line number + reason), template download

## Demo script (2-3 minutes)
1. Launch the app - show the dashboard (cards, charts, snapshot table).
2. **Add record**: try year `3000`, an empty country, and `Ne123` - show the validation messages, then save `Nepal, Asia, 2020, 29.1`.
3. **Records**: search `nep`, sort by population, edit the record, then delete it.
4. **Add** two records for a new country with a big jump (e.g. 1 M in 2000 and 100 M in 2010) - the dashboard shows a warning.
5. **Charts**: trend line for India, top-10 bar for 2020, region share.
6. **Import CSV**: paste rows with a bad region and a duplicate - show the error list.
7. Close the app, launch it again - the data is still there (persistence).
8. Dashboard -> **Markdown report** / **Print / Save as PDF**.

## Troubleshooting
- *Nothing opens*: copy the address printed in the console window (http://127.0.0.1:8000) into your browser.
- *Double-click opens an editor*: use `run_chartbook.bat`, or run the command above in the VS Code terminal.
- *Port busy*: the app automatically picks the next free port (8001, 8002, ...), see the console.
- *Reset everything*: Dashboard -> "Reset to sample data".
