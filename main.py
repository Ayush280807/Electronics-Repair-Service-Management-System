"""
Electronics Repair Service Management System (ERSMS)
====================================================
Entry file. Run:   python main.py            (interactive menu)
                   python main.py --demo     (automatic demonstration)
                   python main.py --reset    (empty database, then menu)
                   python main.py --gui      (graphical window, same as: python gui.py)

This file only handles the menu and the questions asked to the user.
The real work is done by the modules inside the 'ersms' folder.
"""

import argparse
import os
import sys
from datetime import date

from ersms import (analytics, config, data_io, database, display, scheduler,
                   services, validation)


# The demo job always gets this date, so the demo prints the same results
# (technician, ready date, trend) on whatever day it is run.
DEMO_DATE = date(2026, 12, 11)


class Cancelled(Exception):
    """Raised when the user types 'q' to go back to the main menu."""


def ask(prompt, validator=None, default=None):
    """Ask until the answer passes the validator. 'q' cancels.
    If the user just presses Enter and a default exists, the default is used."""
    hint = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"  {prompt}{hint}: ").strip()
        if raw.lower() == "q":
            raise Cancelled()
        if raw == "" and default is not None:
            raw = str(default)
        if validator is None:
            return raw
        try:
            return validator(raw)
        except ValueError as err:
            print(f"    ! {err}  (type q to cancel)")


def choose_job(conn):
    """Ask for a job number or reference and return the job row."""
    while True:
        key = ask("Job number or reference (e.g. 5 or JOB0005)")
        job = database.find_job(conn, key)
        if job:
            return job
        print("    ! No job found with that number. Try again.")


def numbered(options):
    return "  ".join(f"{i}={o}" for i, o in enumerate(options, start=1))


# ---------------------------------------------------------------------------
# Menu actions (one function per menu option)
# ---------------------------------------------------------------------------
def menu_add_customer(conn):
    display.heading("ADD NEW CUSTOMER")
    name = ask("Customer name", validation.validate_name)
    phone = ask("Mobile number (10 digits)", validation.validate_phone)
    if database.get_customer_by_phone(conn, phone):
        print("    ! This phone number is already registered.")
        return
    email = ask("E-mail (optional, press Enter to skip)", validation.validate_email)
    customer_id = database.add_customer(conn, name, phone, email)
    print(f"\n  Customer saved with ID {customer_id}.")


def menu_search_customers(conn):
    display.heading("CUSTOMERS")
    term = ask("Search name or phone (press Enter for all)")
    rows = database.search_customers(conn, term)
    display.print_table(["ID", "Name", "Phone", "E-mail", "Since", "Jobs"],
                        [(r["customer_id"], r["name"], r["phone"], r["email"],
                          r["created_on"], r["jobs"]) for r in rows])


def menu_register_job(conn):
    display.heading("REGISTER NEW REPAIR JOB")
    phone = ask("Customer mobile number", validation.validate_phone)
    customer = database.get_customer_by_phone(conn, phone)
    if customer:
        print(f"    Existing customer: {customer['name']}")
        customer_id = customer["customer_id"]
    else:
        print("    New customer - please enter their name.")
        name = ask("Customer name", validation.validate_name)
        customer_id = database.add_customer(conn, name, phone)

    print(f"    Device types: {numbered(config.DEVICE_TYPES)}")
    device = ask("Device type", validation.validate_device_type)
    brand = ask("Brand", lambda s: validation.validate_text(s, 2, 30, "Brand").title())
    model = ask("Model (optional)", lambda s: validation.validate_text(s, 0, 40, "Model"),
                default="")
    issue = ask("Problem described by customer",
                lambda s: validation.validate_text(s, 3, 200, "Problem"))
    print(f"    Priorities: {numbered(config.PRIORITIES)}")
    priority = ask("Priority", lambda s: validation.validate_choice(s, config.PRIORITIES),
                   default="Normal")
    warranty = ask("Under warranty? (y/n)", validation.validate_yes_no, default="n")

    job_id, tech, expected = services.register_job(
        conn, customer_id, device, brand, model or None, issue, priority, warranty)
    job = database.get_job(conn, job_id)
    print(f"\n  Job {job['job_ref']} registered.")
    if tech:
        print(f"  Assigned technician : {tech['name']} "
              f"({tech['experience_years']} yrs experience)")
    else:
        print("  ! No technician is free for this device - job left unassigned.")
    print(f"  Expected ready date : {expected}")


