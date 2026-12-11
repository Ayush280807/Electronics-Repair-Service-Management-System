"""
analytics.py - Statistics, interpretation and charts.

Computational methods used
--------------------------
* Descriptive statistics with NumPy: mean, median, standard deviation,
  minimum, maximum and 90th percentile of repair turnaround time (days).
* Grouped sums: revenue per device type.
* A 2-D NumPy matrix (count table) of device type x job status.
* Linear regression (least squares, numpy.polyfit) on jobs per complete
  month to find whether demand is rising or falling, and to estimate the
  total for the current (incomplete) month.
* Charts drawn with Matplotlib and saved as PNG files.
"""

import os
from datetime import datetime

import matplotlib
matplotlib.use("Agg")                 # draw to files, no window needed
import matplotlib.pyplot as plt
import numpy as np

from ersms import config


def _days_between(start, end):
    d1 = datetime.strptime(start, config.DATE_FORMAT)
    d2 = datetime.strptime(end, config.DATE_FORMAT)
    return (d2 - d1).days


def compute_statistics(jobs):
    """jobs: list of job rows (dict-like). Returns a dictionary of results."""
    devices, statuses = config.DEVICE_TYPES, config.STATUSES
    stats = {"total_jobs": len(jobs)}

    # --- Device x Status count matrix -----------------------------------
    matrix = np.zeros((len(devices), len(statuses)), dtype=int)
    for job in jobs:
        r = devices.index(job["device_type"])
        c = statuses.index(job["status"])
        matrix[r, c] += 1
    stats["status_matrix"] = matrix
    stats["jobs_per_device"] = matrix.sum(axis=1)        # row totals
    stats["jobs_per_status"] = matrix.sum(axis=0)        # column totals

    # --- Turnaround time of delivered jobs ------------------------------
    delivered = [j for j in jobs if j["status"] == "Delivered" and j["delivered_date"]]
    turnaround = np.array([_days_between(j["received_date"], j["delivered_date"])
                           for j in delivered], dtype=float)
    stats["turnaround"] = turnaround
    if turnaround.size > 0:
        stats["tat_mean"] = float(np.mean(turnaround))
        stats["tat_median"] = float(np.median(turnaround))
        stats["tat_std"] = float(np.std(turnaround))
        stats["tat_min"] = float(np.min(turnaround))
        stats["tat_max"] = float(np.max(turnaround))
        stats["tat_p90"] = float(np.percentile(turnaround, 90))
        stats["late_jobs"] = int(np.sum(turnaround > config.SLA_DAYS))
        stats["on_time_percent"] = float(np.mean(turnaround <= config.SLA_DAYS) * 100)

    # --- Revenue per device (only delivered jobs are paid) ---------------
    revenue = np.zeros(len(devices))
    for job in delivered:
        revenue[devices.index(job["device_type"])] += job["total_amount"] or 0
    stats["revenue_per_device"] = revenue
    stats["total_revenue"] = float(revenue.sum())
    stats["average_bill"] = float(revenue.sum() / len(delivered)) if delivered else 0.0

    # --- Jobs received per month + linear trend --------------------------
    months = sorted({j["received_date"][:7] for j in jobs})          # "2026-07"
    counts = np.array([sum(1 for j in jobs if j["received_date"][:7] == m)
                       for m in months], dtype=float)
    stats["months"], stats["monthly_counts"] = months, counts
    # The latest month is usually still running (incomplete), so the trend
    # line is fitted on the complete months only, then used to estimate
    # how many jobs the latest month should have when it ends.
    if len(months) >= 3:
        x = np.arange(len(months) - 1)
        slope, intercept = np.polyfit(x, counts[:-1], 1)   # y = slope*x + intercept
        stats["trend_slope"] = float(slope)
        stats["trend_intercept"] = float(intercept)
        stats["forecast_month"] = months[-1]
        stats["forecast"] = max(float(slope * (len(months) - 1) + intercept), 0.0)

    # --- Technician performance ------------------------------------------
    per_tech = {}
    for job, days in zip(delivered, turnaround):
        name = job["technician_name"] or "Unassigned"
        per_tech.setdefault(name, []).append(days)
    stats["technicians"] = sorted(
        ((name, len(d), float(np.mean(d))) for name, d in per_tech.items()),
        key=lambda item: -item[1])
    return stats


