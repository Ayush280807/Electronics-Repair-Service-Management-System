"""
database.py - Storing and reading data in the SQLite database.

This module only talks to the database (SQL). It does not decide business
rules; those live in billing.py, scheduler.py and services.py.
Every function receives an open connection 'conn', so tests can use a
temporary database instead of the real one.
"""

import csv
import os
import sqlite3
from datetime import date

from ersms import config


# ---------------------------------------------------------------------------
# Connection and setup
# ---------------------------------------------------------------------------
def get_connection(db_path=config.DB_PATH):
    """Open the database. Rows behave like dictionaries: row["name"]."""
    folder = os.path.dirname(db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")      # enforce REFERENCES rules
    return conn


def init_db(conn, schema_path=config.SCHEMA_PATH):
    """Create all tables by running the SQL script (safe to run again)."""
    with open(schema_path, encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()


def reset_db(conn):
    """Delete every table and create them again (empty)."""
    for table in ("status_history", "job_parts", "repair_jobs",
                  "technicians", "customers"):
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.commit()
    init_db(conn)


def load_technicians(conn, csv_path=config.TECHNICIANS_CSV):
    """Read technicians from a CSV file, only if the table is empty."""
    count = conn.execute("SELECT COUNT(*) FROM technicians").fetchone()[0]
    if count > 0:
        return 0
    added = 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            skills = ",".join(s.strip() for s in row["skills"].split(";"))
            conn.execute(
                "INSERT INTO technicians (name, skills, experience_years) "
                "VALUES (?, ?, ?)",
                (row["name"].strip(), skills, int(row["experience_years"])))
            added += 1
    conn.commit()
    return added


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
def add_customer(conn, name, phone, email=None, created_on=None):
    """Insert a customer and return the new customer_id.
    Raises ValueError if the phone number is already registered."""
    created_on = created_on or date.today().strftime(config.DATE_FORMAT)
    try:
        cur = conn.execute(
            "INSERT INTO customers (name, phone, email, created_on) "
            "VALUES (?, ?, ?, ?)", (name, phone, email, created_on))
    except sqlite3.IntegrityError:
        conn.rollback()                 # end the failed transaction (releases the lock)
        raise ValueError(f"A customer with phone {phone} already exists.") from None
    conn.commit()
    return cur.lastrowid


def get_customer_by_phone(conn, phone):
    return conn.execute("SELECT * FROM customers WHERE phone = ?",
                        (phone,)).fetchone()


def get_customer(conn, customer_id):
    return conn.execute("SELECT * FROM customers WHERE customer_id = ?",
                        (customer_id,)).fetchone()


def search_customers(conn, term=""):
    """Customers whose name or phone contains 'term' (empty = all)."""
    like = f"%{term}%"
    return conn.execute(
        "SELECT c.*, COUNT(j.job_id) AS jobs FROM customers c "
        "LEFT JOIN repair_jobs j ON j.customer_id = c.customer_id "
        "WHERE c.name LIKE ? OR c.phone LIKE ? "
        "GROUP BY c.customer_id ORDER BY c.name", (like, like)).fetchall()


# ---------------------------------------------------------------------------
# Technicians
# ---------------------------------------------------------------------------
def list_technicians(conn, active_only=True):
    sql = "SELECT * FROM technicians"
    if active_only:
        sql += " WHERE active = 1"
    return conn.execute(sql + " ORDER BY technician_id").fetchall()


def open_job_counts(conn):
    """Dictionary {technician_id: number of open jobs}."""
    placeholders = ",".join("?" for _ in config.OPEN_STATUSES)
    rows = conn.execute(
        f"SELECT technician_id, COUNT(*) AS n FROM repair_jobs "
        f"WHERE technician_id IS NOT NULL AND status IN ({placeholders}) "
        f"GROUP BY technician_id", config.OPEN_STATUSES).fetchall()
    return {row["technician_id"]: row["n"] for row in rows}


# ---------------------------------------------------------------------------
# Repair jobs
# ---------------------------------------------------------------------------
def _free_job_ref(conn, number):
    """JOB + 4-digit number. If an imported job already uses that reference,
    the next free number is taken."""
    while conn.execute("SELECT 1 FROM repair_jobs WHERE job_ref = ?",
                       (f"JOB{number:04d}",)).fetchone():
        number += 1
    return f"JOB{number:04d}"


def add_job(conn, job):
    """Insert a job (a dictionary) and return its job_id.
    If job_ref is not given, it becomes JOB + 4-digit id, e.g. JOB0012
    (or the next free number)."""
    columns = ("job_ref", "customer_id", "technician_id", "device_type",
               "brand", "model", "issue", "priority", "under_warranty",
               "status", "received_date", "expected_date", "delivered_date",
               "labour_hours", "discount_percent", "total_amount")
    values = [job.get(col) for col in columns]     # missing keys become None
    values[8] = 1 if job.get("under_warranty") else 0
    values[9] = job.get("status") or "Received"
    values[13] = job.get("labour_hours") or 0
    values[14] = job.get("discount_percent") or 0
    try:
        cur = conn.execute(
            f"INSERT INTO repair_jobs ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' for _ in columns)})", values)
        job_id = cur.lastrowid
        if not job.get("job_ref"):
            conn.execute("UPDATE repair_jobs SET job_ref = ? WHERE job_id = ?",
                         (_free_job_ref(conn, job_id), job_id))
        conn.execute("INSERT INTO status_history (job_id, old_status, new_status, "
                     "changed_on) VALUES (?, NULL, ?, ?)",
                     (job_id, values[9], job["received_date"]))
    except sqlite3.IntegrityError as err:
        conn.rollback()                 # end the failed transaction (releases the lock)
        raise ValueError(f"Job could not be saved: {err}") from None
    conn.commit()
    return job_id


JOB_SELECT = (
    "SELECT j.*, c.name AS customer_name, c.phone AS customer_phone, "
    "t.name AS technician_name FROM repair_jobs j "
    "JOIN customers c ON c.customer_id = j.customer_id "
    "LEFT JOIN technicians t ON t.technician_id = j.technician_id ")


def get_job(conn, job_id):
    return conn.execute(JOB_SELECT + "WHERE j.job_id = ?", (job_id,)).fetchone()


def find_job(conn, key):
    """Find a job by number (12) or reference (JOB0012)."""
    key = str(key).strip().upper()
    if key.isdigit():
        return get_job(conn, int(key))
    return conn.execute(JOB_SELECT + "WHERE UPPER(j.job_ref) = ?",
                        (key,)).fetchone()


def list_jobs(conn, status=None, phone=None):
    """All jobs, or only those with a given status and/or customer phone."""
    sql, params = JOB_SELECT + "WHERE 1 = 1 ", []
    if status:
        sql += "AND j.status = ? "
        params.append(status)
    if phone:
        sql += "AND c.phone = ? "
        params.append(phone)
    return conn.execute(sql + "ORDER BY j.job_id", params).fetchall()


def update_job_fields(conn, job_id, **fields):
    """Change some columns of a job, e.g. update_job_fields(conn, 3, labour_hours=2)."""
    if not fields:
        return
    assignments = ", ".join(f"{name} = ?" for name in fields)
    conn.execute(f"UPDATE repair_jobs SET {assignments} WHERE job_id = ?",
                 list(fields.values()) + [job_id])
    conn.commit()


def record_status_change(conn, job_id, old_status, new_status, changed_on):
    conn.execute("INSERT INTO status_history (job_id, old_status, new_status, "
                 "changed_on) VALUES (?, ?, ?, ?)",
                 (job_id, old_status, new_status, changed_on))
    conn.commit()


def get_status_history(conn, job_id):
    return conn.execute("SELECT * FROM status_history WHERE job_id = ? "
                        "ORDER BY history_id", (job_id,)).fetchall()


# ---------------------------------------------------------------------------
# Parts used in a job
# ---------------------------------------------------------------------------
def add_part(conn, job_id, part_name, quantity, unit_price):
    conn.execute("INSERT INTO job_parts (job_id, part_name, quantity, unit_price) "
                 "VALUES (?, ?, ?, ?)", (job_id, part_name, quantity, unit_price))
    conn.commit()


def get_parts(conn, job_id):
    return conn.execute("SELECT * FROM job_parts WHERE job_id = ? "
                        "ORDER BY part_line_id", (job_id,)).fetchall()


def all_parts_totals(conn):
    """Dictionary {job_id: total parts cost} for every job."""
    rows = conn.execute("SELECT job_id, SUM(quantity * unit_price) AS cost "
                        "FROM job_parts GROUP BY job_id").fetchall()
    return {row["job_id"]: row["cost"] for row in rows}