def menu_list_jobs(conn):
    display.heading("REPAIR JOBS")
    print(f"    Status filter: 0=All  {numbered(config.STATUSES)}")
    choice = ask("Show which jobs", lambda s: s if s == "0" else
                 validation.validate_choice(s, config.STATUSES), default="0")
    jobs = database.list_jobs(conn, None if choice == "0" else choice)
    display.print_table(
        ["Job", "Customer", "Device", "Brand", "Priority", "Status",
         "Technician", "Received", "Total (Rs.)"],
        [(j["job_ref"], j["customer_name"], j["device_type"], j["brand"],
          j["priority"], j["status"], j["technician_name"], j["received_date"],
          j["total_amount"]) for j in jobs])


def menu_job_details(conn):
    display.heading("JOB DETAILS")
    job = choose_job(conn)
    for label, key in (("Job", "job_ref"), ("Customer", "customer_name"),
                       ("Phone", "customer_phone"), ("Device", "device_type"),
                       ("Brand / Model", "brand"), ("Problem", "issue"),
                       ("Priority", "priority"), ("Status", "status"),
                       ("Technician", "technician_name"),
                       ("Received", "received_date"), ("Expected", "expected_date"),
                       ("Delivered", "delivered_date"),
                       ("Labour hours", "labour_hours"),
                       ("Discount %", "discount_percent")):
        value = job[key]
        if key == "brand":
            value = f"{job['brand']} {job['model'] or ''}"
        print(f"  {label:<14}: {value if value is not None else '-'}")
    print("\n  Parts used:")
    parts = database.get_parts(conn, job["job_id"])
    display.print_table(["Part", "Qty", "Unit price"],
                        [(p["part_name"], p["quantity"], p["unit_price"]) for p in parts])
    print("\n  Status history:")
    history = database.get_status_history(conn, job["job_id"])
    display.print_table(["Date", "From", "To"],
                        [(h["changed_on"], h["old_status"], h["new_status"])
                         for h in history])


def menu_update_status(conn):
    display.heading("UPDATE JOB STATUS")
    job = choose_job(conn)
    allowed = config.STATUS_FLOW[job["status"]]
    print(f"    Current status: {job['status']}")
    if not allowed:
        print("    ! This job is closed. Its status cannot change.")
        return
    print(f"    Allowed next: {numbered(allowed)}")
    new = ask("New status", lambda s: validation.validate_choice(s, allowed))
    fields = services.change_status(conn, job["job_id"], new)
    print(f"\n  {job['job_ref']}: {job['status']} -> {new}")
    if "total_amount" in fields:
        print(f"  Final bill amount saved: Rs. {fields['total_amount']:,.2f}")


def menu_add_parts_labour(conn):
    display.heading("ADD PARTS / LABOUR / DISCOUNT")
    job = choose_job(conn)
    print(f"    {job['job_ref']} - {job['device_type']} {job['brand']} ({job['status']})")
    while ask("Add a spare part? (y/n)", validation.validate_yes_no, default="n"):
        name = ask("Part name", lambda s: validation.validate_text(s, 2, 40, "Part name"))
        qty = ask("Quantity", lambda s: validation.validate_int(
            s, 1, config.MAX_PART_QUANTITY, "Quantity"))
        price = ask("Unit price (Rs.)", lambda s: validation.validate_number(
            s, 0, config.MAX_UNIT_PRICE, "Unit price"))
        services.add_part_to_job(conn, job["job_id"], name, qty, price)
        print(f"    Added {qty} x {name} @ Rs. {price:,.2f}")
    hours = ask("Labour hours", lambda s: validation.validate_number(
        s, 0, config.MAX_LABOUR_HOURS, "Labour hours"), default=job["labour_hours"])
    discount = ask("Discount %", lambda s: validation.validate_number(
        s, 0, config.MAX_DISCOUNT_PERCENT, "Discount"), default=job["discount_percent"])
    services.set_labour_and_discount(conn, job["job_id"], hours, discount)
    _, _, bill = services.bill_for_job(conn, job["job_id"])
    print(f"\n  Saved. Current estimated total: Rs. {bill['grand_total']:,.2f}")


def menu_invoice(conn):
    display.heading("INVOICE")
    job = choose_job(conn)
    path, lines = services.save_invoice(conn, job["job_id"])
    print("\n".join("  " + line for line in lines))
    print(f"\n  Invoice saved to: {path}")


