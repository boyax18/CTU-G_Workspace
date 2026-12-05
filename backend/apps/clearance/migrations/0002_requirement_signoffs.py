# MT-04 (2 Dec 2026): clearance requirement sign-offs bound to the exact signature version used.

import apps.accounts.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class SignoffRollbackRefused(RuntimeError):
    """Reversing would drop recorded clearance approvals."""


def refuse_rollback_with_signoffs(apps, schema_editor):
    """Runs first on reverse, before any DDL: recorded approvals are never discarded by a rollback."""
    if apps.get_model("clearance", "RequirementSignoff")._base_manager.using(schema_editor.connection.alias).exists():
        raise SignoffRollbackRefused("clearance.0002 cannot be reversed while requirement sign-offs exist.")


class Migration(migrations.Migration):

    dependencies = [
        ('access_control', '0005_account_permission_role_scopes'),
        ('clearance', '0001_semester_clearance'),
        ('signatures', '0001_signatures'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='RequirementSignoff',
            fields=[
                ('signoff_id', models.AutoField(primary_key=True, serialize=False)),
                ('decision', apps.accounts.fields.MySQLEnumField(choices=[('approved', 'Approved')], editable=False, max_length=8)),
                ('signature_sha256', models.CharField(editable=False, max_length=64)),
                ('signed_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ('acting_role', models.ForeignKey(blank=True, db_column='acting_role_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='access_control.role')),
                ('requirement', models.OneToOneField(db_column='requirement_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='signoff', to='clearance.clearancerequirement')),
                ('signature', models.ForeignKey(db_column='signature_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='clearance_signoffs', to='signatures.signature')),
                ('signer', models.ForeignKey(db_column='signer_account_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='clearance_signoffs', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'clearance_requirement_signoffs',
                'constraints': [models.CheckConstraint(condition=models.Q(('decision', 'approved')), name='clearance_signoff_decision_valid')],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_signoffs, elidable=False),
    ]
