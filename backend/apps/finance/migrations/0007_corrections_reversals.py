"""FIN-06: attributable reversals of payments, expenses and other revenue, and correction links.

Additive: three new tables and one nullable column on each existing ledger table; no existing row changes.

* ``finance_fee_payment_reversals``, ``finance_expense_reversals`` and ``finance_revenue_reversals``: one reversal per
  original at most (UNIQUE original), with reference, idempotency key, reason, amount, the reversing account and
  acting role and the time. Payment reversals also keep the obligation's valid total before and after.
* ``corrects_reversal_id`` (nullable, UNIQUE) on ``finance_fee_payments``, ``finance_expenses`` and
  ``finance_other_revenue``: a corrected entry names the reversal it replaces. Existing rows stay NULL.

Rollback is refused before any DDL once a reversal exists: correction history is never discarded by a migration.
"""

import apps.accounts.fields
import django.db.models.deletion
import django.db.models.expressions
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


def refuse_rollback_with_reversals(apps, schema_editor):
    """First reverse step, before any DDL: MySQL cannot roll back schema changes, so refuse up front."""
    db = schema_editor.connection.alias
    for name in ("FeePaymentReversal", "FinanceExpenseReversal", "FinanceRevenueReversal"):
        if apps.get_model("finance", name).objects.using(db).exists():
            raise RuntimeError("finance.0007 rollback refused: reversals exist. Correction history is never discarded "
                               "by a migration rollback.")