def menu_workload(conn):
    display.heading("TECHNICIAN WORKLOAD")
    workload = database.open_job_counts(conn)
    display.print_table(
        ["ID", "Technician", "Skills", "Experience", "Open jobs", "Free slots"],
        [(t["technician_id"], t["name"], t["skills"], t["experience_years"],
          workload.get(t["technician_id"], 0),
          config.MAX_JOBS_PER_TECHNICIAN - workload.get(t["technician_id"], 0))
         for t in database.list_technicians(conn)])

    display.heading("WORK QUEUE (highest priority score first)")
    queue = scheduler.priority_queue(database.list_jobs(conn), date.today())
    today = date.today()
    display.print_table(
        ["Rank", "Job", "Device", "Priority", "Status", "Days waiting", "Score",
         "Technician"],
        [(i, j["job_ref"], j["device_type"], j["priority"], j["status"],
          (today - data_io.to_date(j["received_date"])).days, score,
          j["technician_name"]) for i, (score, j) in enumerate(queue, start=1)])
    print(f"  Score = priority weight x {config.PRIORITY_POINTS} + days waiting")


def menu_import(conn):
    display.heading("IMPORT JOBS FROM CSV")
    path = ask("CSV file path", default=config.SAMPLE_JOBS_CSV)
    rejected_path = os.path.join(config.OUTPUT_DIR, "rejected_rows.csv")
    try:
        summary = services.import_jobs_from_csv(conn, path, rejected_path=rejected_path)
    except (FileNotFoundError, ValueError) as err:
        print(f"    ! {err}")
        return
    print_import_summary(summary, rejected_path)


def print_import_summary(summary, rejected_path):
    print(f"\n  Rows read     : {summary['read']}")
    print(f"  Rows imported : {summary['imported']}")
    print(f"  Rows rejected : {len(summary['rejected'])}")
    if summary["filled"]:
        print("  Cleaning applied (missing values filled / values standardised):")
        for column, n in sorted(summary["filled"].items()):
            label = column if column.startswith("standardised") else "filled " + column
            print(f"    - {label}: {n}")
    if summary["rejected"]:
        print("  Rejected rows:")
        display.print_table(["Line", "Job ref", "Reason"], summary["rejected"],
                            max_width=50)
        print(f"  (also saved to {rejected_path})")


def menu_export(conn):
    display.heading("EXPORT JOBS TO CSV")
    path = os.path.join(config.OUTPUT_DIR, "jobs_export.csv")
    n = data_io.export_jobs(database.list_jobs(conn), path,
                            database.all_parts_totals(conn))
    print(f"  {n} jobs written to {path}")


def menu_analytics(conn, open_files=True):
    display.heading("ANALYTICS REPORT")
    stats = analytics.compute_statistics(database.list_jobs(conn))
    if stats["total_jobs"] == 0:
        print("  No jobs yet. Use option 10 or 13 to load data.")
        return
    print(f"  Total jobs        : {stats['total_jobs']}")
    print(f"  Total revenue     : Rs. {stats['total_revenue']:,.2f}")
    print(f"  Average bill      : Rs. {stats['average_bill']:,.2f}")
    if "tat_mean" in stats:
        print("\n  Turnaround time of delivered jobs (days)")
        display.print_table(
            ["Count", "Mean", "Median", "Std dev", "Min", "Max", "90th pct"],
            [(len(stats["turnaround"]), stats["tat_mean"], stats["tat_median"],
              stats["tat_std"], stats["tat_min"], stats["tat_max"], stats["tat_p90"])])

    print("\n  Jobs: device type x status (count matrix)")
    rows = []
    for i, device in enumerate(config.DEVICE_TYPES):
        rows.append([device] + list(stats["status_matrix"][i]) +
                    [stats["jobs_per_device"][i], stats["revenue_per_device"][i]])
    rows.append(["TOTAL"] + list(stats["jobs_per_status"]) +
                [stats["total_jobs"], stats["total_revenue"]])
    display.print_table(["Device"] + list(config.STATUSES) + ["Total", "Revenue"], rows)

    print("\n  Technician performance (delivered jobs)")
    display.print_table(["Technician", "Delivered", "Avg days"], stats["technicians"])

    print("\n  Findings:")
    for note in analytics.interpret(stats):
        print(f"   * {note}")
    paths = analytics.make_charts(stats)
    print("\n  Charts saved:")
    for p in paths:
        print(f"   - {p}")
    if open_files and hasattr(os, "startfile"):
        try:
            if ask("Open the charts now? (y/n)", validation.validate_yes_no, default="n"):
                for p in paths:
                    os.startfile(p)
        except Cancelled:
            pass


def menu_reset(conn):
    display.heading("RESET DATABASE AND LOAD SAMPLE DATA")
    if not ask("This deletes ALL current data. Continue? (y/n)",
               validation.validate_yes_no, default="n"):
        print("  Cancelled - nothing changed.")
        return
    load_sample_data(conn)