def interpret(stats):
    """Turn numbers into plain-English findings for the report."""
    notes = []
    if stats["total_jobs"] == 0:
        return ["No jobs in the database yet - import data or add jobs first."]
    devices = config.DEVICE_TYPES
    busiest = int(np.argmax(stats["jobs_per_device"]))
    notes.append(f"{devices[busiest]} repairs are the most common "
                 f"({stats['jobs_per_device'][busiest]} of {stats['total_jobs']} jobs).")
    if stats["total_revenue"] > 0:
        top = int(np.argmax(stats["revenue_per_device"]))
        share = stats["revenue_per_device"][top] / stats["total_revenue"] * 100
        notes.append(f"{devices[top]} repairs earn the most money: "
                     f"Rs. {stats['revenue_per_device'][top]:,.2f} ({share:.1f} % of revenue).")
    if "tat_mean" in stats:
        notes.append(f"A delivered repair takes {stats['tat_mean']:.1f} days on average "
                     f"(median {stats['tat_median']:.0f}, spread +/- {stats['tat_std']:.1f}).")
        notes.append(f"{stats['on_time_percent']:.1f} % of jobs were finished within the "
                     f"{config.SLA_DAYS}-day target; {stats['late_jobs']} were late.")
        if stats["tat_mean"] > config.SLA_DAYS:
            notes.append("Average time is above the target - more technicians may be needed.")
    if "trend_slope" in stats:
        direction = "rising" if stats["trend_slope"] > 0 else "falling"
        notes.append(f"Demand is {direction} by about {abs(stats['trend_slope']):.1f} "
                     f"jobs per month (linear trend of complete months); "
                     f"{stats['forecast_month']} is expected to reach about "
                     f"{stats['forecast']:.0f} jobs.")
    open_jobs = sum(int(stats["jobs_per_status"][config.STATUSES.index(s)])
                    for s in config.OPEN_STATUSES)
    notes.append(f"{open_jobs} jobs are still open in the workshop.")
    return notes


# ---------------------------------------------------------------------------
# Charts. Each draw_* function draws one chart on a Matplotlib "axes" it is
# given. make_charts() uses them to save PNG files, and gui.py uses the same
# functions to show the charts inside the window.
# ---------------------------------------------------------------------------
def draw_revenue_chart(ax, stats):
    """Bar chart: revenue per device type."""
    bars = ax.bar(config.DEVICE_TYPES, stats["revenue_per_device"], color="#3b6ea5")
    ax.bar_label(bars, fmt="%.0f", fontsize=7)
    ax.set_title("Revenue by Device Type (delivered jobs)")
    ax.set_xlabel("Device type")
    ax.set_ylabel("Revenue (Rs.)")
    ax.tick_params(axis="x", labelsize=8)


def draw_status_chart(ax, stats):
    """Horizontal bar chart: number of jobs in each status."""
    counts = stats["jobs_per_status"]
    total = max(counts.sum(), 1)                  # avoid dividing by zero
    bars = ax.barh(config.STATUSES, counts, color="#c07a3a")
    ax.bar_label(bars, labels=[f"{n} ({n / total * 100:.0f}%)" for n in counts],
                 fontsize=7, padding=3)
    ax.invert_yaxis()                 # first status at the top, like the workflow
    ax.set_xlim(0, max(counts.max(), 1) * 1.2)
    ax.set_title("Jobs by Status")
    ax.set_xlabel("Number of jobs")


def draw_turnaround_chart(ax, stats):
    """Histogram: turnaround time with average and target lines."""
    if stats["turnaround"].size > 0:
        bins = np.arange(0, stats["turnaround"].max() + 2) - 0.5
        ax.hist(stats["turnaround"], bins=bins, color="#6aa36f", edgecolor="black")
        ax.axvline(stats["tat_mean"], color="blue", linestyle="--",
                   label=f"Mean = {stats['tat_mean']:.1f} days")
        ax.axvline(config.SLA_DAYS, color="red", linestyle=":",
                   label=f"Target = {config.SLA_DAYS} days")
        ax.legend(fontsize=8)
    ax.set_title("Repair Turnaround Time")
    ax.set_xlabel("Days from received to delivered")
    ax.set_ylabel("Number of jobs")


def draw_monthly_chart(ax, stats):
    """Line chart: jobs per month with the fitted trend line."""
    x = np.arange(len(stats["months"]))
    ax.plot(x, stats["monthly_counts"], marker="o", label="Jobs received")
    if "trend_slope" in stats:
        trend = stats["trend_slope"] * x + stats["trend_intercept"]
        ax.plot(x, trend, linestyle="--", color="gray",
                label=f"Trend ({stats['trend_slope']:+.1f} jobs/month)")
        ax.plot(x[-1], stats["forecast"], marker="*", markersize=14, color="orange",
                linestyle="none", label=f"Expected for {stats['forecast_month']}")
        ax.legend(fontsize=8)
    ax.set_xticks(x, stats["months"], fontsize=8)
    ax.set_title("Jobs Received per Month")
    ax.set_xlabel("Month")
    ax.set_ylabel("Jobs")


# (file name, drawing function) for the four charts
CHARTS = [("chart_revenue_by_device.png", draw_revenue_chart),
          ("chart_status_distribution.png", draw_status_chart),
          ("chart_turnaround_histogram.png", draw_turnaround_chart),
          ("chart_monthly_jobs.png", draw_monthly_chart)]


def make_charts(stats, folder=config.OUTPUT_DIR):
    """Draw the four charts and save them as PNG files. Returns the file paths."""
    os.makedirs(folder, exist_ok=True)
    paths = []
    for name, draw in CHARTS:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        draw(ax, stats)
        fig.tight_layout()
        path = os.path.join(folder, name)
        fig.savefig(path, dpi=120)
        plt.close(fig)                # free memory
        paths.append(path)
    return paths
