"""
make_diagrams.py - Draws the program flowchart and the system/module
diagram as PNG images (docs/flowchart.png, docs/module_diagram.png).

Run from the project folder:   python docs/make_diagrams.py
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Ellipse

HERE = os.path.dirname(os.path.abspath(__file__))
FILL = {"process": "#dbe8f7", "io": "#e3f2de", "decision": "#fff2cc",
        "terminal": "#f4d6d6", "panel": "#f7f7f7"}


def box(ax, x, y, w, h, text, kind="process", size=9):
    """Draw a flowchart symbol centred at (x, y)."""
    if kind == "terminal":
        ax.add_patch(Ellipse((x, y), w, h, fc=FILL[kind], ec="black"))
    elif kind == "decision":
        ax.add_patch(Polygon([(x, y + h / 2), (x + w / 2, y), (x, y - h / 2),
                              (x - w / 2, y)], fc=FILL[kind], ec="black"))
    elif kind == "io":                                   # parallelogram
        s = 0.25
        ax.add_patch(Polygon([(x - w / 2 + s, y + h / 2), (x + w / 2 + s, y + h / 2),
                              (x + w / 2 - s, y - h / 2), (x - w / 2 - s, y - h / 2)],
                             fc=FILL[kind], ec="black"))
    else:
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                    boxstyle="round,pad=0.02", fc=FILL[kind], ec="black"))
    ax.text(x, y, text, ha="center", va="center", fontsize=size)


def arrow(ax, points, label=None, label_at=0, offset=(0.12, 0.08)):
    """Arrow through a list of (x, y) points; arrow head on the last one."""
    for (x1, y1), (x2, y2) in zip(points[:-2], points[1:-1]):
        ax.plot([x1, x2], [y1, y2], color="black", lw=1)
    ax.annotate("", xy=points[-1], xytext=points[-2],
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1))
    if label:
        x, y = points[label_at]
        ax.text(x + offset[0], y + offset[1], label, fontsize=8, fontweight="bold")


def flowchart():
    fig, ax = plt.subplots(figsize=(9, 13))
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0.5, 16)
    ax.axis("off")
    ax.set_title("ERSMS - Program Flowchart (main.py)", fontsize=13, fontweight="bold")

    cx = 4.0
    box(ax, cx, 15.2, 2.2, 0.8, "START", "terminal")
    box(ax, cx, 14.0, 4.2, 0.8, "Open database, create tables,\nload technicians from CSV")
    box(ax, cx, 12.8, 3.6, 0.7, "Display main menu (options 0-13)")
    box(ax, cx, 11.6, 3.2, 0.7, "Read user's choice", "io")
    box(ax, cx, 10.1, 2.8, 1.3, "Choice is a\nnumber 0-13?", "decision")
    box(ax, 7.9, 10.1, 2.4, 0.7, "Show error message")
    box(ax, cx, 8.4, 2.8, 1.3, "Choice = 0 ?", "decision")
    box(ax, 7.0, 8.4, 2.0, 0.7, "Close database")
    box(ax, 9.3, 8.4, 1.4, 0.7, "STOP", "terminal")
    box(ax, cx, 6.9, 3.8, 0.7, "Ask inputs for the chosen option", "io")
    box(ax, cx, 5.4, 2.8, 1.3, "Input valid?", "decision")
    box(ax, 7.9, 5.4, 2.6, 0.8, "Show what is wrong,\nask again ('q' cancels)")
    box(ax, cx, 3.85, 5.0, 0.9, "Process with business rules & algorithms\n"
        "(billing, technician assignment, status check,\ndata cleaning, statistics)")
    box(ax, cx, 2.65, 3.8, 0.7, "Save to / read from SQLite database")
    box(ax, cx, 1.5, 4.4, 0.7, "Show output: table / invoice / charts", "io")

    arrow(ax, [(cx, 14.8), (cx, 14.4)])
    arrow(ax, [(cx, 13.6), (cx, 13.15)])
    arrow(ax, [(cx, 12.45), (cx, 11.95)])
    arrow(ax, [(cx, 11.25), (cx, 10.75)])
    arrow(ax, [(cx + 1.4, 10.1), (6.7, 10.1)], "No", 0, (0.1, 0.1))
    arrow(ax, [(7.9, 10.45), (7.9, 12.8), (cx + 1.8, 12.8)])
    arrow(ax, [(cx, 9.45), (cx, 9.05)], "Yes", 0, (0.12, -0.25))
    arrow(ax, [(cx + 1.4, 8.4), (6.0, 8.4)], "Yes", 0, (0.1, 0.1))
    arrow(ax, [(8.0, 8.4), (8.6, 8.4)])
    arrow(ax, [(cx, 7.75), (cx, 7.25)], "No", 0, (0.12, -0.25))
    arrow(ax, [(cx, 6.55), (cx, 6.05)])
    arrow(ax, [(cx + 1.4, 5.4), (6.6, 5.4)], "No", 0, (0.1, 0.1))
    arrow(ax, [(7.9, 5.8), (7.9, 6.9), (cx + 2.15, 6.9)])
    arrow(ax, [(cx, 4.75), (cx, 4.3)], "Yes", 0, (0.12, -0.25))
    arrow(ax, [(cx, 3.4), (cx, 3.0)])
    arrow(ax, [(cx, 2.3), (cx, 1.85)])
    arrow(ax, [(cx - 2.2, 1.5), (0.5, 1.5), (0.5, 12.8), (cx - 1.8, 12.8)],
          "back to menu", 1, (0.1, 4.5))

    path = os.path.join(HERE, "flowchart.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def module_diagram():
    fig, ax = plt.subplots(figsize=(15, 8.5))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 9)
    ax.axis("off")
    ax.set_title("ERSMS - System / Module Diagram (Inputs -> Processing -> Outputs)",
                 fontsize=14, fontweight="bold")

    # three panels
    for x, w, title in ((0.2, 3.3, "INPUTS"), (3.9, 7.1, "PROCESSING (Python modules)"),
                        (11.4, 3.4, "OUTPUTS")):
        ax.add_patch(FancyBboxPatch((x, 0.3), w, 8.0, boxstyle="round,pad=0.05",
                                    fc=FILL["panel"], ec="gray", lw=1.5))
        ax.text(x + w / 2, 8.0, title, ha="center", fontsize=11, fontweight="bold")

    inputs = ["Keyboard input\n(menu choices, customer,\ndevice, parts, status)",
              "data/sample_jobs.csv\n(job records to import)",
              "data/technicians.csv\n(technician list)",
              "ersms/config.py\n(rates, GST, limits)",
              "data/schema.sql\n(table definitions)"]
    for i, text in enumerate(inputs):
        box(ax, 1.85, 7.0 - i * 1.45, 2.4, 1.1, text, "io", 8)

    outputs = ["Console tables,\nmessages & findings",
               "output/invoice_JOBxxxx.txt",
               "output/jobs_export.csv\noutput/rejected_rows.csv",
               "output/chart_*.png\n(4 charts)",
               "data/ersms.db\n(SQLite database)"]
    for i, text in enumerate(outputs):
        box(ax, 13.1, 7.0 - i * 1.45, 2.5, 1.1, text, "io", 8)

    cx = 7.45
    box(ax, cx, 7.15, 4.6, 0.8, "main.py\nmenu, asks questions, shows results", size=9)
    box(ax, cx, 5.95, 4.6, 0.8, "services.py\ncomplete operations (register job, bill, import ...)",
        size=9)

    # helper modules, grouped in one dashed box
    ax.add_patch(FancyBboxPatch((4.25, 1.95), 6.4, 3.15, boxstyle="round,pad=0.03",
                                fc="white", ec="gray", ls="--"))
    ax.text(cx, 4.85, "Helper modules (called by main.py and services.py)",
            ha="center", fontsize=8, style="italic")
    modules = [(5.35, 4.0, "validation.py\ncheck inputs"),
               (cx, 4.0, "scheduler.py\nassign, queue,\nstatus, dates"),
               (9.55, 4.0, "billing.py\ncost + GST\n(NumPy)"),
               (5.35, 2.65, "data_io.py\nCSV read, clean,\nexport"),
               (cx, 2.65, "analytics.py\nstatistics,\ntrend, charts"),
               (9.55, 2.65, "display.py\ntext tables")]
    for x, y, text in modules:
        box(ax, x, y, 1.9, 1.05, text, size=8)
    box(ax, cx, 1.0, 4.6, 0.7, "database.py  -  SQL queries (sqlite3)", size=9)

    arrow(ax, [(cx, 6.75), (cx, 6.35)])
    arrow(ax, [(cx, 5.55), (cx, 5.15)])
    arrow(ax, [(cx, 1.92), (cx, 1.35)])
    for x_from, x_to in ((3.1, 3.85), (11.05, 11.65)):
        ax.annotate("", xy=(x_to, 4.3), xytext=(x_from, 4.3),
                    arrowprops=dict(arrowstyle="simple", fc="#7da7d9", ec="none",
                                    mutation_scale=40))

    path = os.path.join(HERE, "module_diagram.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def entity(ax, x, top, width, name, fields):
    """Draw a table as an ER entity: name bar on top, one line per column.
    Returns a dict with the box edges, used to attach relationship lines."""
    row_h = 0.34
    height = row_h * (len(fields) + 1)
    ax.add_patch(FancyBboxPatch((x, top - height), width, height,
                                boxstyle="square,pad=0", fc="white", ec="black", lw=1.2))
    ax.add_patch(FancyBboxPatch((x, top - row_h), width, row_h,
                                boxstyle="square,pad=0", fc="#1f4e79", ec="black", lw=1.2))
    ax.text(x + width / 2, top - row_h / 2, name, ha="center", va="center",
            color="white", fontsize=10, fontweight="bold")
    for i, (key, column) in enumerate(fields, start=1):
        y = top - row_h * i - row_h / 2
        if key:
            ax.text(x + 0.12, y, key, va="center", fontsize=7.5, fontweight="bold",
                    color="#b03030" if key == "PK" else "#2f6f2f")
        ax.text(x + 0.62, y, column, va="center", fontsize=8,
                fontweight="bold" if key == "PK" else "normal")
    return {"left": x, "right": x + width, "top": top, "bottom": top - height,
            "cx": x + width / 2}


def relation(ax, p1, p2, label, card1, card2, mid=None):
    """Relationship line from p1 to p2 with a diamond and cardinalities."""
    xs, ys = zip(p1, p2)
    ax.plot(xs, ys, color="black", lw=1)
    mx, my = mid or ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
    ax.add_patch(Polygon([(mx, my + 0.32), (mx + 0.75, my), (mx, my - 0.32), (mx - 0.75, my)],
                         fc=FILL["decision"], ec="black", zorder=3))
    ax.text(mx, my, label, ha="center", va="center", fontsize=8, zorder=4)
    for (x, y), card, (ox, oy) in ((p1, card1, (0.1, 0.1)), (p2, card2, (-0.3, 0.1))):
        ax.text(x + ox, y + oy, card, fontsize=10, fontweight="bold", color="#b03030")


def er_diagram():
    fig, ax = plt.subplots(figsize=(15, 9.5))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 9.5)
    ax.axis("off")
    ax.set_title("ERSMS - Entity-Relationship Diagram (SQLite database ersms.db)",
                 fontsize=14, fontweight="bold")

    cust = entity(ax, 0.3, 8.6, 3.2, "customers", [
        ("PK", "customer_id  INTEGER"), ("", "name  TEXT"),
        ("UQ", "phone  TEXT(10)"), ("", "email  TEXT"), ("", "created_on  TEXT")])
    tech = entity(ax, 11.5, 8.6, 3.2, "technicians", [
        ("PK", "technician_id  INTEGER"), ("", "name  TEXT"), ("", "skills  TEXT"),
        ("", "experience_years  INTEGER"), ("", "active  INTEGER")])
    job = entity(ax, 5.6, 9.0, 3.8, "repair_jobs", [
        ("PK", "job_id  INTEGER"), ("UQ", "job_ref  TEXT"),
        ("FK", "customer_id  INTEGER"), ("FK", "technician_id  INTEGER"),
        ("", "device_type  TEXT"), ("", "brand  TEXT"), ("", "model  TEXT"),
        ("", "issue  TEXT"), ("", "priority  TEXT"), ("", "under_warranty  INTEGER"),
        ("", "status  TEXT"), ("", "received_date  TEXT"), ("", "expected_date  TEXT"),
        ("", "delivered_date  TEXT"), ("", "labour_hours  REAL"),
        ("", "discount_percent  REAL"), ("", "total_amount  REAL")])
    parts = entity(ax, 0.3, 4.0, 3.4, "job_parts", [
        ("PK", "part_line_id  INTEGER"), ("FK", "job_id  INTEGER"),
        ("", "part_name  TEXT"), ("", "quantity  INTEGER"), ("", "unit_price  REAL")])
    hist = entity(ax, 11.3, 4.0, 3.4, "status_history", [
        ("PK", "history_id  INTEGER"), ("FK", "job_id  INTEGER"),
        ("", "old_status  TEXT"), ("", "new_status  TEXT"), ("", "changed_on  TEXT")])

    relation(ax, (cust["right"], 7.5), (job["left"], 7.5), "places", "1", "N")
    relation(ax, (job["right"], 7.5), (tech["left"], 7.5), "handles", "N", "1")
    relation(ax, (parts["right"], 3.3), (job["left"], 3.3), "uses", "N", "1")
    relation(ax, (job["right"], 3.3), (hist["left"], 3.3), "logs", "1", "N")

    ax.text(0.3, 0.35, "PK = primary key   FK = foreign key   UQ = unique.   "
            "A technician may handle many jobs; a job may be unassigned "
            "(technician_id NULL).   Deleting a job deletes its parts and history "
            "(ON DELETE CASCADE).", fontsize=8.5, style="italic")
    path = os.path.join(HERE, "er_diagram.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


if __name__ == "__main__":
    print(flowchart())
    print(module_diagram())
    print(er_diagram())
