"""Legacy-data preflight for academic.0005 (read-only, raw SQL against the academic.0004 schema).

MySQL DDL is not transactional, so academic.0005 runs this check BEFORE its first schema change:
when any blocking conflict exists the migration stops with nothing altered, and the operator
resolves each listed record deliberately. Nothing here deletes, merges, splits or rewrites data,
invents laboratory subject codes, MIS codes or enrollment evidence, or changes a primary key.

Blocking conflicts (each must be resolved by an authorized School Admin before migrating):

* ``subject_units_conflicts`` - subjects with BOTH lecture and laboratory units. Lecture and
  laboratory components are separate subject records; which value belongs to which record is an
  institutional decision, so neither value is discarded automatically.
* ``section_name_invalid_letter`` - a section name whose letter is outside A-D.
* ``section_name_ambiguous`` - a section name that cannot be normalized to "<year><letter>" for its
  own course and year level (for example "Section 1", or "2-A" stored under year level 1).
* ``section_canonical_duplicates`` - two sections that normalize to the same course/year/letter.
  They are never merged.

Informational (reported, handled safely by the migration or left for later approved work):
``pending_verification_onboardings`` (returned to an editable Draft that needs fresh confirmation;
no participation, clearance or fee record is created), ``offerings_without_mis_code`` (kept as
history; never usable for new onboarding), ``draft_curricula`` and ``subjects_with_classification``
(the retired classification column keeps its values).

``python manage.py academic_legacy_preflight`` prints the same report (counts and record IDs only,
never personal data) inside a READ ONLY transaction.
"""

import re

SECTION_LETTERS = ("A", "B", "C", "D")
BLOCKING = ("subject_units_conflicts", "section_name_invalid_letter", "section_name_ambiguous",
            "section_canonical_duplicates")
_SHORT = re.compile(r"(?P<year>[1-6])?-?(?P<letter>[A-Z])")


class LegacyConflict(Exception):
    def __init__(self, report):
        self.report = report
        blocking = {key: report[key] for key in BLOCKING if report[key]}
        super().__init__(f"academic.0005 refused: unresolved legacy academic data {blocking}. Nothing was changed. "
                         "Run 'manage.py academic_legacy_preflight' and resolve each record before migrating.")


def normalize_section_name(raw, course_code, year_level):
    """("A"|"1A"|"1-A"|"BSIT - 1A", ...) -> ("ok", letter) | ("invalid_letter", None) | ("ambiguous", None)."""
    if not isinstance(raw, str):
        return "ambiguous", None
    text = re.sub(r"\s+", "", raw).upper()
    code = re.sub(r"\s+", "", course_code or "").upper()
    if code and text.startswith(code):
        text = text[len(code):].lstrip("-")
    match = _SHORT.fullmatch(text)
    if match is None:
        return "ambiguous", None
    if match.group("year") is not None and int(match.group("year")) != year_level:
        return "ambiguous", None
    if match.group("letter") not in SECTION_LETTERS:
        return "invalid_letter", None
    return "ok", match.group("letter")


def _columns(cursor, table):
    cursor.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                   [table])
    return {row[0] for row in cursor.fetchall()}


def _ids(cursor, sql, params=()):
    cursor.execute(sql, list(params))
    return [row[0] for row in cursor.fetchall()]


def preflight(connection):
    """Report of legacy academic data. Read-only; works before and after academic.0005."""
    with connection.cursor() as cursor:
        report = {key: [] for key in BLOCKING}
        report["schema"] = "post_0005" if "section_letter" in _columns(cursor, "academic_sections") else "pre_0005"
        # Only meaningful before academic.0009 (AC-V06) merged the two columns into ``units``.
        if {"lecture_units", "lab_units"} <= _columns(cursor, "academic_subjects"):
            report["subject_units_conflicts"] = _ids(
                cursor, "SELECT subject_id FROM academic_subjects WHERE lecture_units IS NOT NULL AND lab_units IS NOT NULL "
                        "ORDER BY subject_id")
        if report["schema"] == "pre_0005":
            cursor.execute("SELECT s.section_id, s.name, s.year_level, s.course_id, c.code FROM academic_sections s "
                           "JOIN academic_courses c ON c.course_id = s.course_id ORDER BY s.section_id")
            canonical = {}
            for section_id, name, year_level, course_id, code in cursor.fetchall():
                outcome, letter = normalize_section_name(name, code, year_level)
                if outcome == "invalid_letter":
                    report["section_name_invalid_letter"].append(section_id)
                elif outcome == "ambiguous":
                    report["section_name_ambiguous"].append(section_id)
                else:
                    canonical.setdefault((course_id, year_level, letter), []).append(section_id)
            report["section_canonical_duplicates"] = [ids for ids in canonical.values() if len(ids) > 1]
        status_values = {"PendingVerification"}
        cursor.execute("SELECT COUNT(*) FROM academic_semester_onboardings WHERE status IN (%s)",
                       list(status_values))
        report["pending_verification_onboardings"] = cursor.fetchone()[0]
        offering_columns = _columns(cursor, "academic_subject_offerings")
        if "mis_code" in offering_columns:
            cursor.execute("SELECT COUNT(*) FROM academic_subject_offerings WHERE mis_code IS NULL")
        else:
            cursor.execute("SELECT COUNT(*) FROM academic_subject_offerings")
        report["offerings_without_mis_code"] = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM academic_curriculum_versions WHERE status = 'Draft'")
        report["draft_curricula"] = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM academic_subjects WHERE classification IS NOT NULL AND classification <> ''")
        report["subjects_with_classification"] = cursor.fetchone()[0]
        # AC-R02 (informational, never blocking): existing year-level plans with subjects in only one
        # semester. They are kept as they are; new and edited plans need both semesters.
        cursor.execute("SELECT curriculum_id, year_level FROM academic_curriculum_subjects GROUP BY curriculum_id, year_level "
                       "HAVING COUNT(DISTINCT term) < 2 ORDER BY curriculum_id, year_level")
        report["curriculum_plans_missing_a_semester"] = [list(row) for row in cursor.fetchall()]
    report["blocking"] = any(report[key] for key in BLOCKING)
    return report


def assert_safe(connection):
    report = preflight(connection)
    if report["blocking"]:
        raise LegacyConflict(report)
    return report


def section_letters(connection):
    """{section_id: letter} for every pre-0005 section (only after assert_safe passed)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT s.section_id, s.name, s.year_level, c.code FROM academic_sections s "
                       "JOIN academic_courses c ON c.course_id = s.course_id ORDER BY s.section_id")
        letters = {}
        for section_id, name, year_level, code in cursor.fetchall():
            outcome, letter = normalize_section_name(name, code, year_level)
            if outcome != "ok":
                raise LegacyConflict(preflight(connection))
            letters[section_id] = letter
    return letters
