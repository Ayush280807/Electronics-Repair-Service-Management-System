"""
gui.py - Graphical user interface (Tkinter) for ERSMS.

Run:   py gui.py            (or:  py main.py --gui)

The window has five tabs:
  Dashboard   - key figures, 4 live charts, findings, device x status matrix
  Repair Jobs - list/filter jobs; new job, status, parts, labour, invoice
  Customers   - add and search customers
  Work Queue  - technician workload and the priority work queue
  Data        - CSV import (with cleaning report), export, reset

The GUI contains no business rules of its own. Every button calls the same
functions in services.py, validation.py and analytics.py as the text menu
(main.py), so both interfaces always behave the same way.
"""

import os
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from ersms import (analytics, config, data_io, database, scheduler, services,
                   validation)

MONO_FONT = ("Consolas", 10)
STATUS_COLOURS = {"Received": "#fff6d5", "Diagnosing": "#ffe6c7",
                  "Repairing": "#ffd6d6", "Ready": "#d9f2d9",
                  "Delivered": "#ececec", "Cancelled": "#eadcf0"}


# ---------------------------------------------------------------------------
# Small reusable helpers
# ---------------------------------------------------------------------------
def make_tree(parent, columns, widths, height=12):
    """A table (ttk.Treeview) with a scrollbar. Returns (frame, tree)."""
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    for column, width in zip(columns, widths):
        tree.heading(column, text=column)
        tree.column(column, width=width, minwidth=40, anchor="w")
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    return frame, tree


def show_value(value):
    """How a value is written in a table cell."""
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return value


def fill_tree(tree, rows, ids=None, tags=None):
    """Replace all rows of a table. ids = row identifiers, tags = colour tags."""
    tree.delete(*tree.get_children())
    for i, row in enumerate(rows):
        tree.insert("", "end", iid=str(ids[i]) if ids else None,
                    values=[show_value(v) for v in row],
                    tags=(tags[i],) if tags else ())


class FormDialog(tk.Toplevel):
    """A small pop-up form.

    fields    : list of (key, label, kind, options, default)
                kind is "entry", "combo" (drop-down) or "check" (tick box)
    on_submit : function(values) that validates and saves the data.
                If it raises ValueError, the message is shown and the form
                stays open so the user can correct the input.
    """

    def __init__(self, parent, title, fields, on_submit, intro=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.on_submit = on_submit
        self.vars = {}

        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        row = 0
        if intro:
            ttk.Label(body, text=intro, foreground="#444").grid(
                row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            row = 1
        first_widget = None
        for key, label, kind, options, default in fields:
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w",
                                             padx=(0, 10), pady=3)
            if kind == "check":
                var = tk.BooleanVar(value=bool(default))
                widget = ttk.Checkbutton(body, variable=var)
            elif kind == "combo":
                var = tk.StringVar(value=default if default is not None else options[0])
                widget = ttk.Combobox(body, textvariable=var, values=list(options),
                                      state="readonly", width=30)
            else:
                var = tk.StringVar(value="" if default is None else str(default))
                widget = ttk.Entry(body, textvariable=var, width=33)
            widget.grid(row=row, column=1, sticky="w", pady=3)
            first_widget = first_widget or widget
            self.vars[key] = var
            row += 1

        buttons = ttk.Frame(body)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Save", command=self.submit).pack(side="right", padx=6)
        self.bind("<Return>", self.submit)
        self.bind("<Escape>", lambda event: self.destroy())
        self.grab_set()                       # block the main window meanwhile
        if first_widget:
            first_widget.focus_set()

    def submit(self, event=None):
        values = {key: var.get() for key, var in self.vars.items()}
        try:
            self.on_submit(values)
        except ValueError as err:
            messagebox.showerror("Please correct the input", str(err), parent=self)
            return
        self.destroy()


class TextWindow(tk.Toplevel):
    """Read-only window showing lines of text (invoice, job details)."""

    def __init__(self, parent, title, lines, file_path=None):
        super().__init__(parent)
        self.title(title)
        text = tk.Text(self, font=MONO_FONT, width=72, height=min(len(lines) + 2, 40),
                       padx=10, pady=10)
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")
        text.pack(fill="both", expand=True)
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="right")
        if file_path:
            ttk.Label(bar, text=f"Saved: {file_path}").pack(side="left")
            if hasattr(os, "startfile"):          # Windows only
                ttk.Button(bar, text="Open file",
                           command=lambda: os.startfile(file_path)).pack(side="right", padx=6)


