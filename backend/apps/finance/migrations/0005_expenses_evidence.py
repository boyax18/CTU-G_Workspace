"""FIN-04: the append-only expense ledger and private supporting-evidence files.

Additive: two new tables, no change to an existing row or column. Expenses never reference fee obligations, so
settlement is unaffected. Evidence bytes are stored in the private database row (never public media storage); each
file belongs to at most one transaction (UNIQUE one-to-one from the transaction).

Rollback is refused before any DDL once an expense or an evidence file exists: recorded financial evidence is never
discarded by reversing a migration. With neither, rollback drops the two empty tables.
"""

import django.db.models.deletion
from decimal import Decimal

from django.conf import settings
from django.db import migrations, models

import apps.accounts.fields


def refuse_rollback_with_expenses(apps, schema_editor):
    """First reverse step, before any DDL: MySQL cannot roll back schema changes, so refuse up front."""
    db = schema_editor.connection.alias
    if (apps.get_model("finance", "FinanceExpense").objects.using(db).exists()
            or apps.get_model("finance", "FinanceEvidence").objects.using(db).exists()):
        raise RuntimeError(
            "finance.0005 rollback refused: expenses or evidence files exist. Recorded financial evidence is never "
            "discarded by a migration rollback.")


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0005_account_permission_role_scopes"),
        ("academic", "0010_class_owned_mis_code"),
        ("finance", "0004_cash_payments_receipts"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FinanceEvidence",
            fields=[
                ("evidence_id", models.AutoField(primary_key=True, serialize=False)),
                ("content", models.BinaryField(editable=False)),
                ("file_type", apps.accounts.fields.MySQLEnumField(
                    choices=[("png", "PNG image"), ("jpeg", "JPEG image"), ("pdf", "PDF document")], editable=False,
                    max_length=4)),
                ("byte_size", models.PositiveIntegerField(editable=False)),
                ("sha256", models.CharField(editable=False, max_length=64)),
                ("width", models.PositiveIntegerField(blank=True, editable=False, null=True)),
                ("height", models.PositiveIntegerField(blank=True, editable=False, null=True)),
                ("uploaded_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ("acting_role", models.ForeignKey(blank=True, db_column="acting_role_id", editable=False, null=True,
                                                  on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                  to="access_control.role")),
                ("uploaded_by", models.ForeignKey(db_column="uploaded_by", editable=False,
                                                  on_delete=django.db.models.deletion.PROTECT,
                                                  related_name="finance_evidence_uploaded",
                                                  to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "finance_evidence_files",
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("byte_size__gte", 1), ("byte_size__lte", 2097152)),
                                           name="finance_evidence_size_range"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("file_type", "pdf"), ("height__isnull", True), ("width__isnull", True)),
                            models.Q(("file_type__in", ["png", "jpeg"]), ("height__gte", 1),
                                     ("height__isnull", False), ("width__gte", 1), ("width__isnull", False)),
                            _connector="OR"),
                        name="finance_evidence_dimensions_consistent"),
                ],
            },
        ),
        migrations.CreateModel(
            name="FinanceExpense",
            fields=[
                ("expense_id", models.AutoField(primary_key=True, serialize=False)),
                ("reference", models.CharField(editable=False, max_length=24, unique=True)),
                ("idempotency_key", models.CharField(editable=False, max_length=36, unique=True)),
                ("category", apps.accounts.fields.MySQLEnumField(
                    choices=[("supplies", "Supplies"), ("events", "Events and activities"),
                             ("transportation", "Transportation"), ("printing", "Printing"), ("other", "Other")],
                    editable=False, max_length=14)),
                ("description", models.CharField(editable=False, max_length=300)),
                ("currency", models.CharField(db_default="PHP", default="PHP", editable=False, max_length=3)),
                ("amount", models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ("expense_date", models.DateField(editable=False)),
                ("recorded_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ("acting_role", models.ForeignKey(blank=True, db_column="acting_role_id", editable=False, null=True,
                                                  on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                  to="access_control.role")),
                ("evidence", models.OneToOneField(blank=True, db_column="evidence_id", editable=False, null=True,
                                                  on_delete=django.db.models.deletion.PROTECT, related_name="expense",
                                                  to="finance.financeevidence")),
                ("recorded_by", models.ForeignKey(db_column="recorded_by", editable=False,
                                                  on_delete=django.db.models.deletion.PROTECT,
                                                  related_name="finance_expenses_recorded",
                                                  to=settings.AUTH_USER_MODEL)),
                ("semester", models.ForeignKey(db_column="semester_id", editable=False,
                                               on_delete=django.db.models.deletion.PROTECT,
                                               related_name="finance_expenses", to="academic.semester")),
            ],
            options={
                "db_table": "finance_expenses",
                "indexes": [models.Index(fields=["semester", "expense_date"], name="finance_expense_period_idx"),
                            models.Index(fields=["recorded_by", "recorded_at"], name="finance_expense_recorder_idx")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("currency", "PHP")), name="finance_expense_currency_php"),
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0), ("amount__lte", Decimal("1000000.00"))),
                        name="finance_expense_amount_positive"),
                ],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_expenses),
    ]
