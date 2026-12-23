"""
make_test_plan.py - Runs the Software Test Plan and writes the results into
the course template:  docs/templates/Test_Plan_Template.xlsx
                  ->  docs/Test_Plan.xlsx
The template is not on GitHub. Without it, the existing docs/Test_Plan.xlsx
(same layout) is filled again.

Every "Actual Output" cell comes from really running the program code, so the
test plan always matches the current program. Each case is linked to a
functional requirement ID (FR-xx) of the SRS.

Run from the project folder:   python tests/make_test_plan.py
Needs:  pip install openpyxl
"""

import os
import sys
import tempfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import load_workbook                             # noqa: E402
from openpyxl.styles import Alignment, PatternFill             # noqa: E402

from ersms import (analytics, billing, config, database,       # noqa: E402
                   scheduler, services, validation)

TODAY = date(2026, 12, 11)
TEMPLATE = os.path.join(config.BASE_DIR, "docs", "templates", "Test_Plan_Template.xlsx")
OUT = os.path.join(config.BASE_DIR, "docs", "Test_Plan.xlsx")

PROJECT = {"title": "Electronics Repair Service Management System (ERSMS)",
           "student": "AYUSH SHAW", "roll": "12130825017", "group": "",
           "version": "Python 3.14.7 application, version 1.0",
           "course": "IT Workshop (Sci Lab/MATLAB/Python/R) (PCC CS(AIML)393)  |  "
                     "Academic Session: 2026\u20132027  |  Individual Project"}

def run(func):
    """Run a test function; return its result, or the error message."""
    try:
        return str(func())
    except Exception as err:                       # we WANT to see the error text
        return f"Error: {err}"


def bill_total(*args):
    return billing.calculate_bill(*args)["grand_total"]


def temp_db():
    folder = tempfile.mkdtemp()
    conn = database.get_connection(os.path.join(folder, "plan.db"))
    database.init_db(conn)
    database.load_technicians(conn)
    return conn


def lifecycle_case():
    conn = temp_db()
    cid = database.add_customer(conn, "Ravi Kumar", "9830011223")
    job_id, _, _ = services.register_job(conn, cid, "Mobile", "Xiaomi", None, "Cracked screen")
    services.add_part_to_job(conn, job_id, "Display", 1, 1500)
    services.set_labour_and_discount(conn, job_id, 1.5, 10)
    for status in ("Diagnosing", "Repairing", "Ready"):
        services.change_status(conn, job_id, status)
    total = database.get_job(conn, job_id)["total_amount"]
    conn.close()
    return total


def skip_status_case():
    conn = temp_db()
    cid = database.add_customer(conn, "Ravi Kumar", "9830011223")
    job_id, _, _ = services.register_job(conn, cid, "Mobile", "Xiaomi", None, "Cracked screen")
    try:
        return services.change_status(conn, job_id, "Delivered")
    finally:
        conn.close()


def duplicate_customer_case():
    conn = temp_db()
    database.add_customer(conn, "Ravi Kumar", "9830011223")
    try:
        return database.add_customer(conn, "Amit Paul", "9830011223")
    finally:
        conn.close()


def import_case():
    conn = temp_db()
    s = services.import_jobs_from_csv(conn, config.SAMPLE_JOBS_CSV, today=TODAY)
    conn.close()
    return f"read={s['read']}, imported={s['imported']}, rejected={len(s['rejected'])}"


def stats_case():
    jobs = [{"job_id": i, "device_type": "Mobile", "status": "Delivered",
             "received_date": r, "delivered_date": d, "total_amount": 1000.0,
             "technician_name": "A"}
            for i, (r, d) in enumerate([("2026-10-01", "2026-10-03"),
                                        ("2026-10-05", "2026-10-09"),
                                        ("2026-11-01", "2026-11-07")])]
    s = analytics.compute_statistics(jobs)
    return f"mean={s['tat_mean']:.4f}, median={s['tat_median']:.4f}, std={s['tat_std']:.4f}"


TECHS = [{"technician_id": 1, "name": "Rahul Das", "skills": "Mobile,Tablet", "experience_years": 6},
         {"technician_id": 4, "name": "Sneha Ghosh", "skills": "Mobile,Laptop", "experience_years": 3}]
QUEUE_JOBS = [
    {"job_id": 1, "status": "Received", "priority": "Low", "received_date": "2026-12-01"},
    {"job_id": 2, "status": "Received", "priority": "Urgent", "received_date": "2026-12-10"},
    {"job_id": 3, "status": "Delivered", "priority": "Urgent", "received_date": "2026-12-01"},
    {"job_id": 4, "status": "Repairing", "priority": "Normal", "received_date": "2026-12-09"},
]

