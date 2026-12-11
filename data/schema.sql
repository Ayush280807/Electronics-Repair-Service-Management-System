-- ===========================================================
-- Electronics Repair Service Management System (ERSMS)
-- SQLite database schema
-- ===========================================================

PRAGMA foreign_keys = ON;

-- One row per customer. Phone number identifies the customer.
CREATE TABLE IF NOT EXISTS customers (
    customer_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    phone         TEXT    NOT NULL UNIQUE CHECK (length(phone) = 10),
    email         TEXT,
    created_on    TEXT    NOT NULL                  -- YYYY-MM-DD
);

-- Repair technicians and the device types they can repair.
CREATE TABLE IF NOT EXISTS technicians (
    technician_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    skills           TEXT    NOT NULL,              -- e.g. "Mobile,Tablet"
    experience_years INTEGER NOT NULL CHECK (experience_years >= 0),
    active           INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

-- One row per device brought in for repair.
CREATE TABLE IF NOT EXISTS repair_jobs (
    job_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    job_ref          TEXT    UNIQUE,                -- e.g. JOB0001 (set just after insert)
    customer_id      INTEGER NOT NULL REFERENCES customers(customer_id),
    technician_id    INTEGER REFERENCES technicians(technician_id),
    device_type      TEXT    NOT NULL,
    brand            TEXT    NOT NULL,
    model            TEXT,
    issue            TEXT    NOT NULL,
    priority         TEXT    NOT NULL DEFAULT 'Normal'
                     CHECK (priority IN ('Low', 'Normal', 'Urgent')),
    under_warranty   INTEGER NOT NULL DEFAULT 0 CHECK (under_warranty IN (0, 1)),
    status           TEXT    NOT NULL DEFAULT 'Received'
                     CHECK (status IN ('Received', 'Diagnosing', 'Repairing',
                                       'Ready', 'Delivered', 'Cancelled')),
    received_date    TEXT    NOT NULL,
    expected_date    TEXT,
    delivered_date   TEXT,
    labour_hours     REAL    NOT NULL DEFAULT 0 CHECK (labour_hours >= 0),
    discount_percent REAL    NOT NULL DEFAULT 0
                     CHECK (discount_percent BETWEEN 0 AND 100),
    total_amount     REAL                           -- filled when job is Ready
);

-- Spare parts used in a job (one job can use many parts).
CREATE TABLE IF NOT EXISTS job_parts (
    part_line_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id        INTEGER NOT NULL REFERENCES repair_jobs(job_id) ON DELETE CASCADE,
    part_name     TEXT    NOT NULL,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_price    REAL    NOT NULL CHECK (unit_price >= 0)
);

-- Every status change is recorded here (audit trail).
CREATE TABLE IF NOT EXISTS status_history (
    history_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      INTEGER NOT NULL REFERENCES repair_jobs(job_id) ON DELETE CASCADE,
    old_status  TEXT,
    new_status  TEXT    NOT NULL,
    changed_on  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status   ON repair_jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_customer ON repair_jobs(customer_id);