# ---------------------------------------------------------------------------
# Tab 1: Dashboard
# ---------------------------------------------------------------------------
class DashboardTab(ttk.Frame):
    TITLE = "  Dashboard  "
    CARDS = [("total", "Total jobs"), ("open", "Open jobs"),
             ("revenue", "Revenue (Rs.)"), ("avg", "Avg. turnaround"),
             ("ontime", f"Done within {config.SLA_DAYS} days")]

    def __init__(self, app):
        super().__init__(app.notebook, padding=8)
        self.app = app

        # key figure "cards"
        cards = ttk.Frame(self)
        cards.pack(fill="x")
        self.card_vars = {}
        for key, caption in self.CARDS:
            card = tk.Frame(cards, bg="#eef3fa", bd=1, relief="solid", padx=14, pady=6)
            card.pack(side="left", fill="x", expand=True, padx=4)
            var = tk.StringVar(value="-")
            tk.Label(card, textvariable=var, bg="#eef3fa", fg="#1f4e79",
                     font=("Segoe UI", 18, "bold")).pack()
            tk.Label(card, text=caption, bg="#eef3fa", fg="#555").pack()
            self.card_vars[key] = var

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(8, 0))

        # left: four charts drawn by analytics.CHARTS functions
        self.figure = Figure(figsize=(7.6, 4.6), dpi=90, layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, master=body)
        self.canvas.get_tk_widget().pack(side="left", fill="both", expand=True)

        # right: findings + device x status matrix + buttons
        side = ttk.Frame(body, width=380)
        side.pack(side="right", fill="y", padx=(8, 0))
        buttons = ttk.Frame(side)
        buttons.pack(fill="x", pady=(0, 8))
        ttk.Button(buttons, text="Refresh", command=self.refresh).pack(side="left")
        ttk.Button(buttons, text="Save charts as PNG",
                   command=self.save_charts).pack(side="left", padx=6)
        ttk.Label(side, text="Findings", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.findings = tk.Text(side, width=46, height=11, wrap="word",
                                font=("Segoe UI", 9), padx=6, pady=6)
        self.findings.pack(fill="x")
        ttk.Label(side, text="Jobs: device x status (count matrix)",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10, 0))
        short = ["Rec", "Diag", "Rep", "Ready", "Deliv", "Canc"]
        frame, self.matrix = make_tree(side, ["Device"] + short + ["Total"],
                                       [78] + [42] * 6 + [44], height=7)
        frame.pack(fill="x")

    def refresh(self):
        stats = analytics.compute_statistics(database.list_jobs(self.app.conn))
        self.stats = stats
        open_jobs = sum(int(stats["jobs_per_status"][config.STATUSES.index(s)])
                        for s in config.OPEN_STATUSES)
        self.card_vars["total"].set(stats["total_jobs"])
        self.card_vars["open"].set(open_jobs)
        self.card_vars["revenue"].set(f"{stats['total_revenue']:,.0f}")
        self.card_vars["avg"].set(f"{stats['tat_mean']:.1f} days" if "tat_mean" in stats else "-")
        self.card_vars["ontime"].set(f"{stats['on_time_percent']:.0f} %"
                                     if "on_time_percent" in stats else "-")

        self.figure.clear()
        if stats["total_jobs"] == 0:
            self.figure.text(0.5, 0.5, "No jobs yet.\nUse the Data tab to load sample data.",
                             ha="center", va="center", fontsize=14)
        else:
            axes = self.figure.subplots(2, 2)
            for ax, (_, draw) in zip(axes.flat, analytics.CHARTS):
                draw(ax, stats)
        self.canvas.draw_idle()

        self.findings.configure(state="normal")
        self.findings.delete("1.0", "end")
        for note in analytics.interpret(stats):
            self.findings.insert("end", "• " + note + "\n\n")
        self.findings.configure(state="disabled")

        rows = [[device] + [int(n) for n in stats["status_matrix"][i]]
                + [int(stats["jobs_per_device"][i])]
                for i, device in enumerate(config.DEVICE_TYPES)]
        rows.append(["TOTAL"] + [int(n) for n in stats["jobs_per_status"]]
                    + [stats["total_jobs"]])
        fill_tree(self.matrix, rows)

    def save_charts(self):
        if self.stats["total_jobs"] == 0:
            messagebox.showinfo("No data", "There are no jobs to chart yet.")
            return
        paths = analytics.make_charts(self.stats)
        self.app.set_status(f"{len(paths)} charts saved in {config.OUTPUT_DIR}")
        messagebox.showinfo("Charts saved", "\n".join(paths))


