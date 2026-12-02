# MT-04 (2 Dec 2026): versioned private account signatures and their append-only audit (planned ERD table "signatures").

import apps.accounts.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class SignatureRollbackRefused(RuntimeError):
    """Reversing would drop stored signature versions and their audit history."""


def refuse_rollback_with_history(apps, schema_editor):
    """Runs first on reverse, before any DDL: signature history is never discarded by a rollback."""
    for model in ("Signature", "SignatureAuditLog"):
        if apps.get_model("signatures", model)._base_manager.using(schema_editor.connection.alias).exists():
            raise SignatureRollbackRefused(
                "signatures.0001 cannot be reversed while signature versions or their audit history exist.")


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Signature',
            fields=[
                ('signature_id', models.AutoField(primary_key=True, serialize=False)),
                ('version', models.PositiveIntegerField(editable=False)),
                ('image', models.BinaryField()),
                ('content_type', models.CharField(default='image/png', editable=False, max_length=20)),
                ('sha256', models.CharField(editable=False, max_length=64)),
                ('byte_size', models.PositiveIntegerField(editable=False)),
                ('width', models.PositiveSmallIntegerField(editable=False)),
                ('height', models.PositiveSmallIntegerField(editable=False)),
                ('source', apps.accounts.fields.MySQLEnumField(choices=[('drawn', 'Drawn'), ('uploaded', 'Uploaded')], editable=False, max_length=8)),
                ('is_active', models.BooleanField(default=True)),
                ('active_slot', models.PositiveSmallIntegerField(blank=True, editable=False, null=True)),
                ('created_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ('deactivated_at', apps.accounts.fields.MySQLTimestampField(blank=True, editable=False, null=True)),
                ('account', models.ForeignKey(db_column='account_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='signatures', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'signatures',
            },
        ),
        migrations.CreateModel(
            name='SignatureAuditLog',
            fields=[
                ('signature_audit_log_id', models.AutoField(primary_key=True, serialize=False)),
                ('action', apps.accounts.fields.MySQLEnumField(choices=[('created', 'Signature created'), ('replaced', 'Signature replaced'), ('deactivated', 'Signature deactivated')], editable=False, max_length=11)),
                ('version', models.PositiveIntegerField(editable=False)),
                ('sha256', models.CharField(editable=False, max_length=64)),
                ('acting_role_id', models.PositiveIntegerField(blank=True, editable=False, null=True)),
                ('created_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp(), editable=False)),
                ('account', models.ForeignKey(db_column='account_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('actor', models.ForeignKey(db_column='actor_account_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('previous_signature', models.ForeignKey(blank=True, db_column='previous_signature_id', editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='signatures.signature')),
                ('signature', models.ForeignKey(db_column='signature_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='signatures.signature')),
            ],
            options={
                'db_table': 'signature_audit_logs',
            },
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.UniqueConstraint(fields=('account', 'version'), name='signatures_account_version_unique'),
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.UniqueConstraint(fields=('account', 'active_slot'), name='signatures_one_active_per_account'),
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.CheckConstraint(condition=models.Q(('version__gte', 1)), name='signatures_version_positive'),
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.CheckConstraint(condition=models.Q(('content_type', 'image/png')), name='signatures_png_only'),
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.CheckConstraint(condition=models.Q(('byte_size__gte', 1), ('byte_size__lte', 300000)), name='signatures_size_range'),
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.CheckConstraint(condition=models.Q(('height__gte', 20), ('height__lte', 400), ('width__gte', 60), ('width__lte', 1000)), name='signatures_dimension_range'),
        ),
        migrations.AddConstraint(
            model_name='signature',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('active_slot', 1), ('deactivated_at__isnull', True), ('is_active', True)), models.Q(('active_slot__isnull', True), ('deactivated_at__isnull', False), ('is_active', False)), _connector='OR'), name='signatures_active_state_consistent'),
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_history, elidable=False),
    ]
