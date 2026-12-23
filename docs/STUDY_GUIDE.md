# ERSMS Study Guide: understand every part before the viva

This guide is for you, not for submission. Read it with the code open beside
it. The best way to learn the project is to run `py main.py --demo`, then use
the window (`py gui.py`) and the text menu yourself, then read each file in
the order given in section 2.

---

## 1. The big picture

A repair shop receives devices (mobiles, laptops, TVs...). For every device
the program:

1. records the **customer** (name and phone),
2. creates a **repair job** and **assigns a technician** automatically,
3. estimates the **ready date**,
4. moves the job through a fixed **workflow**:
   `Received -> Diagnosing -> Repairing -> Ready -> Delivered` (or `Cancelled`),
5. records **parts and labour** and calculates the **bill with GST**,
6. can **import** old job records from a CSV file, **cleaning** them first,
7. produces **statistics, findings and charts** for the shop owner.

The layers, from top to bottom:

```
gui.py / main.py  what the user sees: the window, or the text menu
services.py       complete operations ("register a job", "change status")
billing / scheduler / validation / data_io / analytics / display
                  helper modules, each doing one kind of work
database.py       the only file that writes SQL
data/ersms.db     the SQLite database file
```

**Why split it like this?** Each file has one job, so it is easy to test and
easy to explain ("modular program organisation"). For example, `billing.py`
never touches the database, so its maths can be tested with hand-worked
numbers.

---

## 2. File by file (read in this order)

### 2.1 `ersms/config.py`: parameters
Only constants: device types, labour rate per hour, GST rate (18 %),
diagnosis fee (Rs. 199), urgent surcharge (20 %), maximum discount (30 %),
the workflow table `STATUS_FLOW` and validation limits.

*Concepts:* variables, data types (str, float, int), **tuples**, **dictionaries**.
*Viva demo:* change `GST_RATE` or `LABOUR_RATE["Mobile"]`, run the demo again
and show that the bill changes.

### 2.2 `ersms/validation.py`: input checking
Every function takes raw text, checks it, and **returns a clean value or
raises `ValueError` with a clear message**.

| Function | Rule |
|----------|------|
| `validate_name` | 2-50 characters, letters/space/dot/apostrophe, returned in Title Case |
| `validate_phone` | removes spaces, dashes, `+91` or leading `0`; must be 10 digits starting 6-9 |
| `validate_email` | optional; checked with a regular expression |
| `validate_choice` | matches an option ignoring case, or its number (1, 2, 3...) |
| `validate_device_type` | as above, plus aliases: "tv" -> Television, "phone" -> Mobile |
| `validate_number` / `validate_int` | numeric and inside [low, high]; rejects "abc" and NaN |
| `validate_date` | accepts `2026-12-11`, `11/12/2026`, `11-12-2026`; refuses future dates |

*Concepts:* conditions, loops (trying several date formats), string methods,
**regular expressions**, **exceptions**.
Note the trick `number != number`: only NaN ("not a number") is unequal to itself.

### 2.3 `data/schema.sql` + `ersms/database.py`: storage
Five tables (see section 4). `database.py` opens the database, runs
`schema.sql`, and has one small function per query (`add_customer`,
`list_jobs`, `open_job_counts`...).

Key points to explain:
* `?` placeholders (`"... WHERE phone = ?", (phone,)`) prevent **SQL injection**.
  User text is never pasted into SQL.
* `conn.row_factory = sqlite3.Row` lets us write `row["name"]`.
* `PRAGMA foreign_keys = ON` makes SQLite enforce the `REFERENCES` rules.
* A duplicate phone raises `sqlite3.IntegrityError`, which is turned into a
  friendly `ValueError`.
* `load_technicians` **reads a CSV file** (file input).

### 2.4 `ersms/billing.py`: the bill (numerical method)