# ---------------------------------------------------------------------------
# Tab 2: Repair jobs
# ---------------------------------------------------------------------------
class JobsTab(ttk.Frame):
    TITLE = "  Repair Jobs  "
    COLUMNS = ["Job", "Customer", "Phone", "Device", "Brand", "Priority", "Status",
               "Technician", "Received", "Expected", "Total (Rs.)"]
    WIDTHS = [70, 130, 95, 85, 80, 65, 85, 100, 85, 85, 90]

    def __init__(self, app):
        super().__init__(app.notebook, padding=8)
        self.app = app

        filters = ttk.Frame(self)
        filters.pack(fill="x")
        ttk.Label(filters, text="Status:").pack(side="left")
        self.status_var = tk.StringVar(value="All")
        status_box = ttk.Combobox(filters, textvariable=self.status_var, state="readonly",
                                  values=["All", "Open jobs"] + list(config.STATUSES),
                                  width=12)
        status_box.pack(side="left", padx=(4, 14))
        status_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(filters, text="Search (job, name or phone):").pack(side="left")
        self.search_var = tk.StringVar()
        search = ttk.Entry(filters, textvariable=self.search_var, width=24)
        search.pack(side="left", padx=4)
        search.bind("<KeyRelease>", lambda e: self.refresh())
        ttk.Button(filters, text="Clear", command=self.clear_filters).pack(side="left")
        self.count_var = tk.StringVar()
        ttk.Label(filters, textvariable=self.count_var).pack(side="right")

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=8)
        for text, command in (("+ New job", self.new_job), ("Details", self.details),
                              ("Update status", self.update_status),
                              ("Add part", self.add_part),
                              ("Labour / discount", self.labour_discount),
                              ("Invoice", self.invoice)):
            ttk.Button(actions, text=text, command=command).pack(side="left", padx=(0, 6))

        legend = ttk.Frame(self)
        legend.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Label(legend, text="Row colour = status:").pack(side="left")
        for status, colour in STATUS_COLOURS.items():
            tk.Label(legend, text=status, bg=colour, padx=6).pack(side="left", padx=2)
        ttk.Label(legend, text="   (newest job first; double-click a row for details)"
                  ).pack(side="left")

        frame, self.tree = make_tree(self, self.COLUMNS, self.WIDTHS, height=20)
        frame.pack(fill="both", expand=True)
        for status, colour in STATUS_COLOURS.items():
            self.tree.tag_configure(status, background=colour)
        self.tree.bind("<Double-1>", lambda e: self.details())

    # ----- list -----
    def clear_filters(self):
        self.status_var.set("All")
        self.search_var.set("")
        self.refresh()

    def refresh(self):
        choice = self.status_var.get()
        jobs = database.list_jobs(self.app.conn,
                                  choice if choice in config.STATUSES else None)
        if choice == "Open jobs":
            jobs = [j for j in jobs if j["status"] in config.OPEN_STATUSES]
        term = self.search_var.get().strip().lower()
        if term:
            jobs = [j for j in jobs if term in j["job_ref"].lower()
                    or term in j["customer_name"].lower() or term in j["customer_phone"]]
        jobs = list(reversed(jobs))                    # newest job at the top
        rows = [(j["job_ref"], j["customer_name"], j["customer_phone"], j["device_type"],
                 j["brand"], j["priority"], j["status"], j["technician_name"],
                 j["received_date"], j["expected_date"], j["total_amount"]) for j in jobs]
        fill_tree(self.tree, rows, ids=[j["job_id"] for j in jobs],
                  tags=[j["status"] for j in jobs])
        self.count_var.set(f"{len(jobs)} job(s)")

    def selected_job(self):
        """The job highlighted in the table, or None (with a message)."""
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("No job selected", "Click a job in the list first.")
            return None
        return database.get_job(self.app.conn, int(selection[0]))

    def reselect(self, job_id):
        """After refreshing, highlight the same job again."""
        if self.tree.exists(str(job_id)):
            self.tree.selection_set(str(job_id))
            self.tree.see(str(job_id))

    # ----- actions -----
    def new_job(self):
        conn = self.app.conn

        def save(v):
            # validate everything first, then save (so nothing half-saved)
            phone = validation.validate_phone(v["phone"])
            customer = database.get_customer_by_phone(conn, phone)
            name = None if customer else validation.validate_name(v["name"])
            device = validation.validate_device_type(v["device"])
            brand = validation.validate_text(v["brand"], 2, 30, "Brand").title()
            model = validation.validate_text(v["model"], 0, 40, "Model") or None
            issue = validation.validate_text(v["issue"], 3, 200, "Problem")
            priority = validation.validate_choice(v["priority"], config.PRIORITIES)

            customer_id = (customer["customer_id"] if customer
                           else database.add_customer(conn, name, phone))
            job_id, tech, expected = services.register_job(
                conn, customer_id, device, brand, model, issue, priority, v["warranty"])
            job = database.get_job(conn, job_id)
            tech_text = (f"{tech['name']} ({tech['experience_years']} yrs)" if tech
                         else "none free - job left unassigned")
            messagebox.showinfo("Job registered",
                                f"Job {job['job_ref']} registered for {job['customer_name']}.\n\n"
                                f"Technician: {tech_text}\nExpected ready: {expected}")
            self.app.data_changed(f"Job {job['job_ref']} registered")
            self.reselect(job_id)

        FormDialog(self, "Register new repair job", [
            ("phone", "Customer mobile *", "entry", None, ""),
            ("name", "Customer name (new only)", "entry", None, ""),
            ("device", "Device type *", "combo", config.DEVICE_TYPES, None),
            ("brand", "Brand *", "entry", None, ""),
            ("model", "Model", "entry", None, ""),
            ("issue", "Problem *", "entry", None, ""),
            ("priority", "Priority", "combo", config.PRIORITIES, "Normal"),
            ("warranty", "Under warranty", "check", None, False),
        ], save, intro="If the phone number is already registered, the name is not needed.")

    def details(self):
        job = self.selected_job()
        if not job:
            return
        conn = self.app.conn
        lines = [f"JOB {job['job_ref']}", "=" * 60]
        for label, value in (("Customer", f"{job['customer_name']} ({job['customer_phone']})"),
                             ("Device", f"{job['device_type']} - {job['brand']} {job['model'] or ''}"),
                             ("Problem", job["issue"]), ("Priority", job["priority"]),
                             ("Warranty", "Yes" if job["under_warranty"] else "No"),
                             ("Status", job["status"]),
                             ("Technician", job["technician_name"] or "unassigned"),
                             ("Received", job["received_date"]),
                             ("Expected", job["expected_date"]),
                             ("Delivered", job["delivered_date"] or "-"),
                             ("Labour hours", job["labour_hours"]),
                             ("Discount %", job["discount_percent"])):
            lines.append(f"{label:<14}: {value}")
        _, _, bill = services.bill_for_job(conn, job["job_id"])
        lines.append(f"{'Bill (now)':<14}: Rs. {bill['grand_total']:,.2f}")
        lines += ["", "PARTS USED", "-" * 60]
        parts = database.get_parts(conn, job["job_id"])
        lines += [f"{p['part_name'][:34]:<35}{p['quantity']:>4} x {p['unit_price']:>10,.2f}"
                  for p in parts] or ["(none)"]
        lines += ["", "STATUS HISTORY", "-" * 60]
        lines += [f"{h['changed_on']}   {h['old_status'] or 'new':<11} -> {h['new_status']}"
                  for h in database.get_status_history(conn, job["job_id"])]
        TextWindow(self, f"Job {job['job_ref']}", lines)

    def update_status(self):
        job = self.selected_job()
        if not job:
            return
        allowed = config.STATUS_FLOW[job["status"]]
        if not allowed:
            messagebox.showinfo("Job closed", f"{job['job_ref']} is {job['status']}. "
                                              "Its status cannot change any more.")
            return

        def save(v):
            fields = services.change_status(self.app.conn, job["job_id"], v["status"])
            message = f"{job['job_ref']}: {job['status']} -> {v['status']}"
            if "total_amount" in fields:
                message += f"  (final bill Rs. {fields['total_amount']:,.2f})"
            self.app.data_changed(message)
            self.reselect(job["job_id"])

        FormDialog(self, f"Update status - {job['job_ref']}",
                   [("status", "New status", "combo", allowed, None)], save,
                   intro=f"Current status: {job['status']}.  Only the next allowed "
                         "steps are offered.")

    def add_part(self):
        job = self.selected_job()
        if not job:
            return

        def save(v):
            name = validation.validate_text(v["part"], 2, 40, "Part name")
            qty = validation.validate_int(v["qty"], 1, config.MAX_PART_QUANTITY, "Quantity")
            price = validation.validate_number(v["price"], 0, config.MAX_UNIT_PRICE,
                                               "Unit price")
            services.add_part_to_job(self.app.conn, job["job_id"], name, qty, price)
            self.app.data_changed(f"{qty} x {name} added to {job['job_ref']}")
            self.reselect(job["job_id"])

        FormDialog(self, f"Add part - {job['job_ref']}", [
            ("part", "Part name", "entry", None, ""),
            ("qty", "Quantity", "entry", None, 1),
            ("price", "Unit price (Rs.)", "entry", None, ""),
        ], save)

    def labour_discount(self):
        job = self.selected_job()
        if not job:
            return

        def save(v):
            hours = validation.validate_number(v["hours"], 0, config.MAX_LABOUR_HOURS,
                                               "Labour hours")
            discount = validation.validate_number(v["discount"], 0,
                                                  config.MAX_DISCOUNT_PERCENT, "Discount")
            services.set_labour_and_discount(self.app.conn, job["job_id"], hours, discount)
            _, _, bill = services.bill_for_job(self.app.conn, job["job_id"])
            self.app.data_changed(f"{job['job_ref']} updated - estimated total "
                                  f"Rs. {bill['grand_total']:,.2f}")
            self.reselect(job["job_id"])

        FormDialog(self, f"Labour and discount - {job['job_ref']}", [
            ("hours", f"Labour hours (0-{config.MAX_LABOUR_HOURS:g})", "entry", None,
             job["labour_hours"]),
            ("discount", f"Discount % (0-{config.MAX_DISCOUNT_PERCENT:g})", "entry", None,
             job["discount_percent"]),
        ], save, intro=f"Labour rate for {job['device_type']}: "
                       f"Rs. {config.LABOUR_RATE[job['device_type']]:g} per hour")

    def invoice(self):
        job = self.selected_job()
        if not job:
            return
        path, lines = services.save_invoice(self.app.conn, job["job_id"])
        self.app.set_status(f"Invoice saved to {path}")
        TextWindow(self, f"Invoice {job['job_ref']}", lines, path)


