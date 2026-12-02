"""Schema reconciliation: Django models vs the ACTUAL migrated isolated MySQL schema (academic, clearance, finance, signatures).

Run: python manage.py test apps.academic.test_schema_reconciliation --settings=config.test_settings --noinput

The disposable database is created by applying every migration, so this compares (2) models with
(4) the real MySQL schema produced by (3) the migrations: every table, column, nullability, named
UNIQUE/CHECK constraint and foreign key of the implemented academic, clearance and finance models.
Set CTUG_SCHEMA_DBML_OUT to a file path to write the introspected tables as DBML (the source of the
"Implemented" section of docs/database/full_schema.dbml); nothing is written otherwise.
"""

import os

from django.apps import apps
from django.db import connection
from django.test import TransactionTestCase

APP_LABELS = ("academic", "clearance", "finance", "signatures")  # MT-04 adds the signatures app


def _rows(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, list(params))
        return cursor.fetchall()


def live_schema():
    tables = {}
    for name, column, ctype, nullable, default, key, extra in _rows(
            "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, COLUMN_KEY, EXTRA "
            "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME, ORDINAL_POSITION"):
        tables.setdefault(name, {"columns": {}, "constraints": {}, "fks": set(), "uniques": {}})
        tables[name]["columns"][column] = {"type": ctype, "null": nullable == "YES", "default": default, "key": key,
                                           "extra": extra}
    for name, constraint, kind in _rows(
            "SELECT TABLE_NAME, CONSTRAINT_NAME, CONSTRAINT_TYPE FROM information_schema.TABLE_CONSTRAINTS "
            "WHERE TABLE_SCHEMA = DATABASE()"):
        if name in tables:
            tables[name]["constraints"][constraint] = kind
    for name, column, ref_table, ref_column in _rows(
            "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME FROM "
            "information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL"):
        if name in tables:
            tables[name]["fks"].add((column, ref_table, ref_column))
    for name, index, column, non_unique in _rows(
            "SELECT TABLE_NAME, INDEX_NAME, COLUMN_NAME, NON_UNIQUE FROM information_schema.STATISTICS "
            "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX"):
        if name in tables and not non_unique and index != "PRIMARY":
            tables[name]["uniques"].setdefault(index, []).append(column)
    return tables


def implemented_models():
    return [m for label in APP_LABELS for m in apps.get_app_config(label).get_models() if m._meta.managed]


def to_dbml(schema, models):
    lines = []
    for model in models:
        table = model._meta.db_table
        live = schema[table]
        lines.append(f"Table {table} {{")
        for column, info in live["columns"].items():
            attrs = []
            if info["key"] == "PRI":
                attrs.append("pk")
            if "auto_increment" in info["extra"]:
                attrs.append("increment")
            if not info["null"]:
                attrs.append("not null")
            if info["default"] is not None:
                default = str(info["default"])
                attrs.append("default: `CURRENT_TIMESTAMP`" if default.upper() in ("CURRENT_TIMESTAMP", "NOW()")
                             else f"default: '{default}'")
            ctype = info["type"]
            if " " in ctype and not ctype.startswith("enum"):
                ctype = f'"{ctype}"'
            lines.append(f"  {column} {ctype}" + (f" [{', '.join(attrs)}]" if attrs else ""))
        uniques = sorted((n, cols) for n, cols in live["uniques"].items())
        if uniques:
            lines.append("")
            lines.append("  indexes {")
            for name, cols in uniques:
                cols_text = cols[0] if len(cols) == 1 else f"({', '.join(cols)})"
                lines.append(f"    {cols_text} [unique, name: '{name}']")
            lines.append("  }")
        checks = sorted(n for n, k in live["constraints"].items() if k == "CHECK")
        if checks:
            lines.append(f"  Note: 'CHECK constraints: {', '.join(checks)}'")
        lines.append("}")
        lines.append("")
    for model in models:
        table = model._meta.db_table
        for column, ref_table, ref_column in sorted(schema[table]["fks"]):
            lines.append(f"Ref: {table}.{column} > {ref_table}.{ref_column}")
    return "\n".join(lines) + "\n"