class Migration(migrations.Migration):

    dependencies = [
        ('academic', '0010_class_owned_mis_code'),
        ('access_control', '0005_account_permission_role_scopes'),
        ('finance', '0006_other_revenue'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='FeePaymentReversal',
            fields=[
                ('reversal_id', models.AutoField(primary_key=True, serialize=False)),
                ('reference', models.CharField(editable=False, max_length=24, unique=True)),
                ('idempotency_key', models.CharField(editable=False, max_length=36, unique=True)),
                ('reason', models.CharField(editable=False, max_length=500)),
                ('currency', models.CharField(db_default='PHP', default='PHP', editable=False, max_length=3)),
                ('amount', models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ('paid_before', models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ('paid_after', models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ('reversed_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ('acting_role', models.ForeignKey(blank=True, db_column='acting_role_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='access_control.role')),
                ('obligation', models.ForeignKey(db_column='obligation_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='payment_reversals', to='finance.feeobligation')),
                ('payment', models.OneToOneField(db_column='payment_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='reversal', to='finance.feepayment')),
                ('reversed_by', models.ForeignKey(db_column='reversed_by', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='fee_payment_reversals', to=settings.AUTH_USER_MODEL)),
                ('semester', models.ForeignKey(db_column='semester_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='fee_payment_reversals', to='academic.semester')),
            ],
            options={
                'db_table': 'finance_fee_payment_reversals',
            },
        ),
        migrations.AddField(
            model_name='feepayment',
            name='corrects',
            field=models.OneToOneField(blank=True, db_column='corrects_reversal_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='replacement', to='finance.feepaymentreversal'),
        ),
        migrations.CreateModel(
            name='FinanceExpenseReversal',
            fields=[
                ('reversal_id', models.AutoField(primary_key=True, serialize=False)),
                ('reference', models.CharField(editable=False, max_length=24, unique=True)),
                ('idempotency_key', models.CharField(editable=False, max_length=36, unique=True)),
                ('reason', models.CharField(editable=False, max_length=500)),
                ('currency', models.CharField(db_default='PHP', default='PHP', editable=False, max_length=3)),
                ('amount', models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ('reversed_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ('acting_role', models.ForeignKey(blank=True, db_column='acting_role_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='access_control.role')),
                ('expense', models.OneToOneField(db_column='expense_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='reversal', to='finance.financeexpense')),
                ('reversed_by', models.ForeignKey(db_column='reversed_by', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='finance_expense_reversals', to=settings.AUTH_USER_MODEL)),
                ('semester', models.ForeignKey(db_column='semester_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='finance_expense_reversals', to='academic.semester')),
            ],
            options={
                'db_table': 'finance_expense_reversals',
            },
        ),
        migrations.AddField(
            model_name='financeexpense',
            name='corrects',
            field=models.OneToOneField(blank=True, db_column='corrects_reversal_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='replacement', to='finance.financeexpensereversal'),
        ),
        migrations.CreateModel(
            name='FinanceRevenueReversal',
            fields=[
                ('reversal_id', models.AutoField(primary_key=True, serialize=False)),
                ('reference', models.CharField(editable=False, max_length=24, unique=True)),
                ('idempotency_key', models.CharField(editable=False, max_length=36, unique=True)),
                ('reason', models.CharField(editable=False, max_length=500)),
                ('currency', models.CharField(db_default='PHP', default='PHP', editable=False, max_length=3)),
                ('amount', models.DecimalField(decimal_places=2, editable=False, max_digits=9)),
                ('reversed_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ('acting_role', models.ForeignKey(blank=True, db_column='acting_role_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='access_control.role')),
                ('revenue', models.OneToOneField(db_column='revenue_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='reversal', to='finance.financerevenue')),
                ('reversed_by', models.ForeignKey(db_column='reversed_by', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='finance_revenue_reversals', to=settings.AUTH_USER_MODEL)),
                ('semester', models.ForeignKey(db_column='semester_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='finance_revenue_reversals', to='academic.semester')),
            ],
            options={
                'db_table': 'finance_revenue_reversals',
            },
        ),
        migrations.AddField(
            model_name='financerevenue',
            name='corrects',
            field=models.OneToOneField(blank=True, db_column='corrects_reversal_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='replacement', to='finance.financerevenuereversal'),
        ),
        migrations.AddIndex(
            model_name='feepaymentreversal',
            index=models.Index(fields=['semester', 'reversed_at'], name='finance_payrev_period_idx'),
        ),
        migrations.AddConstraint(
            model_name='feepaymentreversal',
            constraint=models.CheckConstraint(condition=models.Q(('currency', 'PHP')), name='finance_payrev_currency_php'),
        ),
        migrations.AddConstraint(
            model_name='feepaymentreversal',
            constraint=models.CheckConstraint(condition=models.Q(('amount__gt', 0), ('amount__lte', Decimal('100000.00'))), name='finance_payrev_amount_positive'),
        ),
        migrations.AddConstraint(
            model_name='feepaymentreversal',
            constraint=models.CheckConstraint(condition=models.Q(('paid_after', django.db.models.expressions.CombinedExpression(models.F('paid_before'), '-', models.F('amount'))), ('paid_after__gte', 0)), name='finance_payrev_paid_consistent'),
        ),
        migrations.AddIndex(
            model_name='financeexpensereversal',
            index=models.Index(fields=['semester', 'reversed_at'], name='finance_exprev_period_idx'),
        ),
        migrations.AddConstraint(
            model_name='financeexpensereversal',
            constraint=models.CheckConstraint(condition=models.Q(('currency', 'PHP')), name='finance_exprev_currency_php'),
        ),
        migrations.AddConstraint(
            model_name='financeexpensereversal',
            constraint=models.CheckConstraint(condition=models.Q(('amount__gt', 0), ('amount__lte', Decimal('1000000.00'))), name='finance_exprev_amount_positive'),
        ),
        migrations.AddIndex(
            model_name='financerevenuereversal',
            index=models.Index(fields=['semester', 'reversed_at'], name='finance_revrev_period_idx'),
        ),
        migrations.AddConstraint(
            model_name='financerevenuereversal',
            constraint=models.CheckConstraint(condition=models.Q(('currency', 'PHP')), name='finance_revrev_currency_php'),
        ),
        migrations.AddConstraint(
            model_name='financerevenuereversal',
            constraint=models.CheckConstraint(condition=models.Q(('amount__gt', 0), ('amount__lte', Decimal('1000000.00'))), name='finance_revrev_amount_positive'),
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_reversals),
    ]
