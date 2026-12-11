"""
billing.py - Repair cost calculation and invoice text.

calculate_bill() is a "pure" function: it uses only its arguments and the
rates in config.py, and does not touch the database. That makes it easy to
test with numbers worked out by hand.

Billing algorithm
-----------------
1. parts_total   = sum of (quantity x unit price)   -> NumPy dot product
2. labour        = hours x labour rate of the device  (0 if under warranty)
3. subtotal      = diagnosis fee + parts_total + labour
4. surcharge     = subtotal x priority surcharge (20 % for Urgent)
5. discount      = (subtotal + surcharge) x discount % / 100
6. taxable       = subtotal + surcharge - discount
7. gst           = taxable x GST rate
8. grand_total   = taxable + gst       (all money rounded to 2 decimals)
"""

import numpy as np

from ersms import config


def parts_total(quantities, unit_prices):
    """Total cost of parts using vector arithmetic.
    quantities = [2, 1], unit_prices = [150, 900]  ->  2*150 + 1*900 = 1200"""
    if len(quantities) != len(unit_prices):
        raise ValueError("Each part needs both a quantity and a unit price.")
    if len(quantities) == 0:
        return 0.0
    q = np.array(quantities, dtype=float)
    p = np.array(unit_prices, dtype=float)
    if np.any(q <= 0) or np.any(p < 0):
        raise ValueError("Quantities must be positive and prices cannot be negative.")
    return float(np.dot(q, p))


def calculate_bill(device_type, labour_hours, quantities, unit_prices,
                   priority="Normal", under_warranty=False, discount_percent=0.0):
    """Return a dictionary with every line of the bill."""
    if device_type not in config.LABOUR_RATE:
        raise ValueError(f"Unknown device type: {device_type}")
    if priority not in config.PRIORITY_SURCHARGE:
        raise ValueError(f"Unknown priority: {priority}")
    if not 0 <= labour_hours <= config.MAX_LABOUR_HOURS:
        raise ValueError(f"Labour hours must be between 0 and {config.MAX_LABOUR_HOURS:g}.")
    if not 0 <= discount_percent <= config.MAX_DISCOUNT_PERCENT:
        raise ValueError(f"Discount must be between 0 and {config.MAX_DISCOUNT_PERCENT:g} %.")

    parts = parts_total(quantities, unit_prices)
    rate = config.LABOUR_RATE[device_type]
    labour = 0.0 if under_warranty else labour_hours * rate
    subtotal = config.DIAGNOSIS_FEE + parts + labour
    surcharge = subtotal * config.PRIORITY_SURCHARGE[priority]
    discount = (subtotal + surcharge) * discount_percent / 100
    taxable = subtotal + surcharge - discount
    gst = taxable * config.GST_RATE

    return {
        "diagnosis_fee": round(config.DIAGNOSIS_FEE, 2),
        "parts_total": round(parts, 2),
        "labour_rate": rate,
        "labour_hours": labour_hours,
        "labour_charge": round(labour, 2),
        "subtotal": round(subtotal, 2),
        "surcharge": round(surcharge, 2),
        "discount": round(discount, 2),
        "taxable_amount": round(taxable, 2),
        "gst": round(gst, 2),
        "grand_total": round(taxable + gst, 2),
    }


def invoice_text(job, parts, bill):
    """Build the invoice as a list of text lines (printed and saved to file)."""
    width = 60
    title = "TAX INVOICE" if job["status"] in ("Ready", "Delivered") else "COST ESTIMATE"
    lines = ["=" * width,
             "ELECTRONICS REPAIR SERVICE CENTRE".center(width),
             title.center(width),
             "=" * width,
             f"Job      : {job['job_ref']}        Status: {job['status']}",
             f"Customer : {job['customer_name']}  ({job['customer_phone']})",
             f"Device   : {job['device_type']} - {job['brand']} {job['model'] or ''}",
             f"Problem  : {job['issue']}",
             f"Priority : {job['priority']}   Warranty: {'Yes' if job['under_warranty'] else 'No'}",
             "-" * width,
             f"{'Item':<30}{'Qty':>5}{'Rate':>11}{'Amount':>14}",
             "-" * width]
    lines.append(f"{'Diagnosis fee':<30}{1:>5}{bill['diagnosis_fee']:>11.2f}"
                 f"{bill['diagnosis_fee']:>14.2f}")
    for part in parts:
        amount = part["quantity"] * part["unit_price"]
        lines.append(f"{part['part_name'][:29]:<30}{part['quantity']:>5}"
                     f"{part['unit_price']:>11.2f}{amount:>14.2f}")
    labour_note = "Labour (warranty - free)" if job["under_warranty"] else "Labour (hours)"
    lines.append(f"{labour_note:<30}{bill['labour_hours']:>5g}{bill['labour_rate']:>11.2f}"
                 f"{bill['labour_charge']:>14.2f}")
    lines.append("-" * width)
    summary = [("Subtotal", bill["subtotal"]),
               ("Urgent surcharge", bill["surcharge"]),
               ("Discount", -bill["discount"]),
               ("Taxable amount", bill["taxable_amount"]),
               (f"GST @ {config.GST_RATE * 100:g} %", bill["gst"])]
    for label, value in summary:
        lines.append(f"{label:>46}{value:>14.2f}")
    lines.append("=" * width)
    lines.append(f"{'GRAND TOTAL (Rs.)':>46}{bill['grand_total']:>14.2f}")
    lines.append("=" * width)
    return lines