# (SRS ID, Module, Description, Type, Input / preconditions, Steps,
#  Expected output, function, numerical tolerance or None)
AUTO = "Run python tests/make_test_plan.py, which calls "
CASES = [
    ("FR-01", "Validation", "Mobile number with +91 prefix and spaces is normalised",
     "Positive", "Mobile: '+91 98300 12345'",
     "1. Customers tab > enter the mobile number > Add customer. "
     "2. " + AUTO + "validation.validate_phone().",
     "9830012345", lambda: validation.validate_phone("+91 98300 12345"), None),
    ("FR-01", "Validation", "Mobile number with only 5 digits is rejected",
     "Negative", "Mobile: '12345'",
     "1. New job form > mobile '12345' > Save. 2. " + AUTO + "validate_phone().",
     "Error: Phone number must have 10 digits (got 5).",
     lambda: validation.validate_phone("12345"), None),
    ("FR-01", "Validation", "Shortest allowed customer name (2 characters)",
     "Boundary", "Name: 'al'",
     "1. Customers tab > name 'al' > Add customer. 2. " + AUTO + "validate_name().",
     "Al", lambda: validation.validate_name("al"), None),
    ("FR-01", "Validation", "Name one character above the limit (51 characters)",
     "Boundary", "Name: 'a' repeated 51 times",
     "1. Customers tab > 51-character name > Add customer. 2. " + AUTO + "validate_name().",
     "Error: Name must be 2 to 50 characters long.",
     lambda: validation.validate_name("a" * 51), None),
    ("FR-01", "Database", "Second customer with an already registered mobile is refused",
     "Negative", "Empty test database; customer 9830011223 added first",
     "1. Add customer 'Ravi Kumar', 9830011223. 2. Add 'Amit Paul' with the same "
     "number. 3. " + AUTO + "database.add_customer() twice.",
     "Error: A customer with phone 9830011223 already exists.",
     duplicate_customer_case, None),
    ("FR-03", "Validation", "Device alias 'tv' is mapped to the standard device type",
     "Positive", "Device type: '  tv '",
     "1. Text menu > option 3 > device 'tv'. 2. " + AUTO + "validate_device_type().",
     "Television", lambda: validation.validate_device_type("  tv "), None),
    ("FR-03", "Validation", "Unknown device type is rejected",
     "Negative", "Device type: 'Washing Machine'",
     "1. Text menu > option 3 > device 'Washing Machine'. 2. " + AUTO
     + "validate_device_type().",
     "Error: Choose one of: Mobile, Laptop, Tablet, Television, Desktop, Printer",
     lambda: validation.validate_device_type("Washing Machine"), None),
    ("FR-10", "Validation", "Date one day in the future is rejected (today = 11/12/2026)",
     "Boundary", "received_date: '2026-12-12'",
     "1. CSV row with received_date 2026-12-12 > Import. 2. " + AUTO + "validate_date().",
     "Error: Date cannot be in the future.",
     lambda: validation.validate_date("2026-12-12", today=TODAY), None),
    ("FR-08", "Billing", "Bill for a normal job with one part and 10 % discount",
     "Positive", "Mobile, 1.5 h labour, 1 part at Rs. 1500, Normal priority, no warranty, "
     "10 % discount",
     "1. Register job, add part, set labour/discount, open Invoice. 2. " + AUTO
     + "billing.calculate_bill().",
     "2282.24", lambda: bill_total("Mobile", 1.5, [1], [1500], "Normal", False, 10), 0.01),
    ("FR-08", "Billing", "Bill for an urgent job (20 % surcharge) with 5 % discount",
     "Positive", "Laptop, 2.5 h, parts Rs. 4200 + Rs. 650, Urgent, no warranty, 5 % discount",
     "1. Run python main.py --demo and read the invoice. 2. " + AUTO + "calculate_bill().",
     "8305.26", lambda: bill_total("Laptop", 2.5, [1, 1], [4200, 650], "Urgent", False, 5),
     0.01),
    ("FR-08", "Billing", "Minimum bill: no parts and zero labour (diagnosis fee + GST)",
     "Boundary", "Printer, 0 h, no parts",
     "1. Register a job and open Invoice without parts. 2. " + AUTO + "calculate_bill().",
     "234.82", lambda: bill_total("Printer", 0, [], []), 0.01),
    ("FR-07", "Billing", "Discount just above the 30 % maximum is rejected",
     "Boundary", "Mobile, 1 h, no parts, discount 30.01 %",
     "1. Labour / discount form > discount 30.01 > Save. 2. " + AUTO + "calculate_bill().",
     "Error: Discount must be between 0 and 30 %.",
     lambda: bill_total("Mobile", 1, [], [], "Normal", False, 30.01), None),
    ("FR-06", "Scheduler", "Status change Received -> Delivered (skipping steps) is refused",
     "Negative", "New job in status 'Received'",
     "1. Text menu > option 6 > type 'Delivered'. 2. " + AUTO + "services.change_status().",
     "Error: Cannot change Received -> Delivered. Allowed next status: Diagnosing, Cancelled.",
     skip_status_case, None),
    ("FR-04", "Scheduler", "Technician with the fewest open jobs is assigned",
     "Positive", "Mobile job; open jobs: Rahul Das 2, Sneha Ghosh 0",
     AUTO + "scheduler.assign_technician().",
     "Sneha Ghosh",
     lambda: scheduler.assign_technician("Mobile", TECHS, {1: 2, 4: 0})["name"], None),
    ("FR-04", "Scheduler", "All skilled technicians full: job is left unassigned",
     "Boundary", "Mobile job; Rahul Das 5 and Sneha Ghosh 5 open jobs (maximum 5)",
     AUTO + "scheduler.assign_technician().",
     "None", lambda: scheduler.assign_technician("Mobile", TECHS, {1: 5, 4: 5}), None),
    ("FR-05", "Scheduler", "Expected ready date skips Sunday",
     "Positive", "Received Friday 2026-12-11, Laptop (4 working days), Normal",
     AUTO + "scheduler.estimate_completion().",
     "2026-12-16",
     lambda: scheduler.estimate_completion("2026-12-11", "Laptop", "Normal"), None),
    ("FR-09", "Scheduler", "Work queue ordered by priority score; closed jobs left out",
     "Positive", "4 jobs (Low/12-01, Urgent/12-10, Delivered, Normal/12-09); today 2026-12-11",
     "1. Work Queue tab. 2. " + AUTO + "scheduler.priority_queue().",
     "[(31, 2), (22, 4), (20, 1)]",
     lambda: [(sc, j["job_id"]) for sc, j in scheduler.priority_queue(QUEUE_JOBS, TODAY)],
     None),
    ("FR-12", "Analytics", "Turnaround statistics for jobs of 2, 4 and 6 days",
     "Positive", "3 delivered jobs taking 2, 4 and 6 days",
     AUTO + "analytics.compute_statistics().",
     "mean=4.0000, median=4.0000, std=1.6330", stats_case, None),
    ("FR-03, FR-06, FR-07, FR-08", "Services", "Full job lifecycle stores the final bill "
     "when the job becomes Ready; bill then locked",
     "Integration", "Empty test database",
     "1. Register job (Mobile, Xiaomi). 2. Add part Rs. 1500. 3. Labour 1.5 h, discount 10 %. "
     "4. Status Diagnosing > Repairing > Ready. 5. " + AUTO + "services functions.",
     "2282.24", lifecycle_case, 0.01),
    ("FR-10", "Data import", "Sample CSV is cleaned: invalid and duplicate rows rejected",
     "System", "data/sample_jobs.csv (95 rows, 9 deliberately invalid); empty test database",
     "1. Data tab > Import (or text menu option 10). 2. " + AUTO
     + "services.import_jobs_from_csv().",
     "read=95, imported=86, rejected=9", import_case, None),
]


