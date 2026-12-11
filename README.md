# Electronics Repair Service Management System (ERSMS)

A Python application for an electronics repair shop, with a graphical window
(Tkinter) and a text menu. It records
customers and repair jobs, assigns technicians automatically, tracks each job
through a fixed workflow, calculates bills with GST, imports and cleans job
data from CSV files, and produces statistics, findings and charts.

Course: IT Workshop (Python), PCC CS(AIML)393, session 2026-2027.

## 1. Software and dependencies

| Item | Version used | Purpose |
|------|--------------|---------|
| Python | 3.14.7 (3.10 or newer works) | Programming language |
| NumPy | 2.5.5 | Arrays, matrix, statistics, linear trend |
| Matplotlib | 3.11.2 | Charts (PNG) and design diagrams |
| openpyxl | 3.1.5 | Writing the Excel test plan (only for `tests/make_test_plan.py`) |
| sqlite3 | 3.50.4 (built into Python) | Database |
| tkinter | 8.6 (built into Python) | Graphical user interface |
| csv, datetime, heapq, re, unittest, argparse | built into Python | File I/O, dates, priority queue, patterns, tests |

Operating system: Windows 11 (also runs on Linux and macOS).

## 2. Setup

```powershell
cd Electronics_Repair_Service_Management_System
py -m pip install -r requirements.txt
```

## 3. How to run

The entry files are **`gui.py`** (graphical window) and **`main.py`** (text menu).
Both use the same modules and the same database.

| Command | What it does |
|---------|--------------|
| `py gui.py` | Opens the graphical window (same as `py main.py --gui`) |
| `py main.py` | Starts the interactive text menu |
| `py main.py --demo` | Resets the database, imports the sample data and runs every main feature automatically |
| `py main.py --reset` | Starts the menu with an empty database |
| `py -m unittest -v` | Runs the 24 automated tests |
| `py tests/make_test_plan.py` | Runs the 27 test-plan cases and writes `docs/ERSMS_Test_Plan.xlsx` |
| `py data/generate_sample_data.py` | Re-creates `data/sample_jobs.csv` (fixed seed, same file every time) |
| `py docs/make_diagrams.py` | Re-draws the flowchart and module diagram |

On Linux or macOS use `python3` instead of `py`.

For a first run, the window offers to load the sample data by itself. In the
text menu, choose option **13** (reset and load sample data), or run
`py main.py --demo`.

## 4. Graphical window (`gui.py`)

| Tab | What you can do |
|-----|-----------------|
| Dashboard | 5 key figures, the 4 charts (live), written findings, device x status matrix, save charts as PNG |
| Repair Jobs | list jobs (newest first, coloured by status), filter by status, search; **New job**, **Details**, **Update status**, **Add part**, **Labour / discount**, **Invoice** |
| Customers | add a customer, live search; double-click a customer to see their jobs |
| Work Queue | technician workload and the priority work queue (overdue jobs in red) |
| Data | import a CSV (Browse...) with the cleaning report, export to CSV, reset and load sample data |

Wrong input is never saved: the form shows what is wrong and stays open.
Screenshots are in `docs/screenshots/`.

## 5. Text menu (`main.py`)

```
 1. Add new customer               8. Generate invoice
 2. View / search customers        9. Technician workload & work queue
 3. Register new repair job       10. Import jobs from CSV (with cleaning)
 4. List repair jobs              11. Export jobs to CSV
 5. View job details              12. Analytics report & charts
 6. Update job status             13. Reset database & load sample data
 7. Add parts / labour / discount  0. Exit
```

Type `q` at any question to cancel and go back to the menu.

## 6. Folder structure

```
gui.py                     entry file: graphical window (Tkinter)
main.py                    entry file: text menu, --demo, --gui
ersms/
  config.py                all parameters (rates, GST, limits, workflow)
  validation.py            input checking with clear error messages
  database.py              SQLite storage (SQL queries)
  services.py              complete operations (register job, change status, import)
  billing.py               bill calculation (NumPy) and invoice text
  scheduler.py             technician assignment, work queue, workflow, dates
  data_io.py               CSV reading, cleaning, export
  analytics.py             statistics, trend, findings, charts
  display.py               console tables
data/
  schema.sql               database tables (SQL script)
  technicians.csv          5 technicians loaded on first run
  sample_jobs.csv          95 sample job rows (86 valid, 9 invalid on purpose)
  generate_sample_data.py  creates sample_jobs.csv
tests/
  test_ersms.py            24 unit tests (normal, invalid, boundary)
  make_test_plan.py        test plan runner -> docs/ERSMS_Test_Plan.xlsx
docs/
  flowchart.png            program flowchart
  module_diagram.png       system / module diagram
  screenshots/             screenshots of the graphical window
  STUDY_GUIDE.md           explanation of every part (for viva preparation)
  ERSMS_Test_Plan.xlsx     software test plan with actual results
output/                    generated: invoices, CSV exports, charts
```

## 7. Expected sample output

`py main.py --demo` prints (shortened):

```
  Rows read     : 95
  Rows imported : 86
  Rows rejected : 9
  ...
  JOB0087 -> technician Sneha Ghosh, expected 2026-12-14
  ...
                               GRAND TOTAL (Rs.)       8305.26
  ...
  Total jobs        : 87
  Total revenue     : Rs. 301,943.31
  Findings:
   * Mobile repairs are the most common (28 of 87 jobs).
   * A delivered repair takes 5.5 days on average (median 5, spread +/- 2.2).
   * 80.6 % of jobs were finished within the 7-day target; 14 were late.
```

It also creates four charts in `output/`, plus `output/invoice_JOB0087.txt`,
`output/jobs_export.csv` and `output/rejected_rows.csv`.

The technician name and expected date for JOB0087 depend on the day you run
the demo, because a new job uses today's date.

## 8. Changing parameters

All rates and limits are in `ersms/config.py`. For example, change
`GST_RATE = 0.18` to `0.12` and run `py main.py --demo` (or reopen `py gui.py`)
again: every bill and the total revenue change.
