"""
config.py - All program parameters in one place.

Every rate, limit and file path used by the program is defined here.
To demonstrate "change a parameter -> output changes" during the viva,
edit a value below (for example GST_RATE or LABOUR_RATE) and run again.
"""

import os

# ---------------------------------------------------------------------------
# File locations (built from this file's location, so the project runs from
# any folder on any computer)
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

DB_PATH = os.path.join(DATA_DIR, "ersms.db")              # SQLite database file
SCHEMA_PATH = os.path.join(DATA_DIR, "schema.sql")        # table definitions
TECHNICIANS_CSV = os.path.join(DATA_DIR, "technicians.csv")
SAMPLE_JOBS_CSV = os.path.join(DATA_DIR, "sample_jobs.csv")

DATE_FORMAT = "%Y-%m-%d"          # dates are stored as text: 2026-12-11

# ---------------------------------------------------------------------------
# Devices and pricing
# ---------------------------------------------------------------------------
DEVICE_TYPES = ("Mobile", "Laptop", "Tablet", "Television", "Desktop", "Printer")

# Other spellings found in messy input data -> the standard device name
DEVICE_ALIASES = {
    "phone": "Mobile", "smartphone": "Mobile", "mobile phone": "Mobile",
    "cell": "Mobile", "notebook": "Laptop", "tv": "Television",
    "led tv": "Television", "pc": "Desktop", "computer": "Desktop",
    "ipad": "Tablet", "tab": "Tablet",
}

# Labour charge in rupees per hour for each device type
LABOUR_RATE = {
    "Mobile": 300.0, "Laptop": 450.0, "Tablet": 350.0,
    "Television": 400.0, "Desktop": 400.0, "Printer": 250.0,
}

# Typical number of working days needed to repair each device type
BASE_REPAIR_DAYS = {
    "Mobile": 2, "Laptop": 4, "Tablet": 3,
    "Television": 5, "Desktop": 3, "Printer": 3,
}

DIAGNOSIS_FEE = 199.0             # fixed inspection fee added to every bill
GST_RATE = 0.18                   # 18 % GST on the taxable amount
MAX_DISCOUNT_PERCENT = 30.0       # shop never gives more than 30 % discount

# ---------------------------------------------------------------------------
# Priority handling
# ---------------------------------------------------------------------------
PRIORITIES = ("Low", "Normal", "Urgent")
PRIORITY_SURCHARGE = {"Low": 0.0, "Normal": 0.0, "Urgent": 0.20}  # +20 % for urgent
PRIORITY_WEIGHT = {"Low": 1, "Normal": 2, "Urgent": 3}            # used in queue score
WAIT_DAY_POINTS = 1               # each waiting day adds 1 point to the queue score
PRIORITY_POINTS = 10              # each priority level is worth 10 points

# ---------------------------------------------------------------------------
# Job status workflow: status -> statuses it is allowed to move to next
# ---------------------------------------------------------------------------
STATUS_FLOW = {
    "Received":   ("Diagnosing", "Cancelled"),
    "Diagnosing": ("Repairing", "Cancelled"),
    "Repairing":  ("Ready", "Cancelled"),
    "Ready":      ("Delivered",),
    "Delivered":  (),
    "Cancelled":  (),
}
STATUSES = tuple(STATUS_FLOW.keys())
OPEN_STATUSES = ("Received", "Diagnosing", "Repairing", "Ready")
CLOSED_STATUSES = ("Delivered", "Cancelled")

# ---------------------------------------------------------------------------
# Limits used by input validation
# ---------------------------------------------------------------------------
MAX_JOBS_PER_TECHNICIAN = 5       # a technician never holds more open jobs
MAX_LABOUR_HOURS = 40.0
MAX_PART_QUANTITY = 20
MAX_UNIT_PRICE = 100000.0
SLA_DAYS = 7                      # jobs taking longer than this are "late"
