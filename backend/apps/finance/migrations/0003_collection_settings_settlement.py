"""FIN-01/FIN-02: semester collection settings and the fee obligation's settlement columns.

Additive. Existing obligations keep their participation, semester, revision and amount snapshot. The only
existing-row change is the settlement status of an approved ₱0.00 obligation: it becomes ``Paid`` (settled
without a payment transaction, approved rule 22) with ``settled_at`` = its creation time, before the
settlement CHECK constraints are added. Positive obligations stay ``Unpaid`` with ``paid_amount`` 0.

The cash payment ledger and receipts (FIN-03) are NOT created here; a later additive migration adds them.

Rollback is refused once any collection setting exists or any positive obligation carries settlement, so
recorded financial decisions are never discarded by reversing this migration. With no such rows, rollback
restores ``Unpaid`` on the zero-fee obligations and removes the new columns and table.
"""

import django.db.models.deletion
from decimal import Decimal

from django.conf import settings
from django.db import migrations, models

import apps.accounts.fields


def settle_zero_fees(apps, schema_editor):
    FeeObligation = apps.get_model("finance", "FeeObligation")
    db = schema_editor.connection.alias
    FeeObligation.objects.using(db).filter(amount=Decimal("0.00"), status="Unpaid").update(
        status="Paid", settled_at=models.F("created_at"))


def unsettle_zero_fees(apps, schema_editor):
    FeeObligation = apps.get_model("finance", "FeeObligation")
    db = schema_editor.connection.alias
    if FeeObligation.objects.using(db).exclude(amount=Decimal("0.00")).exclude(status="Unpaid").exists():
        raise RuntimeError("finance.0003 rollback refused: positive obligations carry settlement evidence.")
    FeeObligation.objects.using(db).filter(amount=Decimal("0.00")).update(status="Unpaid", settled_at=None)


def refuse_rollback_with_evidence(apps, schema_editor):
    """First reverse step, before any DDL: MySQL cannot roll back schema changes, so refuse up front."""
    db = schema_editor.connection.alias
    FeeObligation = apps.get_model("finance", "FeeObligation")
    settled = (FeeObligation.objects.using(db).exclude(amount=Decimal("0.00"))
               .filter(models.Q(paid_amount__gt=0) | ~models.Q(status="Unpaid")).exists())
    if settled or apps.get_model("finance", "CollectionSetting").objects.using(db).exists():
        raise RuntimeError(
            "finance.0003 rollback refused: collection settings or settled obligations exist. "
            "Recorded financial decisions are never discarded by a migration rollback.")


class Migration(migrations.Migration):

    dependencies = [
        ("academic", "0010_class_owned_mis_code"),
        ("access_control", "0005_account_permission_role_scopes"),
        ("finance", "0002_fee_obligation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="feeobligation",
            name="paid_amount",
            field=models.DecimalField(db_default=Decimal("0.00"), decimal_places=2, default=Decimal("0.00"),
                                      editable=False, max_digits=9),
        ),
        migrations.AddField(
            model_name="feeobligation",
            name="settled_at",
            field=apps.accounts.fields.MySQLTimestampField(blank=True, editable=False, null=True),
        ),
        migrations.AlterField(
            model_name="feeobligation",
            name="status",
            field=apps.accounts.fields.MySQLEnumField(
                choices=[("Unpaid", "Unpaid"), ("Partial", "Partial"), ("Paid", "Paid")],
                db_default="Unpaid", default="Unpaid", max_length=7),
        ),
        migrations.RunPython(settle_zero_fees, unsettle_zero_fees),
        migrations.AddConstraint(
            model_name="feeobligation",
            constraint=models.CheckConstraint(
                condition=models.Q(("paid_amount__gte", 0), ("paid_amount__lte", models.F("amount"))),
                name="finance_obligation_paid_within_amount"),
        ),
        migrations.AddConstraint(
            model_name="feeobligation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("amount__gt", 0), ("paid_amount", 0), ("settled_at__isnull", True), ("status", "Unpaid")),
                    models.Q(("paid_amount__gt", 0), ("paid_amount__lt", models.F("amount")),
                             ("settled_at__isnull", True), ("status", "Partial")),
                    models.Q(("paid_amount", models.F("amount")), ("settled_at__isnull", False), ("status", "Paid")),
                    _connector="OR"),
                name="finance_obligation_settlement_consistent"),
        ),
        migrations.CreateModel(
            name="CollectionSetting",
            fields=[
                ("setting_id", models.AutoField(primary_key=True, serialize=False)),
                ("collection_start_date", models.DateField(blank=True, null=True)),
                ("version", models.PositiveIntegerField(db_default=1, default=1)),
                ("created_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ("updated_at", apps.accounts.fields.MySQLTimestampField(
                    db_default=apps.accounts.fields.CurrentTimestamp())),
                ("semester", models.OneToOneField(db_column="semester_id", on_delete=django.db.models.deletion.PROTECT,
                                                  related_name="collection_setting", to="academic.semester")),
                ("updated_by", models.ForeignKey(db_column="updated_by", editable=False,
                                                 on_delete=django.db.models.deletion.PROTECT,
                                                 related_name="collection_settings_updated",
                                                 to=settings.AUTH_USER_MODEL)),
                ("updated_role", models.ForeignKey(blank=True, db_column="updated_role_id", editable=False, null=True,
                                                   on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                   to="access_control.role")),
            ],
            options={"db_table": "finance_collection_settings"},
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_evidence),
    ]
