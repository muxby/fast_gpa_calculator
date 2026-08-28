"""Interactive CGPA calculator with course improvement and target planning.

Features:
- Calculate overall CGPA, total credits, quality points, and academic standing.
- Supports both Letter Grades (A, B+, C, etc.) and numeric GPA inputs (0.00 - 4.00).
- Course Retake / Improvement Simulator with quality point replacements.
- Target CGPA Goal Planner (forecasting GPA required over future credits).
- Save and load transcript records (JSON/CSV).

Run:  python cgpa_calculator.py
"""

from __future__ import annotations

import sys

from gpa_core import (
    COURSE,
    COURSE_LIMIT,
    CREDIT_LIMIT,
    MAX_GPA,
    Course,
    Prediction,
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
)
from gpa_core import transcript_totals as totals

RULE = "-" * 64


def ask_text(prompt: str) -> str:
    """Read one line, exiting cleanly on Ctrl+C or end of input."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        sys.exit(0)


def ask_number(prompt: str, field_name: str, low: float, high: float) -> float:
    """Keep asking until the answer parses and lands inside [low, high]."""
    while True:
        try:
            return parse_number(ask_text(prompt), field_name, minimum=low, maximum=high)
        except ValidationError as error:
            print(f"   ! {error}")


def ask_grade_or_gpa(prompt: str, field_name: str) -> float:
    """Keep asking until the answer is a valid letter grade (e.g. A, B+) or numeric GPA."""
    while True:
        try:
            return parse_grade_or_gpa(ask_text(prompt), field_name)
        except ValidationError as error:
            print(f"   ! {error}")


def ask_int(prompt: str, field_name: str, low: int, high: int) -> int:
    """Like ask_number, but rejects fractions."""
    while True:
        value = ask_number(prompt, field_name, low, high)
        if value.is_integer():
            return int(value)
        print(f"   ! {field_name} must be a whole number.")


def ask_yes_no(prompt: str) -> bool:
    """Yes or no, defaulting to no on a bare Enter."""
    while True:
        answer = ask_text(prompt).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print("   ! Please answer y or n.")


def collect_courses() -> list[Course]:
    """Ask for every course on the transcript."""
    count = ask_int(
        f"How many courses have you taken? (1-{COURSE_LIMIT}): ",
        "Course count", 1, COURSE_LIMIT,
    )
    courses: list[Course] = []
    for index in range(1, count + 1):
        print(f"\nCourse {index} of {count}")
        name = ask_text("   Course name (optional): ") or f"Course {index}"
        credits = ask_number(
            "   Credit hours: ", f"Course {index} credit hours", 0.5, CREDIT_LIMIT
        )
        gpa = ask_grade_or_gpa("   GPA obtained: ", f"Course {index} GPA")
        # previous == new for now; improving a course is what makes them differ.
        courses.append(Course(name, COURSE, credits, gpa, gpa))
    return courses


def print_transcript(courses: list[Course]) -> tuple[float, float, float]:
    total_credits, points, cgpa = totals(courses)
    print(f"\n{RULE}\nYOUR RECORD\n{RULE}")
    print(f"{'#':<4}{'Course':<27}{'Credits':>9}{'GPA':>7}{'Points':>10}")
    for index, course in enumerate(courses, start=1):
        print(
            f"{index:<4}{course.name[:26]:<27}{course.credits:>9g}"
            f"{course.previous_gpa:>7.2f}{course.previous_points:>10.2f}"
        )
    print(RULE)
    print(f"{'':<4}{'Total':<27}{total_credits:>9g}{'':>7}{points:>10.2f}")
    print(
        f"\nOverall CGPA:  {points:.2f} points / {total_credits:g} credits"
        f"  =  {cgpa:.4f}  ({cgpa:.2f})"
    )
    print(f"Academic Standing: {academic_standing(cgpa)}")
    return total_credits, points, cgpa


def collect_improvements(courses: list[Course]) -> list[Course]:
    """Ask which courses were repeated and what the new GPA was."""
    if not ask_yes_no("\nDid you improve (repeat) any of these courses? [y/N]: "):
        return []

    limit = len(courses)
    how_many = ask_int(
        f"   How many courses did you improve? (1-{limit}): ", "Improved count", 1, limit
    )
    picked: dict[int, Course] = {}
    for slot in range(1, how_many + 1):
        print(f"\nImproved course {slot} of {how_many}")
        while True:
            number = ask_int(
                f"   Which course number? (1-{limit}): ", "Course number", 1, limit
            )
            if number not in picked:
                break
            print("   ! You already improved that one - pick a different number.")
        base = courses[number - 1]
        new_gpa = ask_grade_or_gpa(
            f"   New GPA for {base.name} (was {base.previous_gpa:.2f}): ",
            f"{base.name} new GPA",
        )
        picked[number] = Course(base.name, base.kind, base.credits, base.previous_gpa, new_gpa)
    return [picked[number] for number in sorted(picked)]


def print_improvement(result: Prediction, improvements: list[Course]) -> None:
    print(f"\n{RULE}\nAFTER IMPROVEMENT\n{RULE}")
    for course in improvements:
        print(
            f"   {course.name[:26]:<27}{course.credits:>4g} cr    "
            f"{course.previous_gpa:.2f} -> {course.new_gpa:.2f}    {course.gain:+.2f} points"
        )
    print(RULE)
    print(f"Points removed:     -{result.previous_points:.2f}")
    print(f"Points added:       +{result.new_points:.2f}")
    print(f"Improved credits:    {result.summer_credits:g}")
    print(f"Improvement GPA:     {result.summer_gpa:.2f}")
    print(
        f"\nNew CGPA:  ({result.current_points:.2f} - {result.previous_points:.2f}"
        f" + {result.new_points:.2f}) / {result.total_credits:g}"
        f"  =  {result.predicted_cgpa:.4f}  ({result.predicted_cgpa:.2f})"
    )
    if abs(result.delta) < 0.00005:
        print("Change:    none - the new grades match the old ones.")
    else:
        direction = "up" if result.delta > 0 else "down"
        print(
            f"Change:    {direction} {abs(result.delta):.4f}    "
            f"{result.current_cgpa:.2f} -> {result.predicted_cgpa:.2f}"
        )
    print(f"New Standing:       {academic_standing(result.predicted_cgpa)}")
    for warning in result.warnings:
        print(f"\n!  {warning}")


def target_cgpa_planner(current_credits: float, current_cgpa: float) -> None:
    """Guide user through calculating required future GPA to reach a target CGPA."""
    print(f"\n{RULE}\nTARGET CGPA GOAL PLANNER\n{RULE}")
    print(f"Current Status: {current_credits:g} credits completed with CGPA {current_cgpa:.2f}")
    target = ask_number(
        f"Enter your Target CGPA (0.0 - {MAX_GPA:.2f}): ", "Target CGPA", 0.0, MAX_GPA
    )
    remaining_cr = ask_number(
        "Enter total remaining credits planned (e.g. 15, 30, 60): ", "Remaining credits", 0.5, 300.0
    )
    plan: TargetPrediction = calculate_target_gpa(current_credits, current_cgpa, target, remaining_cr)
    print(f"\n{RULE}")
    print(f"Target CGPA:           {plan.target_cgpa:.2f}")
    print(f"Total Future Credits:  {plan.total_future_credits:g} ({current_credits:g} earned + {remaining_cr:g} remaining)")
    print(f"Max Possible CGPA:     {plan.max_possible_cgpa:.2f} (with straight 4.0 in remaining credits)")
    print(f"Min Possible CGPA:     {plan.min_possible_cgpa:.2f} (with 0.0 in remaining credits)")
    if plan.is_achievable:
        if plan.required_gpa < 0.0:
            print("Status:  Target already achieved! Your current performance guarantees this goal.")
        else:
            letter = grade_to_letter(plan.required_gpa)
            print(f"Required GPA:          {plan.required_gpa:.2f} (Average grade: {letter})")
            print(f"Status:                Achievable! {plan.message}")
    else:
        print(f"Status:                Unreachable! {plan.message}")
    print(RULE)


def main() -> None:
    print("CGPA CALCULATOR")
    print(f"Enter each course you have taken. Grades are on a {MAX_GPA:.2f} scale.")
    courses = collect_courses()
    total_credits, _points, cgpa = print_transcript(courses)

    improvements = collect_improvements(courses)
    if not improvements:
        print("\nNo improvements entered, so your CGPA stays as it is.")
        return

    print_improvement(apply_replacements(total_credits, cgpa, improvements), improvements)


if __name__ == "__main__":
    main()