# ---------------------------------------------------------------------------
# Tab 3: Customers
# ---------------------------------------------------------------------------
class CustomersTab(ttk.Frame):
    TITLE = "  Customers  "

    def __init__(self, app):
        super().__init__(app.notebook, padding=8)
        self.app = app

        form = ttk.LabelFrame(self, text="Add new customer", padding=12)
        form.pack(side="left", fill="y", padx=(0, 10))
        self.form_vars = {}
        for row, (key, label) in enumerate((("name", "Name *"), ("phone", "Mobile *"),
                                            ("email", "E-mail"))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=4)
            var = tk.StringVar()
            ttk.Entry(form, textvariable=var, width=26).grid(row=row, column=1, pady=4,
                                                             padx=(6, 0))
            self.form_vars[key] = var
        ttk.Button(form, text="Add customer", command=self.add_customer).grid(
            row=3, column=1, sticky="e", pady=(10, 0))
        ttk.Label(form, text="* required\n\nPhone: 10 digits starting with\n"
                             "6-9 (+91 or a leading 0 is\nremoved automatically).",
                  foreground="#555").grid(row=4, column=0, columnspan=2, sticky="w",
                                          pady=(16, 0))

        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True)
        top = ttk.Frame(right)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Search name or phone:").pack(side="left")
        self.search_var = tk.StringVar()
        search = ttk.Entry(top, textvariable=self.search_var, width=28)
        search.pack(side="left", padx=6)
        search.bind("<KeyRelease>", lambda e: self.refresh())
        ttk.Label(top, text="(double-click a customer to see their jobs)",
                  foreground="#555").pack(side="left")
        frame, self.tree = make_tree(right, ["ID", "Name", "Phone", "E-mail", "Since", "Jobs"],
                                     [50, 170, 110, 190, 100, 60], height=22)
        frame.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self.show_jobs)

    def refresh(self):
        rows = database.search_customers(self.app.conn, self.search_var.get().strip())
        fill_tree(self.tree, [(r["customer_id"], r["name"], r["phone"], r["email"],
                               r["created_on"], r["jobs"]) for r in rows],
                  ids=[r["customer_id"] for r in rows])

    def add_customer(self):
        try:
            name = validation.validate_name(self.form_vars["name"].get())
            phone = validation.validate_phone(self.form_vars["phone"].get())
            email = validation.validate_email(self.form_vars["email"].get())
            customer_id = database.add_customer(self.app.conn, name, phone, email)
        except ValueError as err:
            messagebox.showerror("Please correct the input", str(err))
            return
        for var in self.form_vars.values():
            var.set("")
        self.app.data_changed(f"Customer {name} saved with ID {customer_id}")

    def show_jobs(self, event=None):
        selection = self.tree.selection()
        if not selection:
            return
        phone = self.tree.item(selection[0], "values")[2]
        self.app.jobs_tab.status_var.set("All")
        self.app.jobs_tab.search_var.set(phone)
        self.app.notebook.select(self.app.jobs_tab)


