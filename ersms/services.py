"""
services.py - The main operations of the repair shop.

Each function here does one complete task (for example "register a job")
by combining validation, the algorithms in scheduler.py and billing.py,
and storage in database.py. main.py (the menu) and the CSV import both
call these functions, so the rules are written only once.
"""

import os
from datetime import date

from ersms import billing, config, data_io, database, scheduler


def today_text(today=None):
    return (today or date.today()).strftime(config.DATE_FORMAT)


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
def get_or_create_customer(conn, name, phone, email=None, today=None):
    """Return the id of the customer with this phone, adding them if new."""
    existing = database.get_customer_by_phone(conn, phone)
    if existing:
        return existing["customer_id"]
    return database.add_customer(conn, name, phone, email, today_text(today))


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
def register_job(conn, customer_id, device_type, brand, model, issue,
                 priority="Normal", under_warranty=False, received_date=None,
                 status="Received", technician_id=None, today=None, job_ref=None):
    """Create a repair job: assign a technician, estimate the ready date,
    save it. Returns (job_id, technician_row_or_None, expected_date)."""
    if database.get_customer(conn, customer_id) is None:
        raise ValueError(f"Customer {customer_id} does not exist.")
    received_date = received_date or today_text(today)

    technician = None
    if technician_id is not None:
        technicians = {t["technician_id"]: t for t in database.list_technicians(conn)}
        technician = technicians.get(technician_id)
    if technician is None:                        # automatic assignment
        technician = scheduler.assign_technician(
            device_type, database.list_technicians(conn),
            database.open_job_counts(conn))

    expected = scheduler.estimate_completion(received_date, device_type, priority)
    job_id = database.add_job(conn, {
        "job_ref": job_ref, "customer_id": customer_id,
        "technician_id": technician["technician_id"] if technician else None,
        "device_type": device_type, "brand": brand, "model": model,
        "issue": issue, "priority": priority, "under_warranty": under_warranty,
        "status": status, "received_date": received_date,
        "expected_date": expected,
    })
    return job_id, technician, expected


def bill_for_job(conn, job_id):
    """Read a job and its parts, and calculate the bill.
    Returns (job, parts, bill)."""
    job = database.get_job(conn, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} not found.")
    parts = database.get_parts(conn, job_id)
    bill = billing.calculate_bill(
        job["device_type"], job["labour_hours"],
        [p["quantity"] for p in parts], [p["unit_price"] for p in parts],
        job["priority"], bool(job["under_warranty"]), job["discount_percent"])
    return job, parts, bill


def change_status(conn, job_id, new_status, today=None):
    """Move a job to a new status if the workflow allows it.
    Ready / Delivered also store the final bill amount."""
    job = database.get_job(conn, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} not found.")
    current = job["status"]
    if not scheduler.can_change_status(current, new_status):
        allowed = ", ".join(config.STATUS_FLOW[current]) or "none (job is closed)"
        raise ValueError(f"Cannot change {current} -> {new_status}. "
                         f"Allowed next status: {allowed}.")
    when = today_text(today)
    fields = {"status": new_status}
    if new_status in ("Ready", "Delivered"):
        _, _, bill = bill_for_job(conn, job_id)
        fields["total_amount"] = bill["grand_total"]
    if new_status == "Delivered":
        fields["delivered_date"] = when
    database.update_job_fields(conn, job_id, **fields)
    database.record_status_change(conn, job_id, current, new_status, when)
    return fields


def _require_editable(conn, job_id):
    job = database.get_job(conn, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} not found.")
    if job["status"] in config.CLOSED_STATUSES or job["status"] == "Ready":
        raise ValueError(f"Job is {job['status']}; its bill can no longer be changed.")
    return job


def add_part_to_job(conn, job_id, part_name, quantity, unit_price):
    _require_editable(conn, job_id)
    database.add_part(conn, job_id, part_name, quantity, unit_price)


def set_labour_and_discount(conn, job_id, labour_hours=None, discount_percent=None):
    _require_editable(conn, job_id)
    fields = {}
    if labour_hours is not None:
        fields["labour_hours"] = labour_hours
    if discount_percent is not None:
        fields["discount_percent"] = discount_percent
    database.update_job_fields(conn, job_id, **fields)


def save_invoice(conn, job_id, folder=config.OUTPUT_DIR):
    """Write the invoice to output/invoice_JOBxxxx.txt. Returns (path, lines)."""
    job, parts, bill = bill_for_job(conn, job_id)
    lines = billing.invoice_text(job, parts, bill)
    billed = job["total_amount"]
    if (job["status"] in ("Ready", "Delivered") and billed is not None
            and abs(billed - bill["grand_total"]) >= 0.01):
        # A rate in config.py was changed after this job was finished
        lines += [f"{'AMOUNT ALREADY BILLED (Rs.)':>46}{billed:>14.2f}",
                  "Note: rates have changed since this job was finished.",
                  "The lines above use today's rates. The amount already",
                  "billed is the one counted in the revenue.",
                  "=" * 60]
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"invoice_{job['job_ref']}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path, lines


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------
def import_jobs_from_csv(conn, csv_path, today=None, rejected_path=None):
    """Clean the CSV file and store every valid row as a job.
    Returns a summary dictionary for the cleaning report."""
    today = today or date.today()
    clean_rows, rejected, filled = data_io.read_and_clean_jobs(csv_path, today)

    rows_read = len(clean_rows) + len(rejected)

    skills = {t["technician_id"]: [s.strip() for s in t["skills"].split(",")]
              for t in database.list_technicians(conn, active_only=False)}

    imported = 0
    for row in clean_rows:
        if row["job_ref"] and database.find_job(conn, row["job_ref"]):
            rejected.append((row["line"], row["job_ref"],
                             "job_ref already exists in the database"))
            continue
        customer_id = get_or_create_customer(
            conn, row["customer_name"], row["phone"], None,
            today=data_io.to_date(row["received_date"]))
        # A finished job keeps the technician who really did it. Unfinished work
        # needs one who exists and can repair the device; otherwise
        # register_job() chooses one, and the change is counted in the report.
        tech_id = row["technician_id"]
        if tech_id is not None and (tech_id not in skills or (
                row["status"] in ("Received", "Diagnosing", "Repairing")
                and row["device_type"] not in skills[tech_id])):
            row["technician_id"] = None
            key = "technician_id (unknown or without the skill)"
            filled[key] = filled.get(key, 0) + 1
        job_id, _, _ = register_job(
            conn, customer_id, row["device_type"], row["brand"], row["model"],
            row["issue"], row["priority"], row["under_warranty"],
            row["received_date"], row["status"], row["technician_id"],
            today, job_ref=row["job_ref"])
        if row["parts_cost"] > 0:
            database.add_part(conn, job_id, "Spare parts (imported)", 1,
                              row["parts_cost"])
        database.update_job_fields(conn, job_id,
                                   labour_hours=row["labour_hours"],
                                   discount_percent=row["discount_percent"])
        if row["status"] in ("Ready", "Delivered"):     # finished jobs get a bill
            _, _, bill = bill_for_job(conn, job_id)
            database.update_job_fields(conn, job_id, total_amount=bill["grand_total"],
                                       delivered_date=row["delivered_date"])
        imported += 1

    if rejected_path:
        data_io.write_rejected(rejected, rejected_path)
    return {"read": rows_read, "imported": imported,
            "rejected": rejected, "filled": filled}
