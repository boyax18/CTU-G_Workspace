import apps.accounts.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def preserve_appointment_history(apps, schema_editor):
    appointments = apps.get_model('clearance', 'DepartmentalAppointment')
    if appointments.objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError('Departmental appointment history prevents reversing clearance.0003.')


class Migration(migrations.Migration):

    dependencies = [
        ('academic', '0010_class_owned_mis_code'),
        ('access_control', '0005_account_permission_role_scopes'),
        ('clearance', '0002_requirement_signoffs'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='DepartmentalAppointment',
            fields=[
                ('appointment_id', models.AutoField(primary_key=True, serialize=False)),
                ('position', models.CharField(choices=[('default_treasurer', 'Default Organization Treasurer'), ('computer_lab', 'Computer Lab In-charge'), ('organization_adviser', 'Organization Adviser'), ('department_chairperson', 'Department Chairperson')], max_length=24)),
                ('appointed_at', apps.accounts.fields.MySQLTimestampField(db_default=apps.accounts.fields.CurrentTimestamp())),
                ('active_slot', models.PositiveSmallIntegerField(default=1, editable=False, null=True)),
                ('ended_at', apps.accounts.fields.MySQLTimestampField(null=True)),
                ('account', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='departmental_appointments', to=settings.AUTH_USER_MODEL)),
                ('appointed_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='departmental_appointments_made', to=settings.AUTH_USER_MODEL)),
                ('appointed_role', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='departmental_appointments_made', to='access_control.role')),
                ('copied_from', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='copies', to='clearance.departmentalappointment')),
                ('ended_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='departmental_appointments_ended', to=settings.AUTH_USER_MODEL)),
                ('ended_role', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='departmental_appointments_ended', to='access_control.role')),
                ('semester', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='departmental_appointments', to='academic.semester')),
            ],
            options={
                'db_table': 'clearance_departmental_appointments',
                'indexes': [models.Index(fields=['semester', '-appointment_id'], name='cl_appointment_history_idx')],
                'constraints': [models.UniqueConstraint(fields=('semester', 'position', 'active_slot'), name='cl_appointment_one_current'), models.CheckConstraint(condition=models.Q(('position__in', ['default_treasurer', 'computer_lab', 'organization_adviser', 'department_chairperson'])), name='cl_appointment_position_valid'), models.CheckConstraint(condition=models.Q(models.Q(('active_slot', 1), ('active_slot__isnull', False), ('ended_at__isnull', True), ('ended_by__isnull', True), ('ended_role__isnull', True)), models.Q(('active_slot__isnull', True), ('ended_at__isnull', False), ('ended_by__isnull', False), ('ended_role__isnull', False)), _connector='OR'), name='cl_appointment_state_valid')],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, preserve_appointment_history),
    ]