# ---------------------------------------------------------------------------
# Tab 4: Work queue
# ---------------------------------------------------------------------------
class QueueTab(ttk.Frame):
    TITLE = "  Work Queue  "

    def __init__(self, app):
        super().__init__(app.notebook, padding=8)
        self.app = app
        ttk.Label(self, text="Technician workload", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        frame, self.techs = make_tree(
            self, ["ID", "Technician", "Skills", "Experience (yrs)", "Open jobs", "Free slots"],
            [50, 150, 260, 120, 90, 90], height=6)
        frame.pack(fill="x", pady=(2, 12))

        ttk.Label(self, text="Work queue - highest priority score first",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(self, text=f"Score = priority weight (Low 1, Normal 2, Urgent 3) x "
                             f"{config.PRIORITY_POINTS} + days waiting.  "
                             "Ready, delivered and cancelled jobs are not in the queue.",
                  foreground="#555").pack(anchor="w")
        ttk.Label(self, text="Red rows are past their expected ready date.",
                  foreground="#555").pack(side="bottom", anchor="w", pady=(4, 0))
        frame, self.queue = make_tree(
            self, ["Rank", "Job", "Device", "Priority", "Status", "Days waiting", "Score",
                   "Technician", "Expected"],
            [50, 80, 100, 80, 100, 100, 60, 140, 100], height=14)
        frame.pack(fill="both", expand=True, pady=(2, 0))
        self.queue.tag_configure("late", background="#ffd6d6")

    def refresh(self):
        conn = self.app.conn
        workload = database.open_job_counts(conn)
        techs = database.list_technicians(conn)
        fill_tree(self.techs, [
            (t["technician_id"], t["name"], t["skills"].replace(",", ", "),
             t["experience_years"], workload.get(t["technician_id"], 0),
             config.MAX_JOBS_PER_TECHNICIAN - workload.get(t["technician_id"], 0))
            for t in techs])

        today = date.today()
        queue = scheduler.priority_queue(database.list_jobs(conn), today)
        rows, tags = [], []
        for rank, (score, j) in enumerate(queue, start=1):
            rows.append((rank, j["job_ref"], j["device_type"], j["priority"], j["status"],
                         (today - data_io.to_date(j["received_date"])).days, score,
                         j["technician_name"], j["expected_date"]))
            late = j["expected_date"] and j["expected_date"] < today.strftime(config.DATE_FORMAT)
            tags.append("late" if late else "")
        fill_tree(self.queue, rows, tags=tags)


# ---------------------------------------------------------------------------
# Tab 5: Data import / export
# ---------------------------------------------------------------------------
class DataTab(ttk.Frame):
    TITLE = "  Data (Import / Export)  "

    def __init__(self, app):
        super().__init__(app.notebook, padding=10)
        self.app = app

        box = ttk.LabelFrame(self, text="Import jobs from a CSV file (with data cleaning)",
                             padding=10)
        box.pack(fill="x")
        self.path_var = tk.StringVar(value=config.SAMPLE_JOBS_CSV)
        ttk.Entry(box, textvariable=self.path_var, width=90).pack(side="left", fill="x",
                                                                   expand=True)
        ttk.Button(box, text="Browse...", command=self.browse).pack(side="left", padx=6)
        ttk.Button(box, text="Import", command=self.import_csv).pack(side="left")

        row = ttk.Frame(self)
        row.pack(fill="x", pady=10)
        ttk.Button(row, text="Export all jobs to CSV",
                   command=self.export_csv).pack(side="left")
        ttk.Button(row, text="Reset database & load sample data",
                   command=self.app.load_sample_data).pack(side="left", padx=8)
        ttk.Button(row, text="Open output folder",
                   command=self.open_output).pack(side="left")

        ttk.Label(self, text="Report", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        holder = ttk.Frame(self)
        holder.pack(fill="both", expand=True)
        self.report = tk.Text(holder, font=MONO_FONT, height=20, padx=8, pady=8)
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=self.report.yview)
        self.report.configure(yscrollcommand=scrollbar.set)
        self.report.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.show_report(["Choose a CSV file and press Import.",
                          "Required columns: customer_name, phone, device_type, issue, "
                          "received_date.",
                          "Rows that break a rule are rejected with the reason; missing "
                          "optional values are filled."])

    def refresh(self):
        pass                                   # nothing to reload on this tab

    def show_report(self, lines):
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        self.report.insert("1.0", "\n".join(lines))
        self.report.configure(state="disabled")

    def browse(self):
        path = filedialog.askopenfilename(title="Choose a jobs CSV file",
                                          initialdir=config.DATA_DIR,
                                          filetypes=[("CSV files", "*.csv"),
                                                     ("All files", "*.*")])
        if path:
            self.path_var.set(path)

    def import_csv(self):
        rejected_path = os.path.join(config.OUTPUT_DIR, "rejected_rows.csv")
        try:
            summary = services.import_jobs_from_csv(self.app.conn, self.path_var.get(),
                                                    rejected_path=rejected_path)
        except (FileNotFoundError, ValueError) as err:
            messagebox.showerror("Import failed", str(err))
            return
        self.show_report(import_report(summary, rejected_path))
        self.app.data_changed(f"Imported {summary['imported']} jobs, "
                              f"rejected {len(summary['rejected'])}")

    def export_csv(self):
        path = os.path.join(config.OUTPUT_DIR, "jobs_export.csv")
        n = data_io.export_jobs(database.list_jobs(self.app.conn), path,
                                database.all_parts_totals(self.app.conn))
        self.app.set_status(f"{n} jobs exported to {path}")
        messagebox.showinfo("Export finished", f"{n} jobs written to:\n{path}")

    def open_output(self):
        os.makedirs(config.OUTPUT_DIR, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(config.OUTPUT_DIR)
        else:
            messagebox.showinfo("Output folder", config.OUTPUT_DIR)


def import_report(summary, rejected_path):
    """Lines of text describing what the CSV import did."""
    lines = [f"Rows read      : {summary['read']}",
             f"Rows imported  : {summary['imported']}",
             f"Rows rejected  : {len(summary['rejected'])}", ""]
    if summary["filled"]:
        lines.append("Cleaning applied:")
        for column, n in sorted(summary["filled"].items()):
            label = column if column.startswith("standardised") else "filled missing " + column
            lines.append(f"  - {label}: {n}")
        lines.append("")
    if summary["rejected"]:
        lines.append(f"{'Line':<6}{'Job ref':<10}Reason")
        lines.append("-" * 80)
        for line_no, ref, reason in summary["rejected"]:
            lines.append(f"{line_no:<6}{ref:<10}{reason}")
        lines.append("")
        lines.append(f"Rejected rows also saved to {rejected_path}")
    return lines


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self, db_path=config.DB_PATH):
        super().__init__()
        self.title("Electronics Repair Service Management System")
        self.minsize(1000, 600)
        try:
            self.state("zoomed")              # maximised on Windows
        except tk.TclError:                   # other systems: fit to the screen
            self.geometry(f"{min(1280, self.winfo_screenwidth() - 40)}x"
                          f"{min(800, self.winfo_screenheight() - 80)}")

        self.conn = database.get_connection(db_path)
        database.init_db(self.conn)
        database.load_technicians(self.conn)

        style = ttk.Style(self)
        style.configure("Treeview", rowheight=22)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

        header = tk.Frame(self, bg="#1f4e79")
        header.pack(fill="x")
        tk.Label(header, text="Electronics Repair Service Management System",
                 bg="#1f4e79", fg="white", font=("Segoe UI", 15, "bold"),
                 pady=8, padx=12).pack(side="left")
        tk.Label(header, text=date.today().strftime("%A, %d %B %Y"), bg="#1f4e79",
                 fg="#cfe0f3", padx=12).pack(side="right")

        # status bar first, so it always keeps its place at the bottom
        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w",
                  padding=(8, 2)).pack(fill="x", side="bottom")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)
        self.dashboard_tab = DashboardTab(self)
        self.jobs_tab = JobsTab(self)
        self.tabs = [self.dashboard_tab, self.jobs_tab, CustomersTab(self),
                     QueueTab(self), DataTab(self)]
        for tab in self.tabs:
            self.notebook.add(tab, text=tab.TITLE)
        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self.refresh_current())

        self.build_menu()
        self.protocol("WM_DELETE_WINDOW", self.close)
        if not database.list_jobs(self.conn):
            self.after(300, self.offer_sample_data)

    def build_menu(self):
        bar = tk.Menu(self)
        file_menu = tk.Menu(bar, tearoff=False)
        file_menu.add_command(label="Reset database & load sample data",
                              command=self.load_sample_data)
        file_menu.add_command(label="Export jobs to CSV",
                              command=lambda: self.tabs[4].export_csv())
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.close)
        bar.add_cascade(label="File", menu=file_menu)
        help_menu = tk.Menu(bar, tearoff=False)
        help_menu.add_command(label="About", command=lambda: messagebox.showinfo(
            "About", "Electronics Repair Service Management System\n\n"
                     "Python, Tkinter, SQLite, NumPy, Matplotlib.\n"
                     "IT Workshop mini-project, 2026-2027."))
        bar.add_cascade(label="Help", menu=help_menu)
        self.config(menu=bar)

    # ----- shared actions -----
    def set_status(self, text):
        self.status_var.set(text)

    def refresh_current(self):
        """Reload the data shown on the visible tab."""
        self.nametowidget(self.notebook.select()).refresh()

    def data_changed(self, message):
        """Called after any change to the data."""
        self.set_status(message)
        self.refresh_current()

    def offer_sample_data(self):
        if messagebox.askyesno("Empty database",
                               "The database has no jobs yet.\n"
                               "Load the sample data (86 jobs) now?"):
            self.load_sample_data(confirm=False)

    def load_sample_data(self, confirm=True):
        if confirm and not messagebox.askyesno(
                "Reset database", "This deletes ALL current data and loads the "
                                  "sample data. Continue?"):
            return
        database.reset_db(self.conn)
        database.load_technicians(self.conn)
        rejected_path = os.path.join(config.OUTPUT_DIR, "rejected_rows.csv")
        summary = services.import_jobs_from_csv(self.conn, config.SAMPLE_JOBS_CSV,
                                                rejected_path=rejected_path)
        self.tabs[4].show_report(["Database reset. Sample data imported.", ""]
                                 + import_report(summary, rejected_path))
        self.data_changed(f"Sample data loaded: {summary['imported']} jobs")

    def report_callback_exception(self, exc_type, exc_value, exc_traceback):
        """Any unexpected error in a button is shown instead of being lost."""
        messagebox.showerror("Error", f"{exc_type.__name__}: {exc_value}")

    def close(self):
        self.conn.close()
        self.destroy()


def run(db_path=config.DB_PATH):
    App(db_path).mainloop()


if __name__ == "__main__":
    run()
