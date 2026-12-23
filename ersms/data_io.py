"""
data_io.py - Reading and cleaning CSV files, and exporting data.

Data cleaning steps applied to every row of an imported jobs file
-----------------------------------------------------------------
1. Trim spaces from every cell; an empty cell is treated as missing.
2. Standardise text: names in Title Case, job_ref in UPPER CASE,
   device spellings such as "tv" or "phone" mapped to standard names.
3. Normalise phone numbers (+91 / leading 0 / spaces removed).
4. Accept several date formats and convert all to YYYY-MM-DD.
5. Fill missing optional values with defaults (and count how many).
6. Reject rows that break a rule (invalid phone, future date, delivered
   before received, negative hours ...), recording the reason.
7. Drop duplicate rows (same job_ref appearing twice in the file).
"""

import csv
import os
from datetime import datetime

from ersms import config, validation

JOB_COLUMNS = ("job_ref", "customer_name", "phone", "device_type", "brand",
               "model", "issue", "priority", "under_warranty", "received_date",
               "status", "delivered_date", "labour_hours", "parts_cost",
               "discount_percent", "technician_id")

# Default value used when an optional cell is empty
DEFAULTS = {"brand": "Unknown", "priority": "Normal", "status": "Received",
            "under_warranty": False, "labour_hours": 0.0, "parts_cost": 0.0,
            "discount_percent": 0.0}


def to_date(text):
    return datetime.strptime(text, config.DATE_FORMAT).date()


def clean_job_row(raw, today):
    """Clean one CSV row (a dict of strings).
    Returns (clean_dict, list_of_changes) where list_of_changes names every
    missing value that was filled and every value that was standardised.
    Raises ValueError if the row is invalid."""
    cell = {key: (raw.get(key) or "").strip() for key in JOB_COLUMNS}
    filled = []

    def value_or_default(key):
        if cell[key] == "":
            filled.append(key)
            return None
        return cell[key]

    row = {"job_ref": cell["job_ref"].upper() or None}
    row["customer_name"] = validation.validate_name(cell["customer_name"])
    row["phone"] = validation.validate_phone(cell["phone"])
    row["device_type"] = validation.validate_device_type(cell["device_type"])

    brand = value_or_default("brand")
    row["brand"] = brand.title() if brand else DEFAULTS["brand"]
    row["model"] = cell["model"] or None
    row["issue"] = validation.validate_text(cell["issue"], 3, 200, "Issue")

    priority = value_or_default("priority")
    row["priority"] = (validation.validate_choice(priority, config.PRIORITIES)
                       if priority else DEFAULTS["priority"])

    warranty = value_or_default("under_warranty")
    row["under_warranty"] = (validation.validate_yes_no(warranty)
                             if warranty else DEFAULTS["under_warranty"])

    if cell["received_date"] == "":
        raise ValueError("received_date is missing")
    row["received_date"] = validation.validate_date(cell["received_date"], today=today)

    status = value_or_default("status")
    row["status"] = (validation.validate_choice(status, config.STATUSES)
                     if status else DEFAULTS["status"])

    row["delivered_date"] = None
    if row["status"] == "Delivered":
        if cell["delivered_date"] == "":
            raise ValueError("Delivered job has no delivered_date")
        row["delivered_date"] = validation.validate_date(cell["delivered_date"],
                                                         today=today)
        if row["delivered_date"] < row["received_date"]:   # ISO text compares like dates
            raise ValueError("delivered_date is before received_date")

    hours = value_or_default("labour_hours")
    row["labour_hours"] = (validation.validate_number(hours, 0, config.MAX_LABOUR_HOURS,
                                                      "labour_hours")
                           if hours else DEFAULTS["labour_hours"])
    cost = value_or_default("parts_cost")
    row["parts_cost"] = (validation.validate_number(cost, 0, config.MAX_UNIT_PRICE,
                                                    "parts_cost")
                         if cost else DEFAULTS["parts_cost"])
    discount = value_or_default("discount_percent")
    row["discount_percent"] = (validation.validate_number(
        discount, 0, config.MAX_DISCOUNT_PERCENT, "discount_percent")
        if discount else DEFAULTS["discount_percent"])

    row["technician_id"] = (validation.validate_int(cell["technician_id"], 1, 9999,
                                                    "technician_id")
                            if cell["technician_id"] else None)

    # Note which values the cleaning step had to correct (for the report)
    for key in ("customer_name", "phone", "device_type", "received_date"):
        if row[key] != cell[key]:
            filled.append("standardised " + key)
    return row, filled


def read_and_clean_jobs(csv_path, today):
    """Read a jobs CSV file and clean it.
    Returns (clean_rows, rejected_rows, filled_counts) where
      rejected_rows = [(line_number, job_ref, reason), ...]
      filled_counts = {column: how many missing values were filled}"""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"File not found: {csv_path}")

    clean_rows, rejected = [], []
    filled_counts = {}
    seen_refs = set()
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        if "phone" not in header:          # files made by export_jobs()
            header = ["phone" if h == "customer_phone" else h for h in header]
        missing = [c for c in ("customer_name", "phone", "device_type", "issue",
                               "received_date") if c not in header]
        if missing:
            raise ValueError("CSV file is missing column(s): " + ", ".join(missing))
        reader.fieldnames = header
        for line_no, raw in enumerate(reader, start=2):   # line 1 is the header
            if not any((v or "").strip() for v in raw.values() if isinstance(v, str)):
                continue                                   # skip blank lines
            ref = (raw.get("job_ref") or "").strip().upper()
            if ref and ref in seen_refs:
                rejected.append((line_no, ref, "duplicate job_ref in file"))
                continue
            try:
                row, filled = clean_job_row(raw, today)
            except ValueError as err:
                rejected.append((line_no, ref, str(err)))
                continue
            if ref:
                seen_refs.add(ref)
            for column in filled:
                filled_counts[column] = filled_counts.get(column, 0) + 1
            row["line"] = line_no
            clean_rows.append(row)
    return clean_rows, rejected, filled_counts


def write_rejected(rejected, path):
    """Save rejected rows and their reasons so the user can correct them."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["line", "job_ref", "reason"])
        writer.writerows(rejected)


def export_jobs(jobs, path, parts_totals=None):
    """Write job rows (from database.list_jobs) to a CSV file.
    parts_totals = {job_id: parts cost} from database.all_parts_totals().
    The file can be imported again; each job's parts come back as one line."""
    parts_totals = parts_totals or {}
    columns = ("job_ref", "customer_name", "customer_phone", "device_type",
               "brand", "model", "issue", "priority", "status", "technician_name",
               "received_date", "expected_date", "delivered_date",
               "labour_hours", "total_amount",
               "under_warranty", "discount_percent", "technician_id")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(columns + ("parts_cost",))
        for job in jobs:
            writer.writerow([job[c] if job[c] is not None else "" for c in columns]
                            + [parts_totals.get(job["job_id"], 0)])
    return len(jobs)
