"""
display.py - Printing tables and headings on the console.
"""


def heading(text):
    print("\n" + "=" * 70)
    print(text.center(70))
    print("=" * 70)


def print_table(headers, rows, max_width=24):
    """Print rows as a neat text table.
    Column width = longest value in that column (cut at max_width)."""
    if not rows:
        print("  (no records)")
        return
    text_rows = []
    for row in rows:
        cells = []
        for value in row:
            if value is None:
                value = "-"
            elif isinstance(value, float):
                value = f"{value:,.2f}"
            value = str(value)
            if len(value) > max_width:
                value = value[:max_width - 2] + ".."
            cells.append(value)
        text_rows.append(cells)

    widths = [len(h) for h in headers]
    for cells in text_rows:
        for i, cell in enumerate(cells):
            widths[i] = max(widths[i], len(cell))

    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(line)
    print("| " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)) + " |")
    print(line)
    for cells in text_rows:
        print("| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |")
    print(line)
    print(f"  {len(rows)} record(s)")