class SchemaReconciliationTests(TransactionTestCase):
    def test_models_match_the_migrated_mysql_schema(self):
        schema = live_schema()
        for model in implemented_models():
            table = model._meta.db_table
            with self.subTest(table=table):
                self.assertIn(table, schema, "migrations did not create the model's table")
                live = schema[table]
                fields = [f for f in model._meta.concrete_fields]
                self.assertEqual({f.column for f in fields}, set(live["columns"]), "column set differs")
                for field in fields:
                    self.assertEqual(live["columns"][field.column]["null"], field.null, f"nullability of {field.column}")
                for constraint in model._meta.constraints:
                    self.assertIn(constraint.name, live["constraints"], f"constraint {constraint.name} missing")
                for field in fields:
                    if field.remote_field is not None and field.db_constraint:
                        target = field.remote_field.model._meta
                        self.assertIn((field.column, target.db_table, target.get_field(field.remote_field.field_name).column),
                                      live["fks"], f"foreign key {field.column}")
                if model._meta.unique_together:
                    self.fail("unique_together is not used by these models")
        out = os.environ.get("CTUG_SCHEMA_DBML_OUT")
        if out:
            with open(out, "w", encoding="utf-8") as handle:
                handle.write(to_dbml(schema, implemented_models()))

    def test_revised_rules_are_real_database_constraints(self):
        schema = live_schema()
        expected = {
            "academic_subjects": {"academic_subjects_units_range": "CHECK"},  # AC-V06: exclusivity CHECK removed
            "academic_sections": {"academic_sections_canonical_unique": "UNIQUE", "academic_sections_letter_valid": "CHECK"},
            "academic_curriculum_versions": {"academic_curricula_plan_label_unique": "UNIQUE",
                                             "academic_curricula_year_level_range": "CHECK"},
            "academic_curriculum_subjects": {"academic_curriculum_plan_subject_unique": "UNIQUE"},
            "academic_subject_offerings": {"academic_offerings_semester_mis_unique": "UNIQUE",
                                           "academic_offerings_mis_code_not_blank": "CHECK",
                                           "academic_offerings_natural_key": "UNIQUE"},
            "academic_semester_participations": {"academic_participation_basis_consistent": "CHECK"},
            "academic_teaching_assignments": {"academic_teaching_one_active": "UNIQUE"},
        }
        for table, constraints in expected.items():
            for name, kind in constraints.items():
                with self.subTest(table=table, constraint=name):
                    self.assertEqual(schema[table]["constraints"].get(name), kind)
        for gone in ("academic_sections_unique", "academic_curricula_course_label_unique", "academic_curriculum_subject_unique",
                     "academic_subjects_units_exclusive"):
            self.assertFalse(any(gone in t["constraints"] for t in schema.values()), gone)
        self.assertEqual(schema["academic_subject_offerings"]["columns"]["mis_code"]["type"], "varchar(20)")
        # AC-V06 (academic.0009): one nullable DECIMAL(3,1) Units column; the classified columns are gone.
        units = schema["academic_subjects"]["columns"]["units"]
        self.assertEqual((units["type"], units["null"]), ("decimal(3,1)", True))
        self.assertFalse({"lecture_units", "lab_units"} & set(schema["academic_subjects"]["columns"]))
        subject_mis = schema["academic_subjects"]["columns"]["mis_code"]
        adviser = schema["academic_sections"]["columns"]["adviser_account_id"]
        self.assertEqual((subject_mis["type"], subject_mis["null"], subject_mis["key"]), ("varchar(20)", True, ""))
        self.assertEqual((adviser["type"], adviser["null"]), ("int", True))
        self.assertIn(("adviser_account_id", "accounts", "account_id"), schema["academic_sections"]["fks"])
        self.assertTrue(schema["academic_semester_participations"]["columns"]["evidence_id"]["null"])
        self.assertEqual(schema["academic_semester_onboardings"]["columns"]["status"]["type"], "enum('Draft','Completed')")
        # AC-V04 (academic.0008): reversible deactivation is a real ENUM value guarded by the lifecycle CHECK.
        self.assertEqual(schema["semesters"]["columns"]["status"]["type"],
                         "enum('Draft','Active','Closed','Archived','Deactivated')")
        self.assertEqual(schema["semesters"]["constraints"].get("semesters_lifecycle_consistent"), "CHECK")
        self.assertEqual(schema["semesters"]["constraints"].get("semesters_active_slot_matches_status"), "CHECK")
        self.assertIn("classification", schema["academic_subjects"]["columns"])  # retired, preserved, not dropped
