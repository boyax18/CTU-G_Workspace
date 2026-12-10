"""FIN-03: the append-only cash payment ledger and one receipt per payment.

Additive: two new tables, no change to an existing row or column. Fee obligations keep their snapshot, and
their settlement columns (finance.0003) are maintained by apps.finance.payments from now on.

Receipt numbers are entered by the Treasurer (never generated); ``receipt_number_key`` is UNIQUE across all
receipts, matching the original SSG Finance ``uq_receipt_number`` scope. Receipts reference the exact
signature version the processing Treasurer authorized for that receipt (PROTECT), or none.

Rollback is refused before any DDL once a payment exists: recorded cash evidence is never discarded by
reversing a migration. With no payment, rollback drops the two empty tables.
"""

import django.db.models.deletion
from decimal import Decimal

from django.conf import settings
from django.db import migrations, models

import apps.accounts.fields


def refuse_rollback_with_payments(apps, schema_editor):
    """First reverse step, before any DDL: MySQL cannot roll back schema changes, so refuse up front."""
    db = schema_editor.connection.alias
    if apps.get_model("finance", "FeePayment").objects.using(db).exists():
        raise RuntimeError(
            "finance.0004 rollback refused: cash payments exist. Recorded payments and receipts are never "
            "discarded by a migration rollback.")


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0005_account_permission_role_scopes"),
        ("academic", "0010_class_owned_mis_code"),
        ("finance", "0003_collection_settings_settlement"),
        ("signatures", "0001_signatures"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FeePayment",
            fields=[
                ("payment_id", models.AutoField(primary_key=True, serialize=False)),
                ("sequence", models.PositiveSmallIntegerField(editable=False)),
                ("reference", models.CharField(editable=False, max_length=24, unique=True)),
                ("idempotency_key", models.CharField(editable=False, max_length=36, unique=True)),
                ("currency", models.CharField(db_default="PHP", default="PHP", editable=False, max_length=3)),
                ("amount", models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ("balance_before", models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ("balance_after", models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ("method", apps.accounts.fields.MySQLEnumField(choices=[("Cash", "Cash")], db_default="Cash",
                                                               default="Cash", editable=False, max_length=4)),
                ("recorded_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ("acting_role", models.ForeignKey(blank=True, db_column="acting_role_id", editable=False, null=True,
                                                  on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                  to="access_control.role")),
                ("obligation", models.ForeignKey(db_column="obligation_id", editable=False,
                                                 on_delete=django.db.models.deletion.PROTECT, related_name="payments",
                                                 to="finance.feeobligation")),
                ("processed_by", models.ForeignKey(db_column="processed_by", editable=False,
                                                   on_delete=django.db.models.deletion.PROTECT,
                                                   related_name="fee_payments_processed", to=settings.AUTH_USER_MODEL)),
                ("semester", models.ForeignKey(db_column="semester_id", editable=False,
                                               on_delete=django.db.models.deletion.PROTECT, related_name="fee_payments",
                                               to="academic.semester")),
                ("student", models.ForeignKey(db_column="student_account_id", editable=False,
                                              on_delete=django.db.models.deletion.PROTECT, related_name="fee_payments",
                                              to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "finance_fee_payments",
                "indexes": [models.Index(fields=["semester", "recorded_at"], name="finance_payment_period_idx"),
                            models.Index(fields=["processed_by", "recorded_at"], name="finance_payment_processor_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("obligation", "sequence"), name="finance_payment_sequence_unique"),
                    models.CheckConstraint(condition=models.Q(("currency", "PHP")), name="finance_payment_currency_php"),
                    models.CheckConstraint(condition=models.Q(("method", "Cash")), name="finance_payment_cash_only"),
                    models.CheckConstraint(condition=models.Q(("sequence__gte", 1)), name="finance_payment_sequence_positive"),
                    models.CheckConstraint(condition=models.Q(("amount__gt", 0), ("amount__lte", Decimal("100000.00"))),
                                           name="finance_payment_amount_positive"),
                    models.CheckConstraint(
                        condition=models.Q(("balance_after", models.F("balance_before") - models.F("amount")),
                                           ("balance_after__gte", 0), ("balance_before__lte", Decimal("100000.00"))),
                        name="finance_payment_balance_consistent"),
                ],
            },
        ),
        migrations.CreateModel(
            name="FeeReceipt",
            fields=[
                ("receipt_id", models.AutoField(primary_key=True, serialize=False)),
                ("receipt_number", models.CharField(editable=False, max_length=50)),
                ("receipt_number_key", models.CharField(editable=False, max_length=50, unique=True)),
                ("issued_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ("content", models.JSONField(editable=False)),
                ("content_sha256", models.CharField(editable=False, max_length=64)),
                ("signature_sha256", models.CharField(blank=True, editable=False, max_length=64, null=True)),
                ("issued_by", models.ForeignKey(db_column="issued_by", editable=False,
                                                on_delete=django.db.models.deletion.PROTECT,
                                                related_name="fee_receipts_issued", to=settings.AUTH_USER_MODEL)),
                ("payment", models.OneToOneField(db_column="payment_id", editable=False,
                                                 on_delete=django.db.models.deletion.PROTECT, related_name="receipt",
                                                 to="finance.feepayment")),
                ("signature", models.ForeignKey(blank=True, db_column="signature_id", editable=False, null=True,
                                                on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                to="signatures.signature")),
            ],
            options={
                "db_table": "finance_fee_receipts",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(models.Q(("signature__isnull", True), ("signature_sha256__isnull", True)),
                                           models.Q(("signature__isnull", False), ("signature_sha256__isnull", False)),
                                           _connector="OR"),
                        name="finance_receipt_signature_consistent"),
                ],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_payments),
    ]