```
parts_total = quantities · unit_prices            (NumPy dot product)
labour      = hours x rate(device)   (0 if under warranty)
subtotal    = 199 + parts_total + labour
surcharge   = subtotal x 20 %        (only Urgent)
discount    = (subtotal + surcharge) x discount %
taxable     = subtotal + surcharge - discount
GST         = taxable x 18 %
total       = taxable + GST           (rounded to 2 decimals)
```

**Worked example (TC11 / demo job):** Laptop, urgent, parts 4200 + 650,
2.5 h, 5 % discount.
subtotal = 199 + 4850 + 2.5x450 = **6174.00**;
surcharge = 1234.80; discount = 5 % of 7408.80 = 370.44;
taxable = **7038.36**; GST = 1266.90; total = **8305.26**.
Work this out on paper once, so you can do it in front of the examiner.

`invoice_text` builds the invoice using f-string alignment (`:<30`, `:>14.2f`).

### 2.5 `ersms/scheduler.py`: the algorithms

**a) Workflow check (finite state machine).** `STATUS_FLOW` is a dictionary
"state -> allowed next states". `can_change_status("Received", "Delivered")`
is False because Delivered is not in the list for Received. This stops
mistakes such as delivering an unrepaired device.

**b) Technician assignment (greedy, least workload).**
For each technician: skip if they lack the skill; skip if they already have
5 open jobs; otherwise build the key `(open_jobs, -experience, id)`.
The **smallest key wins**. Python compares tuples item by item, so:
fewest jobs first; if equal, more experience (that's why experience is
negative); if still equal, the lower id. If nobody qualifies -> `None`
(the job stays unassigned). Time complexity O(n) for n technicians.

**c) Ready-date estimate.** Base days per device (config). Urgent = half
(rounded up with `math.ceil`), Low = +1 day. `add_working_days` loops day by
day and **skips Sundays** (`weekday() == 6`).
Example: received Fri 2026-12-11, Laptop, 4 days -> Sat 12, (Sun 13 skipped),
Mon 14, Tue 15, Wed 16 -> **2026-12-16**.

**d) Work queue (priority queue with a heap).**
`score = priority_weight x 10 + days_waiting` (Low=1, Normal=2, Urgent=3).
`heapq` always pops the smallest item, so we push `-score`. The highest
score comes out first. Ties: the smaller job_id (older job) first.
Example: Urgent job waiting 1 day = 31; Normal waiting 2 days = 22;
Low waiting 10 days = 20. An old low-priority job will slowly rise to the
top, so it never waits forever (this is called "ageing").

### 2.6 `ersms/data_io.py`: CSV import with data cleaning
`read_and_clean_jobs` reads the file with `csv.DictReader` and, for every row:
1. trims spaces; empty cell = missing value,
2. standardises: names Title Case, devices through aliases, phones normalised,
   dates converted to `YYYY-MM-DD`,
3. **fills missing optional values** with defaults (brand "Unknown",
   priority "Normal", hours 0 ...) and counts them,
4. **rejects** rows that break a rule, keeping the line number and reason,
5. **drops duplicates** using a `set` of job_refs already seen.

The sample file has 95 rows: 86 imported, 9 rejected (bad phone, future date,
delivered before received, negative hours, unknown device, missing issue,
discount 50 %, 31 February, duplicate). Rejected rows are written to
`output/rejected_rows.csv`.

`export_jobs` writes all jobs to a CSV file that can be imported again as a
backup. The totals stay the same, but a job's parts come back as one line, and
e-mails and the status history are not in the file.

### 2.7 `ersms/services.py`: complete operations
Joins everything together. Examples:
* `register_job`: checks the customer exists -> `assign_technician` ->
  `estimate_completion` -> `database.add_job`.
* `change_status`: checks the workflow; on **Ready/Delivered** it calculates
  the bill and stores `total_amount`; Delivered also stores the date; every
  change is written to `status_history` (audit trail).
* `add_part_to_job` refuses changes once a job is Ready/Delivered/Cancelled,
  so a final bill cannot be altered.
* `import_jobs_from_csv`: cleaning + saving + refusing job_refs already in
  the database (importing the same file twice adds nothing). An **unfinished** job
  whose technician does not exist or lacks the skill gets a new technician
  automatically; a finished job keeps the technician who did it.
