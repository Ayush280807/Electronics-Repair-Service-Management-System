"""
generate_sample_data.py - Creates data/sample_jobs.csv

The project has no public dataset, so realistic sample records are
generated here. A fixed random seed makes the file identical every time
the script runs (reproducible). Some rows are deliberately made messy or
invalid so that the program's data-cleaning step can be demonstrated.

Run from the project folder:   python data/generate_sample_data.py
"""

import csv
import os
import random
from datetime import date, timedelta

SEED = 2026
LAST_DATE = date(2026, 12, 10)           # newest job in the sample file
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_jobs.csv")

# Jobs received per month (a rising trend, like a growing shop)
JOBS_PER_MONTH = {6: 9, 7: 11, 8: 12, 9: 14, 10: 15, 11: 17, 12: 8}

FIRST = ["Aarav", "Riya", "Sourav", "Ananya", "Rohit", "Pooja", "Amit", "Neha",
         "Kunal", "Sayani", "Vikram", "Tanya", "Arnab", "Meera", "Sahil", "Ishita",
         "Debjit", "Kavya", "Nikhil", "Shreya"]
LAST = ["Sharma", "Banerjee", "Mukherjee", "Gupta", "Chatterjee", "Singh",
        "Bose", "Paul", "Verma", "Saha", "Mondal", "Dutta"]

DEVICES = {   # device: (brands, issues, (min parts cost, max parts cost))
    "Mobile": (["Samsung", "Apple", "Xiaomi", "Oneplus", "Vivo"],
               ["Cracked screen", "Battery drains fast", "Charging port loose",
                "Water damage", "Speaker not working"], (300, 6000)),
    "Laptop": (["Dell", "Hp", "Lenovo", "Asus", "Acer"],
               ["Screen flickering", "Keyboard keys not working", "Overheating",
                "Will not boot", "Hinge broken"], (500, 9000)),
    "Tablet": (["Apple", "Samsung", "Lenovo"],
               ["Touch not responding", "Battery swelling", "Cracked screen"],
               (400, 7000)),
    "Television": (["Sony", "Lg", "Samsung", "Tcl"],
                   ["No picture, sound works", "Lines on display", "Power board failure",
                    "Remote sensor not working"], (600, 8000)),
    "Desktop": (["Dell", "Hp", "Assembled"],
                ["SMPS failure", "No display", "Slow, needs SSD upgrade",
                 "Random restarts"], (500, 5000)),
    "Printer": (["Hp", "Canon", "Epson", "Brother"],
                ["Paper jam", "Faded printing", "Not detected by computer"],
                (200, 2500)),
}
DEVICE_WEIGHTS = [34, 24, 10, 12, 10, 10]                 # mobiles are most common
TECHS_BY_DEVICE = {"Mobile": [1, 4], "Laptop": [2, 4], "Tablet": [1, 4],
                   "Television": [3, 5], "Desktop": [2, 5], "Printer": [3, 5]}
BASE_DAYS = {"Mobile": 2, "Laptop": 4, "Tablet": 3, "Television": 5,
             "Desktop": 3, "Printer": 3}


def make_customers(rng, n=55):
    customers, phones = [], set()
    while len(customers) < n:
        phone = rng.choice("6789") + "".join(rng.choice("0123456789") for _ in range(9))
        if phone in phones:
            continue
        phones.add(phone)
        customers.append((f"{rng.choice(FIRST)} {rng.choice(LAST)}", phone))
    return customers