def check(actual, expected, tolerance):
    if tolerance is not None:
        try:
            return abs(float(actual) - float(expected)) <= tolerance
        except ValueError:
            return False
    return actual == expected


def main():
    wb = load_workbook(TEMPLATE if os.path.exists(TEMPLATE) else OUT)
    ws = wb["Test Plan"]
    ws["A2"] = PROJECT["course"]
    ws["C4"] = PROJECT["title"]
    ws["I4"] = PROJECT["student"]
    ws["C5"] = PROJECT["roll"]
    if PROJECT["group"]:                # otherwise keep what is typed in the file
        ws["I5"] = PROJECT["group"]
    ws["C6"] = PROJECT["version"]
    ws["I6"] = TODAY.strftime("%d/%m/%Y")

    green = PatternFill("solid", fgColor="C6EFCE")
    red = PatternFill("solid", fgColor="FFC7CE")
    passed = 0
    for n, (srs, module, desc, kind, inp, steps, expected, func, tol) in enumerate(CASES):
        row = 13 + n
        actual = run(func)
        ok = check(actual, expected, tol)
        passed += ok
        expected_text = expected + (f"  (tolerance \u00b1{tol})" if tol else "")
        values = [f"TC-{n + 1:02d}", srs, module, desc, kind, inp, steps, expected_text,
                  actual, "Pass" if ok else "Fail",
                  f"Executed {TODAY.strftime('%d/%m/%Y')} by tests/make_test_plan.py"]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=row, column=10).fill = green if ok else red
        print(f"TC-{n + 1:02d} {'PASS' if ok else 'FAIL'}  {desc}")
    wb.save(OUT)
    print(f"\n{passed}/{len(CASES)} passed. Saved {OUT}")


if __name__ == "__main__":
    main()
