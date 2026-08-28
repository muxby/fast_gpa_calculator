"""Shared Tkinter look and feel for the GPA apps.

Holds the palette, fonts, ttk styles and the two or three layout helpers that
both summer_gpa_calculator.py and cgpa_app.py need, so the windows stay
consistent and the styling lives in exactly one place.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BG = "#eef1f6"
CARD = "#ffffff"
PANEL = "#f6f8fc"
INK = "#111827"
SUBTLE = "#6b7280"
LINE = "#dde2ea"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
GOOD = "#047857"
BAD = "#b91c1c"
WARN_FG = "#92400e"
EDGE = "#c6ccd8"
OFF_BG = "#eef1f6"
OFF_FG = "#9aa3b2"

FONT = "Segoe UI"
F_TITLE = (FONT, 19, "bold")
F_SUB = (FONT, 10)
F_CARD = (FONT, 12, "bold")
F_LABEL = (FONT, 8, "bold")
F_BODY = (FONT, 10)
F_HUGE = (FONT, 42, "bold")
F_BIG = (FONT, 30, "bold")
F_STAT = (FONT, 15, "bold")
F_SMALL = (FONT, 9)


def configure_styles(root: tk.Misc) -> ttk.Style:
    """Register every ttk style the apps use. Safe to call once per window."""
    style = ttk.Style(root)
    style.theme_use("clam")

    for name, border, fill in (("Field.TEntry", EDGE, "white"), ("Error.TEntry", BAD, "#fff6f6")):
        style.configure(
            name, fieldbackground=fill, foreground=INK, borderwidth=1, padding=6,
            bordercolor=border, lightcolor=border, darkcolor=border,
        )
    style.map(
        "Field.TEntry",
        bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
        darkcolor=[("focus", ACCENT)],
        fieldbackground=[("disabled", OFF_BG)], foreground=[("disabled", OFF_FG)],
    )
    style.map(
        "Error.TEntry",
        fieldbackground=[("disabled", OFF_BG)], foreground=[("disabled", OFF_FG)],
    )
    style.configure(
        "Count.TCombobox", padding=5, arrowsize=13, borderwidth=1,
        bordercolor=EDGE, fieldbackground="white", background=BG,
    )
    style.configure(
        "Go.TButton", font=(FONT, 11, "bold"), foreground="white",
        background=ACCENT, borderwidth=0, padding=(22, 11),
    )
    style.map("Go.TButton", background=[("active", ACCENT_DARK), ("pressed", "#1e40af")])
    style.configure(
        "Ghost.TButton", font=(FONT, 10), foreground=INK,
        background="#e2e7f0", borderwidth=0, padding=(18, 11),
    )
    style.map("Ghost.TButton", background=[("active", "#d6dce9")])
    style.configure(
        "Add.TButton", font=(FONT, 10, "bold"), foreground=ACCENT,
        background=CARD, borderwidth=0, padding=(4, 7),
    )
    style.map(
        "Add.TButton",
        foreground=[("active", ACCENT_DARK)], background=[("active", PANEL)],
    )
    style.configure(
        "Tiny.TButton", font=(FONT, 10), foreground=SUBTLE,
        background=CARD, borderwidth=0, padding=0,
    )
    style.map("Tiny.TButton", foreground=[("active", BAD)], background=[("active", "#fdeaea")])
    style.configure("Card.TCheckbutton", background=CARD, focuscolor=CARD)
    style.map("Card.TCheckbutton", background=[("active", CARD)])
    return style


def scrollable_page(root: tk.Misc) -> tk.Frame:
    """Put the whole form on a scrolling canvas so short screens still fit."""
    shell = tk.Frame(root, bg=BG)
    shell.pack(fill="both", expand=True)
    canvas = tk.Canvas(shell, bg=BG, highlightthickness=0)
    scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    page = tk.Frame(canvas, bg=BG, padx=24, pady=20)
    window = canvas.create_window((0, 0), window=page, anchor="nw")
    page.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))

    def wheel(event: tk.Event) -> None:
        if canvas.winfo_exists():
            canvas.yview_scroll(-1 * (event.delta // 120), "units")

    canvas.bind_all("<MouseWheel>", wheel)
    return page


def card(parent: tk.Misc, title: str, hint: str = "") -> tk.Frame:
    """Draw a bordered white card into parent and return its empty body frame."""
    border = tk.Frame(parent, bg=LINE)
    border.pack(fill="x", pady=(0, 13))
    inner = tk.Frame(border, bg=CARD, padx=18, pady=15)
    inner.pack(fill="both", expand=True, padx=1, pady=1)
    tk.Label(inner, text=title, font=F_CARD, bg=CARD, fg=INK, anchor="w").pack(fill="x")
    if hint:
        tk.Label(
            inner, text=hint, font=F_SMALL, bg=CARD, fg=SUBTLE,
            anchor="w", justify="left", wraplength=880,
        ).pack(fill="x", pady=(3, 0))
    body = tk.Frame(inner, bg=CARD)
    body.pack(fill="x", pady=(12, 0))
    return body


def labelled_entry(parent: tk.Misc, label: str, width: int) -> ttk.Entry:
    """A caption stacked above an entry, packed to the left of parent."""
    holder = tk.Frame(parent, bg=CARD)
    holder.pack(side="left", padx=(0, 22))
    tk.Label(
        holder, text=label.upper(), font=F_LABEL, bg=CARD, fg=SUBTLE, anchor="w"
    ).pack(fill="x", pady=(0, 4))
    entry = ttk.Entry(holder, width=width, font=F_BODY, style="Field.TEntry")
    entry.pack()
    return entry


def stat_tile(parent: tk.Misc, name: str, row: int, column: int) -> tk.Label:
    """A small labelled figure on a tinted panel; returns the value label."""
    tile = tk.Frame(parent, bg=PANEL, padx=14, pady=9)
    tile.grid(row=row, column=column, padx=(0, 8), pady=(0, 8), sticky="nsew")
    tk.Label(tile, text=name.upper(), font=F_LABEL, bg=PANEL, fg=SUBTLE).pack(anchor="w")
    value = tk.Label(tile, text="—", font=F_STAT, bg=PANEL, fg=INK)
    value.pack(anchor="w")
    return value
