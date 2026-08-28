"""Summer GPA Calculator — Tkinter desktop app.

Predicts the CGPA that results from repeating up to four summer courses
(1-2 theory, 0-2 labs) by grade replacement; see gpa_core for the maths.

Run:  python summer_gpa_calculator.py
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gpa_core import (
    CREDIT_LIMIT,
    LAB,
    MAX_GPA,
    MAX_LABS,
    MAX_THEORY,
    MIN_LABS,
    MIN_THEORY,
    THEORY,
    Course,
    ValidationError,
    parse_number,
    predict,
)
from ui_kit import (
    BAD,
    BG,
    CARD,
    F_BODY,
    F_HUGE,
    F_LABEL,
    F_SMALL,
    F_SUB,
    F_TITLE,
    GOOD,
    INK,
    SUBTLE,
    WARN_FG,
    card,
    configure_styles,
    labelled_entry,
    scrollable_page,
    stat_tile,
)

BADGE = {THEORY: ("#e0e7ff", "#3730a3"), LAB: ("#dcfce7", "#166534")}


class CourseRow:
    """One course's inputs. Every row is built once, then shown or hidden.

    The cells are gridded straight into the shared table frame so that the
    column headings line up with the entries no matter which rows are visible.
    """

    def __init__(self, table: tk.Frame, kind: str, index: int) -> None:
        self.kind = kind
        self.index = index
        self.tag = f"{kind} {index}"
        self.visible = False
        self.default_credits = "3" if kind == THEORY else "1"

        badge_bg, badge_fg = BADGE[kind]
        self.badge = tk.Label(
            table, text=self.tag, font=F_LABEL, bg=badge_bg, fg=badge_fg, pady=7
        )
        self.name = self._entry(table, "left")
        self.credits = self._entry(table, "center", self.default_credits)
        self.previous_gpa = self._entry(table, "center")
        self.new_gpa = self._entry(table, "center")

        self.entries = (self.credits, self.previous_gpa, self.new_gpa)
        self.cells = (self.badge, self.name, self.credits, self.previous_gpa, self.new_gpa)

    @staticmethod
    def _entry(table: tk.Frame, justify: str, default: str = "") -> ttk.Entry:
        entry = ttk.Entry(table, font=F_BODY, style="Field.TEntry", justify=justify, width=8)
        if default:
            entry.insert(0, default)
        return entry

    def show(self, row: int) -> None:
        for column, cell in enumerate(self.cells):
            cell.grid(row=row, column=column, sticky="ew", padx=(0, 8), pady=4)
        self.visible = True

    def hide(self) -> None:
        for cell in self.cells:
            cell.grid_remove()
        self.visible = False

    def unmark(self) -> None:
        for entry in self.entries:
            entry.configure(style="Field.TEntry")

    def clear(self) -> None:
        self.unmark()
        for entry in (self.name, self.credits, self.previous_gpa, self.new_gpa):
            entry.delete(0, "end")
        self.credits.insert(0, self.default_credits)

    def collect(self) -> Course:
        """Read the row into a Course, flagging the first bad entry it finds."""
        specs = (
            (self.credits, f"{self.tag} credit hours", 0.5, CREDIT_LIMIT),
            (self.previous_gpa, f"{self.tag} previous GPA", 0.0, MAX_GPA),
            (self.new_gpa, f"{self.tag} new GPA", 0.0, MAX_GPA),
        )
        values = []
        for entry, field_name, low, high in specs:
            try:
                values.append(parse_number(entry.get(), field_name, minimum=low, maximum=high))
            except ValidationError:
                entry.configure(style="Error.TEntry")
                entry.focus_set()
                raise
        return Course(self.name.get(), self.kind, *values)


class SummerGpaApp(tk.Tk):
    """The application window."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Summer GPA Calculator")
        self.configure(bg=BG)
        self.geometry("960x900")
        self.minsize(900, 560)
        configure_styles(self)

        page = scrollable_page(self)
        self._build_header(page)
        self._build_record_card(page)
        self._build_courses_card(page)
        self._build_actions(page)
        self._build_results_card(page)

        self.bind("<Return>", lambda _event: self.calculate())
        self.bind("<Escape>", lambda _event: self.reset())
        self._sync_rows()
        self.total_credits.focus_set()

    def _build_header(self, parent: tk.Misc) -> None:
        head = tk.Frame(parent, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        tk.Label(
            head, text="Summer GPA Calculator", font=F_TITLE, bg=BG, fg=INK, anchor="w"
        ).pack(fill="x")
        tk.Label(
            head,
            text="Repeat up to four summer courses and see where your CGPA lands. "
                 f"All grades are on a {MAX_GPA:.2f} scale.",
            font=F_SUB, bg=BG, fg=SUBTLE, anchor="w",
        ).pack(fill="x", pady=(3, 0))

    def _build_record_card(self, parent: tk.Misc) -> None:
        body = card(
            parent, "1 · Your current record",
            "Copy these two numbers straight off your transcript, before the summer semester.",
        )
        self.total_credits = labelled_entry(body, "Total credits earned", 16)
        self.current_cgpa = labelled_entry(body, "Current CGPA", 16)

    def _build_courses_card(self, parent: tk.Misc) -> None:
        body = card(
            parent, "2 · Summer courses",
            f"Pick {MIN_THEORY}-{MAX_THEORY} theory and {MIN_LABS}-{MAX_LABS} lab courses. "
            "For each one enter its credit hours, the GPA you scored last time, "
            "and the GPA you expect this summer.",
        )

        picker = tk.Frame(body, bg=CARD)
        picker.pack(fill="x", pady=(0, 16))
        self.theory_count = self._counter(
            picker, "Theory courses", [str(n) for n in range(MIN_THEORY, MAX_THEORY + 1)]
        )
        self.lab_count = self._counter(
            picker, "Lab courses", [str(n) for n in range(MIN_LABS, MAX_LABS + 1)]
        )

        table = tk.Frame(body, bg=CARD)
        table.pack(fill="x")
        for column, minsize, weight in ((0, 92, 0), (1, 190, 1), (2, 104, 0), (3, 116, 0), (4, 104, 0)):
            table.columnconfigure(column, minsize=minsize, weight=weight)

        headings = ("", "Course name (optional)", "Credit hours", "Previous GPA", "New GPA")
        for column, text in enumerate(headings):
            tk.Label(
                table, text=text.upper(), font=F_LABEL, bg=CARD, fg=SUBTLE,
                anchor="w" if column < 2 else "center",
            ).grid(row=0, column=column, sticky="ew", padx=(0, 8), pady=(0, 2))

        self.rows: dict[str, list[CourseRow]] = {
            THEORY: [CourseRow(table, THEORY, n) for n in range(1, MAX_THEORY + 1)],
            LAB: [CourseRow(table, LAB, n) for n in range(1, MAX_LABS + 1)],
        }

    def _counter(self, parent: tk.Misc, label: str, values: list[str]) -> tk.StringVar:
        holder = tk.Frame(parent, bg=CARD)
        holder.pack(side="left", padx=(0, 22))
        tk.Label(
            holder, text=label.upper(), font=F_LABEL, bg=CARD, fg=SUBTLE, anchor="w"
        ).pack(fill="x", pady=(0, 4))
        variable = tk.StringVar(value=values[0])
        box = ttk.Combobox(
            holder, values=values, textvariable=variable, state="readonly",
            width=6, font=F_BODY, justify="center", style="Count.TCombobox",
        )
        box.pack()
        box.bind("<<ComboboxSelected>>", lambda _event: self._sync_rows())
        return variable

    def _build_actions(self, parent: tk.Misc) -> None:
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(0, 13))
        ttk.Button(
            bar, text="Calculate prediction", style="Go.TButton", command=self.calculate
        ).pack(side="left")
        ttk.Button(bar, text="Reset", style="Ghost.TButton", command=self.reset).pack(
            side="left", padx=(10, 0)
        )
        self.selection = tk.Label(bar, text="", font=F_SMALL, bg=BG, fg=SUBTLE)
        self.selection.pack(side="right", pady=12)

    def _build_results_card(self, parent: tk.Misc) -> None:
        body = card(parent, "3 · Prediction")

        top = tk.Frame(body, bg=CARD)
        top.pack(fill="x")

        left = tk.Frame(top, bg=CARD)
        left.pack(side="left", anchor="n")
        tk.Label(
            left, text="Predicted CGPA".upper(), font=F_LABEL, bg=CARD, fg=SUBTLE, anchor="w"
        ).pack(fill="x")
        self.headline = tk.Label(left, text="—", font=F_HUGE, bg=CARD, fg=INK, anchor="w")
        self.headline.pack(fill="x")
        self.change = tk.Label(
            left, text="Fill in the fields above, then press Calculate.",
            font=F_BODY, bg=CARD, fg=SUBTLE, anchor="w",
        )
        self.change.pack(fill="x")

        stats = tk.Frame(top, bg=CARD)
        stats.pack(side="right", anchor="n")
        self.stats: dict[str, tk.Label] = {}
        for position, name in enumerate(
            ("Summer GPA", "Repeated credits", "Points removed", "Points added")
        ):
            self.stats[name] = stat_tile(stats, name, position // 2, position % 2)

        self.working = tk.Label(
            body, text="", font=F_SMALL, bg=CARD, fg=SUBTLE,
            anchor="w", justify="left", wraplength=840,
        )
        self.working.pack(fill="x", pady=(14, 0))
        self.message = tk.Label(
            body, text="", font=F_BODY, bg=CARD, fg=BAD,
            anchor="w", justify="left", wraplength=840,
        )
        self.message.pack(fill="x", pady=(6, 0))

    def _sync_rows(self) -> None:
        """Show exactly as many course rows as the two counters ask for."""
        wanted = {THEORY: int(self.theory_count.get()), LAB: int(self.lab_count.get())}
        row = 1
        for kind in (THEORY, LAB):
            for course_row in self.rows[kind]:
                if course_row.index <= wanted[kind]:
                    course_row.show(row)
                    row += 1
                else:
                    course_row.hide()
        total = wanted[THEORY] + wanted[LAB]
        self.selection.configure(
            text=f"{wanted[THEORY]} theory + {wanted[LAB]} lab  =  {total} "
                 f"course{'' if total == 1 else 's'}"
        )

    def _active_rows(self) -> list[CourseRow]:
        return [row for kind in (THEORY, LAB) for row in self.rows[kind] if row.visible]

    def _unmark_all(self) -> None:
        for entry in (self.total_credits, self.current_cgpa):
            entry.configure(style="Field.TEntry")
        for kind in (THEORY, LAB):
            for row in self.rows[kind]:
                row.unmark()

    def _read(self, entry: ttk.Entry, field_name: str, low: float, high: float) -> float:
        try:
            return parse_number(entry.get(), field_name, minimum=low, maximum=high)
        except ValidationError:
            entry.configure(style="Error.TEntry")
            entry.focus_set()
            raise

    def calculate(self) -> None:
        self._unmark_all()
        try:
            total_credits = self._read(self.total_credits, "Total credits earned", 0.5, 400.0)
            current_cgpa = self._read(self.current_cgpa, "Current CGPA", 0.0, MAX_GPA)
            courses = [row.collect() for row in self._active_rows()]
            result = predict(total_credits, current_cgpa, courses)
        except ValidationError as error:
            self._show_problem(str(error))
            return
        self._render(courses, result)

    def _show_problem(self, text: str) -> None:
        self.headline.configure(text="—", fg=INK)
        self.change.configure(text="Nothing calculated yet.", fg=SUBTLE)
        for value in self.stats.values():
            value.configure(text="—")
        self.working.configure(text="")
        self.message.configure(text=f"⚠  {text}", fg=BAD)

    def _render(self, courses: list[Course], result) -> None:
        colour = GOOD if result.delta > 0.005 else BAD if result.delta < -0.005 else INK
        self.headline.configure(text=f"{result.predicted_cgpa:.2f}", fg=colour)
        if abs(result.delta) < 0.005:
            summary = f"No change — still {result.current_cgpa:.2f}."
        else:
            arrow = "▲" if result.delta > 0 else "▼"
            summary = (
                f"{arrow} {result.delta:+.2f}   ·   {result.current_cgpa:.2f} → "
                f"{result.predicted_cgpa:.2f}"
            )
        self.change.configure(text=summary, fg=colour)

        self.stats["Summer GPA"].configure(text=f"{result.summer_gpa:.2f}")
        self.stats["Repeated credits"].configure(text=f"{result.summer_credits:g}")
        self.stats["Points removed"].configure(text=f"−{result.previous_points:.2f}")
        self.stats["Points added"].configure(text=f"+{result.new_points:.2f}")

        lines = [
            f"Quality points now:  {result.total_credits:g} credits × "
            f"{result.current_cgpa:.2f} CGPA  =  {result.current_points:.2f}"
        ]
        lines += [
            f"     {course.label}  ({course.kind}, {course.credits:g} cr):  "
            f"{course.previous_gpa:.2f} → {course.new_gpa:.2f}   =  {course.gain:+.2f} points"
            for course in courses
        ]
        lines.append(
            f"Predicted CGPA:  ({result.current_points:.2f} − {result.previous_points:.2f} "
            f"+ {result.new_points:.2f})  ÷  {result.total_credits:g} credits  =  "
            f"{result.predicted_cgpa:.2f}"
        )
        self.working.configure(text="\n".join(lines))
        self.message.configure(
            text="\n".join(f"⚠  {warning}" for warning in result.warnings), fg=WARN_FG
        )

    def reset(self) -> None:
        self._unmark_all()
        for entry in (self.total_credits, self.current_cgpa):
            entry.delete(0, "end")
        for kind in (THEORY, LAB):
            for row in self.rows[kind]:
                row.clear()
        self.theory_count.set(str(MIN_THEORY))
        self.lab_count.set(str(MIN_LABS))
        self._sync_rows()

        self.headline.configure(text="—", fg=INK)
        self.change.configure(text="Fill in the fields above, then press Calculate.", fg=SUBTLE)
        for value in self.stats.values():
            value.configure(text="—")
        self.working.configure(text="")
        self.message.configure(text="")
        self.total_credits.focus_set()


def main() -> None:
    SummerGpaApp().mainloop()


if __name__ == "__main__":
    main()