def load_sample_data(conn):
    database.reset_db(conn)
    database.load_technicians(conn)
    rejected_path = os.path.join(config.OUTPUT_DIR, "rejected_rows.csv")
    summary = services.import_jobs_from_csv(conn, config.SAMPLE_JOBS_CSV,
                                            rejected_path=rejected_path)
    print("  Database reset. Sample data imported:")
    print_import_summary(summary, rejected_path)


MENU = [
    ("Add new customer", menu_add_customer),
    ("View / search customers", menu_search_customers),
    ("Register new repair job", menu_register_job),
    ("List repair jobs", menu_list_jobs),
    ("View job details", menu_job_details),
    ("Update job status", menu_update_status),
    ("Add parts / labour / discount", menu_add_parts_labour),
    ("Generate invoice", menu_invoice),
    ("Technician workload & work queue", menu_workload),
    ("Import jobs from CSV (with cleaning)", menu_import),
    ("Export jobs to CSV", menu_export),
    ("Analytics report & charts", menu_analytics),
    ("Reset database & load sample data", menu_reset),
]


def run_menu(conn):
    while True:
        display.heading("ELECTRONICS REPAIR SERVICE MANAGEMENT SYSTEM")
        for number, (title, _) in enumerate(MENU, start=1):
            print(f"  {number:>2}. {title}")
        print("   0. Exit")
        try:
            choice = validation.validate_int(input("\n  Enter choice: "), 0,
                                             len(MENU), "Choice")
        except ValueError as err:
            print(f"    ! {err}")
            continue
        if choice == 0:
            print("  Goodbye!")
            return
        title, action = MENU[choice - 1]
        try:
            action(conn)
        except Cancelled:
            print("  Cancelled - back to menu.")
        except ValueError as err:                 # business-rule errors
            print(f"    ! {err}")
        input("\n  Press Enter to continue...")


def run_demo(conn):
    """Automatic walk-through of the main features (no typing needed)."""
    display.heading("DEMO 1: load sample data (CSV import + cleaning)")
    load_sample_data(conn)

    display.heading("DEMO 2: register a new job for a new customer")
    customer_id = services.get_or_create_customer(conn, "Demo Customer", "9876543210",
                                                  today=DEMO_DATE)
    job_id, tech, expected = services.register_job(
        conn, customer_id, "Laptop", "Dell", "Inspiron 15",
        "Screen flickering and no display", "Urgent", False, today=DEMO_DATE)
    job = database.get_job(conn, job_id)
    print(f"  {job['job_ref']} -> technician {tech['name'] if tech else 'none'}, "
          f"expected {expected}")

    display.heading("DEMO 3: add parts and labour, then move through the workflow")
    services.add_part_to_job(conn, job_id, "LCD panel 15.6 inch", 1, 4200)
    services.add_part_to_job(conn, job_id, "Display cable", 1, 650)
    services.set_labour_and_discount(conn, job_id, 2.5, 5)
    for status in ("Diagnosing", "Repairing", "Ready", "Delivered"):
        services.change_status(conn, job_id, status, today=DEMO_DATE)
        print(f"  status -> {status}")
    try:
        services.change_status(conn, job_id, "Repairing")
    except ValueError as err:
        print(f"  Invalid change refused as expected: {err}")

    display.heading("DEMO 4: invoice")
    path, lines = services.save_invoice(conn, job_id)
    print("\n".join("  " + line for line in lines))
    print(f"  saved to {path}")

    menu_workload(conn)
    menu_analytics(conn, open_files=False)
    menu_export(conn)


def main():
    parser = argparse.ArgumentParser(description="Electronics Repair Service "
                                                 "Management System")
    parser.add_argument("--demo", action="store_true",
                        help="reset the database and run an automatic demonstration")
    parser.add_argument("--reset", action="store_true",
                        help="start with an empty database")
    parser.add_argument("--gui", action="store_true",
                        help="open the graphical (Tkinter) window instead of the menu")
    parser.add_argument("--db", default=config.DB_PATH, help="database file to use")
    args = parser.parse_args()

    if args.gui:
        import gui                            # loaded only when needed
        gui.run(args.db)
        return

    conn = database.get_connection(args.db)
    try:
        database.init_db(conn)
        if args.reset:
            database.reset_db(conn)
        database.load_technicians(conn)
        if args.demo:
            run_demo(conn)
        else:
            run_menu(conn)
    except (KeyboardInterrupt, EOFError):
        print("\n  Program stopped by user.")
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
