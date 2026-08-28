"""Calculation and validation logic for the CGPA Calculator.

Deliberately free of any GUI code so the arithmetic can be unit-tested alone.

Handles:
- Full transcript CGPA calculation (credit-weighted average)
- Semester-wise SGPA and cumulative totals
- Letter grade and numeric GPA conversions (4.0 scale)
- Course improvement / retake simulation (grade replacement)
- Target CGPA planning and future credit forecasting
- Academic standing classification
- JSON / CSV export and import helpers
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any

MAX_GPA = 4.0
CREDIT_LIMIT = 12.0
COURSE_LIMIT = 120
MIN_THEORY = 1
MAX_THEORY = 2
MIN_LABS = 0
MAX_LABS = 2
MAX_COURSES = MAX_THEORY + MAX_LABS

THEORY = "Theory"
LAB = "Lab"
COURSE = "Course"

# Standard 4.0 Letter Grade to Grade Point Mapping
GRADE_SCALE: dict[str, float] = {
    "A+": 4.00,
    "A": 4.00,
    "A-": 3.66,
    "B+": 3.33,
    "B": 3.00,
    "B-": 2.66,
    "C+": 2.33,
    "C": 2.00,
    "C-": 1.66,
    "D+": 1.33,
    "D": 1.00,
    "F": 0.00,
}


class ValidationError(ValueError):
    """Raised when a user-supplied value is missing or out of range."""

    def __init__(self, field_name: str, message: str) -> None:
        super().__init__(f"{field_name} {message}")
        self.field_name = field_name
        self.message = message


def parse_number(raw: str, field_name: str, *, minimum: float, maximum: float) -> float:
    """Parse a user-entered string into a float inside [minimum, maximum]."""
    text = (raw or "").strip()
    if not text:
        raise ValidationError(field_name, "is required.")
    try:
        value = float(text)
    except ValueError:
        raise ValidationError(field_name, f"must be a number (got {text!r}).") from None
    if not math.isfinite(value):
        raise ValidationError(field_name, "must be a finite number.")
    if not minimum <= value <= maximum:
        raise ValidationError(
            field_name, f"must be between {minimum:g} and {maximum:g} (got {value:g})."
        )
    return value


def parse_grade_or_gpa(raw: str, field_name: str) -> float:
    """Parse either a letter grade (e.g. 'A', 'B+', 'C-') or a numeric GPA (0.0 - 4.0)."""
    text = (raw or "").strip()
    if not text:
        raise ValidationError(field_name, "is required.")
    
    # Check if it matches a letter grade
    upper_grade = text.upper()
    if upper_grade in GRADE_SCALE:
        return GRADE_SCALE[upper_grade]
    
    # Otherwise attempt to parse as a numeric GPA
    return parse_number(text, field_name, minimum=0.0, maximum=MAX_GPA)


def grade_to_letter(gpa: float) -> str:
    """Return the closest standard letter grade for a given numeric GPA."""
    if gpa >= 3.83:
        return "A"
    if gpa >= 3.50:
        return "A-"
    if gpa >= 3.17:
        return "B+"
    if gpa >= 2.83:
        return "B"
    if gpa >= 2.50:
        return "B-"
    if gpa >= 2.17:
        return "C+"
    if gpa >= 1.83:
        return "C"
    if gpa >= 1.50:
        return "C-"
    if gpa >= 1.17:
        return "D+"
    if gpa >= 0.50:
        return "D"
    return "F"


def academic_standing(cgpa: float) -> str:
    """Determine academic standing / honor category based on CGPA."""
    if cgpa >= 3.70:
        return "Summa Cum Laude / Dean's High Honors"
    if cgpa >= 3.50:
        return "Dean's Honor List / Distinction"
    if cgpa >= 3.00:
        return "Good Standing / Merit"
    if cgpa >= 2.00:
        return "Satisfactory Standing"
    if cgpa >= 1.70:
        return "Academic Warning"
    return "Academic Probation"


@dataclass(frozen=True)
class Course:
    """One course in the transcript or repeated."""

    name: str
    kind: str
    credits: float
    previous_gpa: float
    new_gpa: float
    semester: str = ""

    @property
    def previous_points(self) -> float:
        return self.credits * self.previous_gpa

    @property
    def new_points(self) -> float:
        return self.credits * self.new_gpa

    @property
    def gain(self) -> float:
        return self.new_points - self.previous_points

    @property
    def label(self) -> str:
        return self.name.strip() or f"Untitled {self.kind}"

    @property
    def letter_grade(self) -> str:
        return grade_to_letter(self.previous_gpa)

    @property
    def new_letter_grade(self) -> str:
        return grade_to_letter(self.new_gpa)


@dataclass(frozen=True)
class Prediction:
    """Everything the results panel needs to render after course improvements."""

    total_credits: float
    current_cgpa: float
    current_points: float
    previous_points: float
    new_points: float
    predicted_points: float
    predicted_cgpa: float
    summer_credits: float
    summer_gpa: float
    delta: float
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TargetPrediction:
    """Result of planning future semesters to achieve a target CGPA."""

    target_cgpa: float
    current_cgpa: float
    current_credits: float
    remaining_credits: float
    total_future_credits: float
    required_gpa: float
    is_achievable: bool
    max_possible_cgpa: float
    min_possible_cgpa: float
    message: str


def check_course_mix(courses: list[Course]) -> None:
    """Legacy helper for summer course mix rules."""
    theory = sum(1 for course in courses if course.kind == THEORY)
    labs = sum(1 for course in courses if course.kind == LAB)
    if theory < MIN_THEORY:
        raise ValidationError("Course mix", f"needs at least {MIN_THEORY} theory course.")
    if theory > MAX_THEORY:
        raise ValidationError("Course mix", f"allows at most {MAX_THEORY} theory courses.")
    if not MIN_LABS <= labs <= MAX_LABS:
        raise ValidationError("Course mix", f"allows {MIN_LABS} to {MAX_LABS} lab courses.")
    if len(courses) > MAX_COURSES:
        raise ValidationError("Course mix", f"allows at most {MAX_COURSES} courses.")


def transcript_totals(courses: list[Course]) -> tuple[float, float, float]:
    """Return (total credits, quality points, CGPA) for a list of courses.

    Reads each course's previous grade (the one actually on record).
    """
    if not courses:
        raise ValidationError("Course list", "must hold at least one course.")
    total_credits = sum(course.credits for course in courses)
    if total_credits <= 0:
        raise ValidationError("Total credits", "must be greater than 0.")
    points = sum(course.previous_points for course in courses)
    return total_credits, points, points / total_credits


def semester_totals(courses: list[Course]) -> dict[str, dict[str, float]]:
    """Group courses by semester and calculate credits, points, and SGPA for each."""
    semesters: dict[str, list[Course]] = {}
    for course in courses:
        sem_name = course.semester.strip() or "General"
        semesters.setdefault(sem_name, []).append(course)

    breakdown: dict[str, dict[str, float]] = {}
    for sem_name, sem_courses in semesters.items():
        cr = sum(c.credits for c in sem_courses)
        pts = sum(c.previous_points for c in sem_courses)
        sgpa = (pts / cr) if cr > 0 else 0.0
        breakdown[sem_name] = {
            "credits": cr,
            "points": pts,
            "sgpa": sgpa,
            "course_count": len(sem_courses),
        }
    return breakdown


def apply_replacements(
    total_credits: float, current_cgpa: float, courses: list[Course]
) -> Prediction:
    """Swap old quality points for new ones, leaving total credits constant."""
    if total_credits <= 0:
        raise ValidationError("Total credits earned", "must be greater than 0.")

    improved_credits = sum(course.credits for course in courses)
    current_points = total_credits * current_cgpa
    previous_points = sum(course.previous_points for course in courses)
    new_points = sum(course.new_points for course in courses)
    predicted_points = current_points - previous_points + new_points
    predicted_cgpa = predicted_points / total_credits
    improved_gpa = new_points / improved_credits if improved_credits else 0.0

    warnings: list[str] = []
    if improved_credits > total_credits:
        warnings.append(
            "Repeated credits exceed your total credits earned — check the numbers, "
            "since a repeated course should already be counted in that total."
        )
    if predicted_cgpa > MAX_GPA:
        warnings.append(
            f"The result is above the {MAX_GPA:.1f} scale maximum, which means the "
            "inputs are inconsistent (usually a previous GPA entered too low)."
        )
    if predicted_cgpa < 0:
        warnings.append("The result is below 0.00, so at least one input is inconsistent.")

    return Prediction(
        total_credits=total_credits,
        current_cgpa=current_cgpa,
        current_points=current_points,
        previous_points=previous_points,
        new_points=new_points,
        predicted_points=predicted_points,
        predicted_cgpa=predicted_cgpa,
        summer_credits=improved_credits,
        summer_gpa=improved_gpa,
        delta=predicted_cgpa - current_cgpa,
        warnings=warnings,
    )


def predict(total_credits: float, current_cgpa: float, courses: list[Course]) -> Prediction:
    """Summer-app entry point for backwards compatibility."""
    check_course_mix(courses)
    return apply_replacements(total_credits, current_cgpa, courses)


def calculate_target_gpa(
    current_credits: float,
    current_cgpa: float,
    target_cgpa: float,
    remaining_credits: float,
) -> TargetPrediction:
    """Calculate the average GPA needed across remaining credits to hit target CGPA."""
    if current_credits < 0:
        raise ValidationError("Current credits", "cannot be negative.")
    if current_cgpa < 0 or current_cgpa > MAX_GPA:
        raise ValidationError("Current CGPA", f"must be between 0.0 and {MAX_GPA:.2f}.")
    if target_cgpa < 0 or target_cgpa > MAX_GPA:
        raise ValidationError("Target CGPA", f"must be between 0.0 and {MAX_GPA:.2f}.")
    if remaining_credits <= 0:
        raise ValidationError("Remaining credits", "must be greater than 0.")

    total_future_credits = current_credits + remaining_credits
    current_points = current_credits * current_cgpa
    target_total_points = total_future_credits * target_cgpa
    required_points = target_total_points - current_points
    required_gpa = required_points / remaining_credits

    max_possible_cgpa = (current_points + (remaining_credits * MAX_GPA)) / total_future_credits
    min_possible_cgpa = (current_points + (remaining_credits * 0.0)) / total_future_credits

    if required_gpa > MAX_GPA:
        is_achievable = False
        message = (
            f"Target {target_cgpa:.2f} is mathematically unreachable in {remaining_credits:g} "
            f"credits. Maximum possible CGPA is {max_possible_cgpa:.2f} (scoring {MAX_GPA:.2f} in all)."
        )
    elif required_gpa < 0.0:
        is_achievable = True
        message = (
            f"Target {target_cgpa:.2f} is already secured! Even with 0.0 GPA in remaining credits, "
            f"your minimum CGPA would be {min_possible_cgpa:.2f}."
        )
    else:
        is_achievable = True
        message = (
            f"You need an average GPA of {required_gpa:.2f} ({grade_to_letter(required_gpa)}) "
            f"across your remaining {remaining_credits:g} credits."
        )

    return TargetPrediction(
        target_cgpa=target_cgpa,
        current_cgpa=current_cgpa,
        current_credits=current_credits,
        remaining_credits=remaining_credits,
        total_future_credits=total_future_credits,
        required_gpa=required_gpa,
        is_achievable=is_achievable,
        max_possible_cgpa=max_possible_cgpa,
        min_possible_cgpa=min_possible_cgpa,
        message=message,
    )


# -----------------------------------------------------------------------------
# Data Import and Export Helpers
# -----------------------------------------------------------------------------

def transcript_to_records(courses: list[Course]) -> list[dict[str, Any]]:
    """Convert a list of Course objects into a serializable list of dicts."""
    records = []
    for c in courses:
        records.append({
            "name": c.name,
            "kind": c.kind,
            "credits": c.credits,
            "previous_gpa": c.previous_gpa,
            "new_gpa": c.new_gpa,
            "semester": c.semester,
            "improved": c.previous_gpa != c.new_gpa,
        })
    return records


def records_to_transcript(records: list[dict[str, Any]]) -> list[Course]:
    """Convert records from JSON/CSV into a list of Course objects."""
    courses: list[Course] = []
    for r in records:
        name = str(r.get("name", "")).strip()
        kind = str(r.get("kind", COURSE)).strip()
        credits = float(r.get("credits", 3.0))
        prev_gpa = float(r.get("previous_gpa", r.get("gpa", 0.0)))
        new_gpa = float(r.get("new_gpa", prev_gpa))
        semester = str(r.get("semester", "")).strip()
        courses.append(Course(name, kind, credits, prev_gpa, new_gpa, semester))
    return courses


def export_transcript_json(courses: list[Course], filepath: str) -> None:
    """Save transcript courses to a JSON file."""
    data = transcript_to_records(courses)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def import_transcript_json(filepath: str) -> list[Course]:
    """Load transcript courses from a JSON file."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return records_to_transcript(data)


def export_transcript_csv(courses: list[Course], filepath: str) -> None:
    """Save transcript courses to a CSV file."""
    fieldnames = ["name", "kind", "credits", "previous_gpa", "new_gpa", "semester"]
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for c in courses:
            writer.writerow({
                "name": c.name,
                "kind": c.kind,
                "credits": c.credits,
                "previous_gpa": c.previous_gpa,
                "new_gpa": c.new_gpa,
                "semester": c.semester,
            })


def import_transcript_csv(filepath: str) -> list[Course]:
    """Load transcript courses from a CSV file."""
    courses: list[Course] = []
    with open(filepath, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            courses.append(Course(
                name=row.get("name", ""),
                kind=row.get("kind", COURSE),
                credits=float(row.get("credits", 3.0)),
                previous_gpa=float(row.get("previous_gpa", row.get("gpa", 0.0))),
                new_gpa=float(row.get("new_gpa", row.get("previous_gpa", 0.0))),
                semester=row.get("semester", ""),
            ))
    return courses
