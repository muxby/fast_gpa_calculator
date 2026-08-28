"""CGPA Calculator — Tkinter desktop app.

Enter every course you have taken (credit hours and GPA/Letter Grade) to get
your overall CGPA and Academic Standing, simulate course improvements/retakes,
and plan future semesters with the Target CGPA Goal Planner.

Run:  python cgpa_app.py
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from gpa_core import (
    COURSE,
    COURSE_LIMIT,
    CREDIT_LIMIT,
    GRADE_SCALE,
    LAB,
    MAX_GPA,
    THEORY,
    Course,
    TargetPrediction,
    ValidationError,
    academic_standing,
    apply_replacements,
    calculate_target_gpa,
    export_transcript_csv,
    export_transcript_json,
    grade_to_letter,
    import_transcript_csv,
    import_transcript_json,
    parse_grade_or_gpa,
    parse_number,
    transcript_totals,
)
from ui_kit import (
    ACCENT,
    BAD,
    BG,
    CARD,
    F_BIG,
    F_BODY,
    F_CARD,
    F_HUGE,
    F_LABEL,
    F_SMALL,
    F_STAT,
    F_SUB,
    F_TITLE,
    GOOD,
    INK,
    PANEL,
    SUBTLE,
    WARN_FG,
    card,
    configure_styles,
    labelled_entry,
    scrollable_page,
    stat_tile,
)

SAMPLE_COURSES = [
    ("Programming Fundamentals", "3", "A", False, ""),
    ("PF Lab", "1", "A-", False, ""),
    ("Calculus & Analytical Geometry", "3", "B+", False, ""),
    ("Applied Physics", "3", "B", True, "A"),
    ("English Composition", "3", "B-", False, ""),
    ("Discrete Structures", "3", "C+", True, "A-"),
]


class CourseRow:
    """One transcript row: name, semester, credit hours, GPA/Grade, and optional repeat GPA."""

    def __init__(self, table: tk.Frame, app: CgpaApp) -> None:
        self.number = 0
        self.tag = tk.Label(table, text="", font=F_LABEL, bg=CARD, fg=SUBTLE)
        self.name = self._entry(table, "left", width=18)
        self.semester = self._entry(table, "center", width=8)
        self.credits = self._entry(table, "center", width=6)
        self.gpa = self._entry(table, "center", width=6)
        self.improved = tk.BooleanVar(value=False)
        self.tick = ttk.Checkbutton(
            table, variable=self.improved, style="Card.TCheckbutton", command=self.toggle
        )
        self.new_gpa = self._entry(table, "center", width=6)
        self.new_gpa.state(["disabled"])
        self.remove = ttk.Button(
            table, text="✕", width=3, style="Tiny.TButton",
            command=lambda: app.remove_row(self),
        )
        self.entries = (self.credits, self.gpa, self.new_gpa)
        self.cells = (
            (self.tag, "w"),
            (self.name, "ew"),
            (self.semester, "ew"),
            (self.credits, "ew"),
            (self.gpa, "ew"),
            (self.tick, ""),
            (self.new_gpa, "ew"),
            (self.remove, ""),
        )

    @staticmethod
    def _entry(table: tk.Frame, justify: str, width: int = 8) -> ttk.Entry:
        return ttk.Entry(table, font=F_BODY, style="Field.TEntry", justify=justify, width=width)

    def show(self, row: int, number: int) -> None:
        self.number = number
        self.tag.configure(text=str(number))
        for column, (widget, sticky) in enumerate(self.cells):
            widget.grid(row=row, column=column, sticky=sticky, padx=(0, 6), pady=4)

    def destroy(self) -> None:
        for widget, _sticky in self.cells:
            widget.destroy()

    def toggle(self) -> None:
        """Enable the new-GPA box only while the course is ticked as improved."""
        if self.improved.get():
            self.new_gpa.state(["!disabled"])
            self.new_gpa.focus_set()
            return
        self.new_gpa.delete(0, "end")
        self.new_gpa.configure(style="Field.TEntry")
        self.new_gpa.state(["disabled"])

    def unmark(self) -> None:
        for entry in self.entries:
            entry.configure(style="Field.TEntry")

    def _read_num(self, entry: ttk.Entry, field_name: str, low: float, high: float) -> float:
        try:
            return parse_number(entry.get(), field_name, minimum=low, maximum=high)
        except ValidationError:
            entry.configure(style="Error.TEntry")
            entry.focus_set()
            raise

    def _read_grade(self, entry: ttk.Entry, field_name: str) -> float:
        try:
            return parse_grade_or_gpa(entry.get(), field_name)
        except ValidationError:
            entry.configure(style="Error.TEntry")
            entry.focus_set()
            raise

    def collect(self) -> Course:
        """The course as it stands on the transcript (previous == new for now)."""
        label = self.name.get().strip() or f"Course {self.number}"
        semester = self.semester.get().strip()
        credits = self._read_num(
            self.credits, f"Course {self.number} credit hours", 0.5, CREDIT_LIMIT
        )
        gpa = self._read_grade(self.gpa, f"Course {self.number} GPA")
        return Course(label, COURSE, credits, gpa, gpa, semester=semester)

    def improvement(self, base: Course) -> Course | None:
        """The same course carrying its repeated grade, or None if not ticked."""
        if not self.improved.get():
            return None
        new_gpa = self._read_grade(self.new_gpa, f"{base.name} new GPA")
        return Course(base.name, base.kind, base.credits, base.previous_gpa, new_gpa, base.semester)


class CgpaApp(tk.Tk):
    """The application window."""

    STARTING_ROWS = 4

    def __init__(self) -> None:
        super().__init__()
        self.title("CGPA Calculator & Target Planner")
        self.configure(bg=BG)
        self.geometry("1100x960")
        self.minsize(1020, 600)
        configure_styles(self)
        self.rows: list[CourseRow] = []

        self._current_calculated_credits = 0.0
        self._current_calculated_cgpa = 0.0

        page = scrollable_page(self)
        self._build_header(page)
        self._build_courses_card(page)
        self._build_actions(page)
        self._build_results_card(page)
        self._build_target_card(page)

        for _ in range(self.STARTING_ROWS):
            self.add_row()
        self.bind("<Return>", lambda _event: self.calculate())
        self.bind("<Escape>", lambda _event: self.reset())
        self.bind("<Control-s>", lambda _event: self.export_json())
        self.bind("<Control-o>", lambda _event: self.import_json())
        self.rows[0].name.focus_set()

    def _build_header(self, parent: tk.Misc) -> None:
        head = tk.Frame(parent, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        tk.Label(
            head, text="CGPA Calculator", font=F_TITLE, bg=BG, fg=INK, anchor="w"
        ).pack(fill="x")
        tk.Label(
            head,
            text="Calculate overall CGPA, analyze course retakes/improvements, and plan "
                 f"future goals on a {MAX_GPA:.2f} scale. Accepts letter grades (A, B+, C-) or numeric GPA.",
            font=F_SUB, bg=BG, fg=SUBTLE, anchor="w",
        ).pack(fill="x", pady=(3, 0))

    def _build_actions(self, parent: tk.Misc) -> None:
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(0, 13))
        ttk.Button(
            bar, text="Calculate CGPA", style="Go.TButton", command=self.calculate
        ).pack(side="left")
        ttk.Button(
            bar, text="Load Sample Data", style="Ghost.TButton", command=self.load_sample
        ).pack(side="left", padx=(10, 0))
        ttk.Button(
            bar, text="Export JSON", style="Ghost.TButton", command=self.export_json
        ).pack(side="left", padx=(10, 0))
        ttk.Button(
            bar, text="Import JSON", style="Ghost.TButton", command=self.import_json
        ).pack(side="left", padx=(10, 0))
        ttk.Button(
            bar, text="Reset", style="Ghost.TButton", command=self.reset
        ).pack(side="left", padx=(10, 0))

    def _build_courses_card(self, parent: tk.Misc) -> None:
        body = card(
            parent, "1 · Your Courses & Transcript",
            "Enter credit hours and GPA or Letter Grade (e.g., A, B+, 3.5). Tick 'Improved' "
            "for repeated courses and enter the new grade to simulate CGPA improvement.",
        )
        self.table = tk.Frame(body, bg=CARD)
        self.table.pack(fill="x")
        for column, minsize, weight in (
            (0, 26, 0), (1, 220, 1), (2, 90, 0), (3, 85, 0), (4, 85, 0), (5, 75, 0), (6, 85, 0), (7, 32, 0)
        ):
            self.table.columnconfigure(column, minsize=minsize, weight=weight)

        headings = ("#", "Course Name / Code", "Semester", "Credits", "Grade / GPA", "Improved", "New Grade", "")
        for column, text in enumerate(headings):
            tk.Label(
                self.table, text=text.upper(), font=F_LABEL, bg=CARD, fg=SUBTLE,
                anchor="w" if column < 2 else "center",
            ).grid(row=0, column=column, sticky="ew", padx=(0, 6), pady=(0, 4))

        footer = tk.Frame(body, bg=CARD)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(
            footer, text="+ Add Course", style="Add.TButton", command=self.add_row
        ).pack(side="left")
        ttk.Button(
            footer, text="+ Add 5-Course Semester", style="Add.TButton", command=self.add_semester
        ).pack(side="left", padx=(12, 0))
        self.count_label = tk.Label(footer, text="", font=F_SMALL, bg=CARD, fg=SUBTLE)
        self.count_label.pack(side="right")

    def add_row(
        self, name: str = "", sem: str = "", credits: str = "", gpa: str = "",
        improved: bool = False, new_gpa: str = ""
    ) -> CourseRow:
        if len(self.rows) >= COURSE_LIMIT:
            self.message.configure(
                text=f"⚠  {COURSE_LIMIT} courses is the limit.", fg=BAD
            )
            return self.rows[-1]
        row = CourseRow(self.table, self)
        if name:
            row.name.insert(0, name)
        if sem:
            row.semester.insert(0, sem)
        if credits:
            row.credits.insert(0, credits)
        if gpa:
            row.gpa.insert(0, gpa)
        if improved:
            row.improved.set(True)
            row.toggle()
            if new_gpa:
                row.new_gpa.insert(0, new_gpa)
        self.rows.append(row)
        self._relayout()
        return row

    def add_semester(self) -> None:
        sem_num = (len(self.rows) // 5) + 1
        sem_label = f"Sem {sem_num}"
        for _ in range(5):
            self.add_row(sem=sem_label, credits="3")

    def remove_row(self, row: CourseRow) -> None:
        if len(self.rows) <= 1:
            return
        self.rows.remove(row)
        row.destroy()
        self._relayout()

    def _relayout(self) -> None:
        """Re-grid the rows in order and keep the numbering and footer honest."""
        alone = len(self.rows) == 1
        for position, row in enumerate(self.rows, start=1):
            row.show(position, position)
            row.remove.state(["disabled"] if alone else ["!disabled"])
        self.count_label.configure(
            text=f"{len(self.rows)} course{'' if alone else 's'}"
        )

    def _build_results_card(self, parent: tk.Misc) -> None:
        body = card(parent, "2 · Results & Academic Standing")

        top = tk.Frame(body, bg=CARD)
        top.pack(fill="x")
        self.current = self._headline(top, "Current CGPA")
        tk.Label(top, text="→", font=F_BIG, bg=CARD, fg=SUBTLE).pack(side="left", padx=20)
        self.after = self._headline(top, "After improvement")

        self.standing_badge = tk.Label(
            top, text="Standing: —", font=F_BODY, bg="#e0f2fe", fg="#0369a1",
            padx=12, pady=6,
        )
        self.standing_badge.pack(side="right", padx=(0, 10))

        self.change = tk.Label(
            body, text="Fill in your courses, then press Calculate.",
            font=F_BODY, bg=CARD, fg=SUBTLE, anchor="w",
        )
        self.change.pack(fill="x", pady=(8, 0))

        tiles = tk.Frame(body, bg=CARD)
        tiles.pack(fill="x", pady=(14, 0))
        for column in range(3):
            tiles.columnconfigure(column, weight=1)
        self.stats = {
            name: stat_tile(tiles, name, index // 3, index % 3)
            for index, name in enumerate(
                ("Total credits", "Quality points", "Improved credits",
                 "Improvement GPA", "Points removed", "Points added")
            )
        }

        self.working = tk.Label(
            body, text="", font=F_SMALL, bg=CARD, fg=SUBTLE,
            anchor="w", justify="left", wraplength=960,
        )
        self.working.pack(fill="x", pady=(6, 0))
        self.message = tk.Label(
            body, text="", font=F_BODY, bg=CARD, fg=BAD,
            anchor="w", justify="left", wraplength=960,
        )
        self.message.pack(fill="x", pady=(6, 0))

    def _build_target_card(self, parent: tk.Misc) -> None:
        body = card(
            parent, "3 · Target CGPA Goal Planner",
            "Find out what GPA you must score in upcoming semesters to hit your dream CGPA.",
        )
        inputs_frame = tk.Frame(body, bg=CARD)
        inputs_frame.pack(fill="x", pady=(0, 10))

        self.target_cgpa_entry = labelled_entry(inputs_frame, "Target CGPA", 12)
        self.remaining_credits_entry = labelled_entry(inputs_frame, "Remaining Credits", 14)

        ttk.Button(
            inputs_frame, text="Calculate Target GPA", style="Go.TButton",
            command=self.calculate_target,
        ).pack(side="left", pady=(18, 0), padx=(10, 0))

        self.target_output = tk.Label(
            body, text="Enter a target CGPA and planned remaining credits above.",
            font=F_BODY, bg=CARD, fg=SUBTLE, anchor="w", justify="left", wraplength=960,
        )
        self.target_output.pack(fill="x", pady=(4, 0))

    def _headline(self, parent: tk.Misc, caption: str) -> tk.Label:
        holder = tk.Frame(parent, bg=CARD)
        holder.pack(side="left")
        tk.Label(
            holder, text=caption.upper(), font=F_LABEL, bg=CARD, fg=SUBTLE, anchor="w"
        ).pack(fill="x")
        value = tk.Label(holder, text="—", font=F_HUGE, bg=CARD, fg=INK, anchor="w")
        value.pack(fill="x")
        return value

    def calculate(self) -> None:
        for row in self.rows:
            row.unmark()
        try:
            courses = [row.collect() for row in self.rows]
            improvements = [
                improved
                for row, base in zip(self.rows, courses)
                if (improved := row.improvement(base)) is not None
            ]
            total_credits, points, cgpa = transcript_totals(courses)
            result = (
                apply_replacements(total_credits, cgpa, improvements) if improvements else None
            )
        except ValidationError as error:
            self._show_problem(str(error))
            return

        self._current_calculated_credits = total_credits
        self._current_calculated_cgpa = result.predicted_cgpa if result else cgpa

        self.current.configure(text=f"{cgpa:.2f}", fg=INK)
        self.stats["Total credits"].configure(text=f"{total_credits:g}")
        self.stats["Quality points"].configure(text=f"{points:.2f}")
        
        standing_text = academic_standing(cgpa)
        self.standing_badge.configure(text=f"Standing: {standing_text}")

        lines = [
            f"{len(courses)} courses  ·  {points:.2f} quality points  ÷  "
            f"{total_credits:g} credits  =  CGPA {cgpa:.4f}"
        ]

        if result is None:
            self.after.configure(text="—", fg=SUBTLE)
            self.change.configure(
                text=f"Current credit-weighted average: {cgpa:.2f} ({grade_to_letter(cgpa)}). "
                     "No course is ticked as improved.",
                fg=SUBTLE,
            )
            for name in ("Improved credits", "Improvement GPA", "Points removed", "Points added"):
                self.stats[name].configure(text="—")
            self.working.configure(text=lines[0])
            self.message.configure(text="")
            return

        self._show_improved(improvements, result, points, total_credits, cgpa, lines)

    def _show_improved(
        self,
        improvements: list[Course],
        result,
        points: float,
        total_credits: float,
        cgpa: float,
        lines: list[str],
    ) -> None:
        colour = GOOD if result.delta > 0.005 else BAD if result.delta < -0.005 else INK
        self.after.configure(text=f"{result.predicted_cgpa:.2f}", fg=colour)
        if abs(result.delta) < 0.005:
            summary = f"No change — the new grades match the old ones ({cgpa:.2f})."
        else:
            arrow = "▲" if result.delta > 0 else "▼"
            summary = (
                f"{arrow} {result.delta:+.2f}   ·   {cgpa:.2f} → {result.predicted_cgpa:.2f}"
                f"   over {len(improvements)} repeated course"
                f"{'' if len(improvements) == 1 else 's'}"
            )
        self.change.configure(text=summary, fg=colour)

        self.stats["Improved credits"].configure(text=f"{result.summer_credits:g}")
        self.stats["Improvement GPA"].configure(text=f"{result.summer_gpa:.2f}")
        self.stats["Points removed"].configure(text=f"−{result.previous_points:.2f}")
        self.stats["Points added"].configure(text=f"+{result.new_points:.2f}")

        lines += [
            f"     {course.label}  ({course.credits:g} cr):  {course.previous_gpa:.2f} ({course.letter_grade}) → "
            f"{course.new_gpa:.2f} ({course.new_letter_grade})   =  {course.gain:+.2f} points"
            for course in improvements
        ]
        lines.append(
            f"New CGPA:  ({points:.2f} − {result.previous_points:.2f} + "
            f"{result.new_points:.2f})  ÷  {total_credits:g} credits  =  "
            f"{result.predicted_cgpa:.4f}"
        )
        self.working.configure(text="\n".join(lines))
        self.message.configure(
            text="\n".join(f"⚠  {warning}" for warning in result.warnings), fg=BAD
        )
        self.standing_badge.configure(text=f"Standing: {academic_standing(result.predicted_cgpa)}")

    def calculate_target(self) -> None:
        self.target_cgpa_entry.configure(style="Field.TEntry")
        self.remaining_credits_entry.configure(style="Field.TEntry")
        try:
            target_str = self.target_cgpa_entry.get().strip()
            rem_str = self.remaining_credits_entry.get().strip()
            if not target_str:
                self.target_cgpa_entry.configure(style="Error.TEntry")
                self.target_output.configure(text="⚠ Target CGPA is required.", fg=BAD)
                return
            if not rem_str:
                self.remaining_credits_entry.configure(style="Error.TEntry")
                self.target_output.configure(text="⚠ Remaining credits is required.", fg=BAD)
                return

            target = parse_number(target_str, "Target CGPA", minimum=0.0, maximum=MAX_GPA)
            remaining_cr = parse_number(rem_str, "Remaining credits", minimum=0.5, maximum=300.0)

            # Use current calculated credits/cgpa, or compute from active rows if not yet run
            if self._current_calculated_credits <= 0:
                courses = [row.collect() for row in self.rows]
                total_cr, _, cgpa = transcript_totals(courses)
            else:
                total_cr = self._current_calculated_credits
                cgpa = self._current_calculated_cgpa

            plan: TargetPrediction = calculate_target_gpa(total_cr, cgpa, target, remaining_cr)
            
            if plan.is_achievable:
                if plan.required_gpa < 0.0:
                    msg = (
                        f"🎯 Goal Secured! With your current {total_cr:g} credits at {cgpa:.2f} CGPA, "
                        f"even a 0.0 GPA in the next {remaining_cr:g} credits results in a {plan.min_possible_cgpa:.2f} CGPA."
                    )
                    self.target_output.configure(text=msg, fg=GOOD)
                else:
                    msg = (
                        f"🎯 Target {plan.target_cgpa:.2f}: You need an average GPA of {plan.required_gpa:.2f} "
                        f"({grade_to_letter(plan.required_gpa)}) across your next {remaining_cr:g} credits.\n"
                        f"• Max achievable CGPA (straight 4.0): {plan.max_possible_cgpa:.2f}   "
                        f"• Total degree credits upon completion: {plan.total_future_credits:g}"
                    )
                    self.target_output.configure(text=msg, fg=INK)
            else:
                msg = (
                    f"⚠ Target {plan.target_cgpa:.2f} is unreachable in {remaining_cr:g} credits.\n"
                    f"• The maximum possible CGPA you can reach is {plan.max_possible_cgpa:.2f} (scoring 4.0 in every credit)."
                )
                self.target_output.configure(text=msg, fg=BAD)
        except ValidationError as err:
            self.target_output.configure(text=f"⚠ {err}", fg=BAD)

    def load_sample(self) -> None:
        self.reset()
        for idx, (name, credits, gpa, improved, new_gpa) in enumerate(SAMPLE_COURSES):
            if idx < len(self.rows):
                row = self.rows[idx]
                row.name.delete(0, "end")
                row.name.insert(0, name)
                row.credits.delete(0, "end")
                row.credits.insert(0, credits)
                row.gpa.delete(0, "end")
                row.gpa.insert(0, gpa)
                if improved:
                    row.improved.set(True)
                    row.toggle()
                    row.new_gpa.delete(0, "end")
                    row.new_gpa.insert(0, new_gpa)
            else:
                self.add_row(name, "Sem 1", credits, gpa, improved, new_gpa)
        self.calculate()

    def export_json(self) -> None:
        try:
            courses = [row.collect() for row in self.rows]
            for row, c in zip(self.rows, courses):
                if row.improved.get():
                    new_g = parse_grade_or_gpa(row.new_gpa.get(), f"{c.name} new GPA")
                    courses[courses.index(c)] = Course(c.name, c.kind, c.credits, c.previous_gpa, new_g, c.semester)
            path = filedialog.asksaveasfilename(
                defaultextension=".json", filetypes=[("JSON Files", "*.json"), ("CSV Files", "*.csv")]
            )
            if path:
                if path.endswith(".csv"):
                    export_transcript_csv(courses, path)
                else:
                    export_transcript_json(courses, path)
                messagebox.showinfo("Export Successful", f"Saved {len(courses)} courses to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def import_json(self) -> None:
        try:
            path = filedialog.askopenfilename(
                filetypes=[("JSON or CSV Files", "*.json;*.csv"), ("JSON Files", "*.json"), ("CSV Files", "*.csv")]
            )
            if not path:
                return
            courses = import_transcript_csv(path) if path.endswith(".csv") else import_transcript_json(path)
            self.reset()
            for idx, c in enumerate(courses):
                is_improved = (c.previous_gpa != c.new_gpa)
                new_str = f"{c.new_gpa:g}" if is_improved else ""
                if idx < len(self.rows):
                    row = self.rows[idx]
                    row.name.delete(0, "end")
                    row.name.insert(0, c.name)
                    row.semester.delete(0, "end")
                    row.semester.insert(0, c.semester)
                    row.credits.delete(0, "end")
                    row.credits.insert(0, f"{c.credits:g}")
                    row.gpa.delete(0, "end")
                    row.gpa.insert(0, f"{c.previous_gpa:g}")
                    if is_improved:
                        row.improved.set(True)
                        row.toggle()
                        row.new_gpa.delete(0, "end")
                        row.new_gpa.insert(0, new_str)
                else:
                    self.add_row(c.name, c.semester, f"{c.credits:g}", f"{c.previous_gpa:g}", is_improved, new_str)
            self.calculate()
        except Exception as e:
            messagebox.showerror("Import Error", str(e))

    def _show_problem(self, text: str) -> None:
        self.current.configure(text="—", fg=INK)
        self.after.configure(text="—", fg=INK)
        self.change.configure(text="Nothing calculated yet.", fg=SUBTLE)
        self.standing_badge.configure(text="Standing: —")
        for value in self.stats.values():
            value.configure(text="—")
        self.working.configure(text="")
        self.message.configure(text=f"⚠  {text}", fg=BAD)

    def reset(self) -> None:
        for row in list(self.rows):
            row.destroy()
        self.rows.clear()
        for _ in range(self.STARTING_ROWS):
            self.add_row()
        self._current_calculated_credits = 0.0
        self._current_calculated_cgpa = 0.0
        self._show_problem("")
        self.change.configure(text="Fill in your courses, then press Calculate.", fg=SUBTLE)
        self.message.configure(text="")
        self.target_output.configure(text="Enter a target CGPA and planned remaining credits above.", fg=SUBTLE)
        self.target_cgpa_entry.delete(0, "end")
        self.remaining_credits_entry.delete(0, "end")
        self.rows[0].name.focus_set()


def main() -> None:
    CgpaApp().mainloop()


if __name__ == "__main__":
    main()