* `save_invoice`: if a rate in `config.py` was changed after a job was
  finished, the invoice also shows the amount already billed.

### 2.8 `ersms/analytics.py`: statistics and charts
* **Count matrix** `status_matrix[device, status]` (6x6 NumPy array).
  Row sums = jobs per device, column sums = jobs per status.
* **Turnaround** (days from received to delivered) as a NumPy array:
  mean, median, standard deviation, min, max, 90th percentile, % within the
  7-day target.
* **Revenue per device**: sum of `total_amount` of delivered jobs.
* **Linear regression**: `np.polyfit(x, counts, 1)` fits `y = slope·x + c`
  through jobs-per-month (least squares). The last month is still running,
  so it is left out of the fit, and the line predicts what it should reach.
* `interpret()` turns the numbers into sentences (the "interpretation of
  results" requirement).
* `make_charts()` saves 4 PNG charts: revenue bar chart, status bar chart,
  turnaround histogram with mean and target lines, monthly line chart with
  the trend.

Standard deviation here is the **population** formula (`np.std` default):
for 2, 4, 6 days the mean is 4 and std = sqrt(((-2)²+0²+2²)/3) = **1.633**.

### 2.9 `ersms/display.py`: console tables
`print_table` finds the widest value in each column (nested loops), then pads
every cell with `ljust`.

### 2.10 `main.py`: the menu
* `ask(prompt, validator, default)` is the heart of input handling: it loops
  until the validator accepts the input, prints the error message otherwise,
  and raises `Cancelled` when the user types `q`.
* `MENU` is a **list of (title, function) pairs**; choosing 5 calls
  `MENU[4][1](conn)`. Adding a menu option = one function + one line.
* `run_menu` catches `Cancelled` and `ValueError`, so a mistake never crashes
  the program. `KeyboardInterrupt`/`EOFError` (Ctrl+C) exit cleanly and the
  database is always closed (`finally`).
* `--demo` runs the whole story automatically (good for screenshots).

### 2.11 `gui.py`: the graphical window (Tkinter)
The window is a **second front end** on the same modules. It has no business
rules of its own: the buttons call `services`, `validation` and `analytics`
exactly as `main.py` does. So a rule (for example "no discount above 30 %")
is written once and works in both interfaces.

How it is built:
* `App(tk.Tk)` is the main window: header, a `ttk.Notebook` with 5 tabs, a
  status bar and a File/Help menu. It opens the database once and closes it
  when the window closes.
* Each tab is a class (`DashboardTab`, `JobsTab`, `CustomersTab`, `QueueTab`,
  `DataTab`) with a `refresh()` method that reloads its data. Switching tabs
  fires `<<NotebookTabChanged>>`, which calls `refresh()` on the visible tab.
  After any change, `App.data_changed()` updates the status bar and refreshes.
* Tables are `ttk.Treeview` widgets made by `make_tree()` and filled by
  `fill_tree()`. Each job row's id is its `job_id`, so `selected_job()` can
  find the job the user clicked. Row colours come from **tags** (one per status).
* `FormDialog` is **one reusable pop-up form**. It is given a list of fields
  (entry, drop-down or tick box) and a `save` function. If `save` raises
  `ValueError`, the message box shows the error and the form stays open,
  so the user can correct the input. New job, add part, labour/discount and
  update status all use it. The status drop-down offers only the next
  allowed steps (`config.STATUS_FLOW`), so the workflow is enforced twice.
* **Event-driven programming**: the program does not run top to bottom. It
  waits in `mainloop()` and runs a function when an event happens: a button
  click (`command=`), a key press (`<KeyRelease>` gives live search), a
  double-click (`<Double-1>`), or a tab change.
* Charts: `analytics.py` has one `draw_*` function per chart. The PNG files
  and the dashboard use the same functions: the dashboard draws them on a
  Matplotlib `Figure` inside the window (`FigureCanvasTkAgg`).
* `report_callback_exception` catches any unexpected error from a button
  and shows it in a message box instead of losing it.

Viva tip: open `gui.py`, find `JobsTab.add_part`, and show how its `save()`
calls `validation` and then `services.add_part_to_job`. That is the pattern
for every form.

---

## 3. Mandatory technical requirements: where each one is

| Requirement | Where to point in the code |
|-------------|----------------------------|
| Variables, data types, operators | `config.py`; arithmetic in `billing.calculate_bill` |
| Conditions and loops | `scheduler.assign_technician`, `add_working_days`, `validation.parse_date` |
| Functions and modular organisation | 9 modules in `ersms/`, one task each |
| Arrays / matrices / data structures | NumPy arrays and the 6x6 matrix in `analytics.py`; list, dict, tuple, set; heap in `scheduler.priority_queue` |
| Input collection and validation | `main.ask` + `validation.py` |
| File reading/writing | CSV in `data_io.py` and `database.load_technicians`; invoice `.txt`; charts `.png`; SQL script |
| Data cleaning and preprocessing | `data_io.clean_job_row` (7 steps) |
| Numerical / statistical operations | billing (dot product), mean/median/std/percentile, regression |
| Algorithms | state machine, greedy assignment, heap priority queue, working-day calendar |
| Error handling | `ValueError` everywhere with messages; `try/except` in `main.run_menu`; IntegrityError -> message |
| Tables, charts | `display.print_table`, Treeview tables in `gui.py`, 4 charts (PNG and live in the window), invoice |
| User interface | Tkinter window (`gui.py`) and text menu (`main.py`) |
| Interpretation of results | `analytics.interpret` |
| Comments / reusable code | docstrings in every function; `services` reused by menu and import |
| Testing (normal/invalid/boundary) | `tests/test_ersms.py` (24) + `tests/test_fixes.py` (6) and `tests/make_test_plan.py` (20) |
| Reproducible execution | `requirements.txt`, README, fixed random seed, `--demo` |

---

## 4. Database design (for your Data and Storage Design document)

**Tables and keys**

| Table | Primary key | Foreign keys | Purpose |
|-------|-------------|--------------|---------|
| customers | customer_id | — | phone is UNIQUE (10 digits) |
| technicians | technician_id | — | skills stored as "Mobile,Tablet" |
| repair_jobs | job_id | customer_id -> customers, technician_id -> technicians | job_ref UNIQUE |
| job_parts | part_line_id | job_id -> repair_jobs (ON DELETE CASCADE) | many parts per job |
| status_history | history_id | job_id -> repair_jobs | audit trail of status changes |

**Relationships (for the ER diagram):** one customer has many jobs (1:N);
one technician handles many jobs (1:N, optional, since a job can be
unassigned); one job has many parts (1:N); one job has many status-history
rows (1:N).

**Main fields of repair_jobs:** device_type (one of 6), priority
(Low/Normal/Urgent, default Normal), under_warranty (0/1), status (6 values,
CHECK constraint), received/expected/delivered dates (text YYYY-MM-DD),
labour_hours (>= 0, at most 40), discount_percent (0-30 in the program),
total_amount (Rs., filled at Ready).

**CSV input format** (`sample_jobs.csv`): job_ref, customer_name, phone,
device_type, brand, model, issue, priority, under_warranty, received_date,
status, delivered_date, labour_hours, parts_cost, discount_percent,
technician_id. Units: money in rupees, time in hours, dates as calendar days.

**Missing values:** brand -> "Unknown", priority -> "Normal",
status -> "Received", warranty -> no, labour_hours/parts_cost/discount -> 0.
Missing name/phone/device/issue/received_date -> row rejected.

**Data source:** synthetic records made by `data/generate_sample_data.py`
with a fixed seed (2026), so the file is the same every time. Say this
honestly: no public dataset exists for a local repair shop.

---

## 5. Functional requirements (for your SRS)

The numbers are the same as in the SRS:
FR-01 add customer · FR-02 search customers · FR-03 register job with
validation · FR-04 automatic technician assignment · FR-05 ready-date
estimate · FR-06 workflow-controlled status updates with history · FR-07 parts,
labour, discount entry · FR-08 bill and invoice with GST · FR-09 workload and
work queue by priority score · FR-10 CSV import with cleaning and a rejection
report · FR-11 CSV export · FR-12 statistics and findings · FR-13 four charts ·
FR-14 graphical window and text menu · FR-15 error handling.
All 15 are implemented and run in the demo (well above the 50 % rule).
There is no login, which the rules exclude from counting anyway.

**Limitations to mention honestly:** single user (no login, no network);
one shop; parts stock is not tracked; Sunday is the only holiday; currency
rounding to 2 decimals; sample data is synthetic.

**Future scope:** staff login with roles, parts inventory with low-stock
alerts, SMS/WhatsApp when a job is Ready, payment records, a web or mobile
version for several branches, seasonal forecasting.

---

## 6. Viva practice

Be ready to do these live:

1. **Change a parameter:** edit `GST_RATE` to `0.12`, run `py main.py --demo`,
   and show that the grand total changes from 8305.26. Then change it back.
   (In the window: change it, reopen `py gui.py`, open the invoice of an open
   job. A finished job also shows the amount already billed, and the revenue
   stays the same.)
2. **Enter invalid input:** in the window, **+ New job** with phone `12345`
   (or menu option 3) and show the message.
3. **Break the workflow:** in the text menu, option 6 on a Received job,
   type `Delivered` and show the refusal. In the window, point out that the
   drop-down only offers the allowed next steps.
4. **Add your own CSV row:** add a line to a copy of `sample_jobs.csv`
   with "tv" as the device and `01/12/2026` as the date, import it (option 10),
   and show that it was cleaned.
5. **Run the tests:** `py -m unittest -v`.

Likely questions:
* *Why SQLite and not a CSV for storage?* Keys, constraints, joins and safe
  updates; it is still a single file and needs no server.
* *Why NumPy?* Vector maths (dot product), matrix counting, and built-in
  statistics and regression.
* *What happens if two technicians are equally free?* The experience
  tie-break, then the lower id (see 2.5 b).
* *Why use a heap instead of sorting?* Both work. A heap is the standard
  priority-queue structure: O(log n) to insert or remove the top item.
* *How do you stop the bill changing after delivery?* `_require_editable` in
  `services.py`.
* *What is the time complexity of assignment?* O(n) over technicians.
* *How is the trend forecast calculated?* Least squares, `np.polyfit(..., 1)`.

---

## 7. Deliverables checklist

| # | Deliverable | Status |
|---|-------------|--------|
| 3 | Flowchart `.png` | `docs/flowchart.png` |
| 4 | Module diagram `.png` | `docs/module_diagram.png` |
| 6 | Sample data, SQL script | `data/sample_jobs.csv`, `data/technicians.csv`, `data/schema.sql` |
| 7 | Source code | `main.py`, `ersms/`, `tests/` |
| 8 | Versions/dependencies | `requirements.txt`, README section 1 |
| 9 | Runnable package | this folder |
| 10 | Outputs | `output/` (charts, invoice, CSVs); GUI screenshots in `docs/screenshots/`; take your own console screenshots too |
| 11 | Setup instructions | `README.md` |
| 13 | Test plan `.xlsx` | `docs/Test_Plan.xlsx` (20 cases, actual results) |
| 1, 2, 5, 14, 15 | SRS, pseudocode, data design, report, slides (PDFs) | **you write these** (see below) |
| 12 | GitHub link `.txt` | create the repository, put the link in `ERSMS.txt` |
| — | ER diagram (database project) | draw from section 4 (draw.io or similar) |

**Important:** your instructions say every PDF is checked for AI-generated
content and must score below 10 %. Write the SRS, algorithm document, data
design, report and presentation **in your own words**, using this guide and
the code as your source of facts. Do not paste this guide into them.