def make_job(rng, number, received, customers):
    device = rng.choices(list(DEVICES), weights=DEVICE_WEIGHTS)[0]
    brands, issues, (low, high) = DEVICES[device]
    name, phone = rng.choice(customers)
    priority = rng.choices(["Low", "Normal", "Urgent"], weights=[15, 65, 20])[0]
    warranty = rng.random() < 0.15
    age = (LAST_DATE - received).days

    if age > 14:
        status = "Delivered" if rng.random() < 0.92 else "Cancelled"
    else:
        status = rng.choice(["Received", "Diagnosing", "Repairing", "Ready", "Delivered"])

    delivered = ""
    if status == "Delivered":
        days = BASE_DAYS[device] + rng.randint(0, 6)
        if priority == "Urgent":
            days = max(1, days - 2)
        delivered_day = min(received + timedelta(days=days), LAST_DATE)
        delivered = delivered_day.isoformat()

    finished = status in ("Ready", "Delivered")
    parts = round(rng.uniform(low, high), -1) if finished and rng.random() < 0.8 else 0
    hours = rng.choice([0.5, 1, 1.5, 2, 2.5, 3, 4]) if finished else 0
    discount = rng.choice([0, 0, 0, 0, 5, 10]) if finished else 0
    technician = rng.choice(TECHS_BY_DEVICE[device]) if status in ("Delivered", "Cancelled") else ""
    return {
        "job_ref": f"HJ{number:04d}", "customer_name": name, "phone": phone,
        "device_type": device, "brand": rng.choice(brands),
        "model": f"M{rng.randint(10, 99)}", "issue": rng.choice(issues),
        "priority": priority, "under_warranty": "yes" if warranty else "no",
        "received_date": received.isoformat(), "status": status,
        "delivered_date": delivered, "labour_hours": hours, "parts_cost": parts,
        "discount_percent": discount, "technician_id": technician,
    }


def make_messy(rows):
    """Change some valid rows into messy-but-fixable forms."""
    rows[3]["device_type"] = "  tv "
    rows[3]["customer_name"] = rows[3]["customer_name"].lower()
    rows[7]["phone"] = "+91 " + rows[7]["phone"][:5] + " " + rows[7]["phone"][5:]
    rows[12]["device_type"] = "phone"
    rows[15]["received_date"] = date.fromisoformat(rows[15]["received_date"]).strftime("%d/%m/%Y")
    rows[20]["priority"] = ""
    rows[24]["brand"] = ""
    rows[28]["labour_hours"] = ""
    rows[33]["device_type"] = "LAPTOP"
    rows[40]["phone"] = "0" + rows[40]["phone"]
    rows[45]["received_date"] = date.fromisoformat(rows[45]["received_date"]).strftime("%d-%m-%Y")
    rows[50]["device_type"] = "notebook"


def invalid_rows(rows):
    """Rows the cleaner must reject (each one breaks a different rule)."""
    base = dict(rows[0])
    bad = []
    for ref, change in [
        ("BAD001", {"phone": "12345"}),                               # too short
        ("BAD002", {"received_date": "2027-01-15", "status": "Received",
                    "delivered_date": ""}),                           # future date
        ("BAD003", {"status": "Delivered", "received_date": "2026-11-20",
                    "delivered_date": "2026-11-10"}),                 # delivered before received
        ("BAD004", {"labour_hours": "-2"}),                           # negative hours
        ("BAD005", {"device_type": "Washing Machine"}),               # unknown device
        ("BAD006", {"issue": ""}),                                    # missing issue
        ("BAD007", {"discount_percent": "50"}),                       # discount above limit
        ("BAD008", {"received_date": "31/02/2026"}),                  # impossible date
    ]:
        row = dict(base)
        row.update(change)
        row["job_ref"] = ref
        bad.append(row)
    bad.append(dict(rows[5]))                                         # duplicate job_ref
    return bad


def main():
    rng = random.Random(SEED)
    customers = make_customers(rng)
    rows, number = [], 1
    for month, count in JOBS_PER_MONTH.items():
        last_day = 10 if month == 12 else 28
        days = sorted(rng.randint(1, last_day) for _ in range(count))
        for day in days:
            rows.append(make_job(rng, number, date(2026, month, day), customers))
            number += 1
    make_messy(rows)
    all_rows = rows + invalid_rows(rows)
    with open(OUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"Wrote {len(all_rows)} rows ({len(rows)} valid, "
          f"{len(all_rows) - len(rows)} invalid) to {OUT_PATH}")


if __name__ == "__main__":
    main()
