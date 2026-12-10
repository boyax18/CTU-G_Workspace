"""FIN-05: the append-only other-revenue ledger.

Additive: one new table, no change to an existing row or column. Other revenue never references a student, fee
obligation, payment or receipt, so it cannot settle an obligation or be counted as a fee collection. Supporting
evidence reuses the private ``finance_evidence_files`` table from finance.0005 (UNIQUE one-to-one).

Rollback is refused before any DDL once a revenue entry exists: recorded financial evidence is never discarded by
reversing a migration. With none, rollback drops the empty table.
"""

import django.db.models.deletion
from decimal import Decimal

from django.conf import settings
from django.db import migrations, models

import apps.accounts.fields


def refuse_rollback_with_revenue(apps, schema_editor):
    """First reverse step, before any DDL: MySQL cannot roll back schema changes, so refuse up front."""
    db = schema_editor.connection.alias
    if apps.get_model("finance", "FinanceRevenue").objects.using(db).exists():
        raise RuntimeError(
            "finance.0006 rollback refused: other revenue exists. Recorded financial evidence is never discarded by "
            "a migration rollback.")


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0005_account_permission_role_scopes"),
        ("academic", "0010_class_owned_mis_code"),
        ("finance", "0005_expenses_evidence"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FinanceRevenue",
            fields=[
                ("revenue_id", models.AutoField(primary_key=True, serialize=False)),
                ("reference", models.CharField(editable=False, max_length=24, unique=True)),
                ("idempotency_key", models.CharField(editable=False, max_length=36, unique=True)),
                ("source", models.CharField(editable=False, max_length=120)),
                ("description", models.CharField(editable=False, max_length=300)),
                ("currency", models.CharField(db_default="PHP", default="PHP", editable=False, max_length=3)),
                ("amount", models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ("revenue_date", models.DateField(editable=False)),
                ("recorded_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ("acting_role", models.ForeignKey(blank=True, db_column="acting_role_id", editable=False, null=True,
                                                  on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                  to="access_control.role")),
                ("evidence", models.OneToOneField(blank=True, db_column="evidence_id", editable=False, null=True,
                                                  on_delete=django.db.models.deletion.PROTECT, related_name="revenue",
                                                  to="finance.financeevidence")),
                ("recorded_by", models.ForeignKey(db_column="recorded_by", editable=False,
                                                  on_delete=django.db.models.deletion.PROTECT,
                                                  related_name="finance_revenue_recorded",
                                                  to=settings.AUTH_USER_MODEL)),
                ("semester", models.ForeignKey(db_column="semester_id", editable=False,
                                               on_delete=django.db.models.deletion.PROTECT,
                                               related_name="finance_revenue", to="academic.semester")),
            ],
            options={
                "db_table": "finance_other_revenue",
                "indexes": [models.Index(fields=["semester", "revenue_date"], name="finance_revenue_period_idx"),
                            models.Index(fields=["recorded_by", "recorded_at"], name="finance_revenue_recorder_idx")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("currency", "PHP")), name="finance_revenue_currency_php"),
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0), ("amount__lte", Decimal("1000000.00"))),
                        name="finance_revenue_amount_positive"),
                ],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_revenue),
    ]
