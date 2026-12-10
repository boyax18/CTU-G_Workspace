import apps.accounts.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class ClearanceSchemaRollbackRefused(RuntimeError):
    pass


def preserve_expanded_clearance(apps, schema_editor):
    alias = schema_editor.connection.alias
    requirement = apps.get_model('clearance', 'ClearanceRequirement').objects.using(alias)
    signoff = apps.get_model('clearance', 'RequirementSignoff').objects.using(alias)
    changes = apps.get_model('clearance', 'RequirementAssignmentChange').objects.using(alias)
    old_kinds = ('subject_instructor', 'treasurer_fee', 'school_admin_final')
    if (requirement.exclude(kind__in=old_kinds).exists()
            or requirement.filter(models.Q(status='Superseded') | models.Q(appointment__isnull=False)
                                  | models.Q(kind='subject_instructor', signatory__isnull=True)
                                  | models.Q(kind='treasurer_fee', signatory__isnull=False)).exists()
            or signoff.filter(current_slot__isnull=True).exists() or changes.exists()):
        raise ClearanceSchemaRollbackRefused('Clearance evidence requires the expanded schema. Restore a verified backup to roll back.')


class Migration(migrations.Migration):

    dependencies = [
        ('academic', '0010_class_owned_mis_code'),
        ('access_control', '0005_account_permission_role_scopes'),
        ('clearance', '0003_departmental_appointments'),
        ('signatures', '0001_signatures'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='RequirementAssignmentChange',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ],
            options={
                'db_table': 'clearance_requirement_assignment_changes',
            },
        ),
        migrations.RemoveConstraint(
            model_name='clearancerequirement',
            name='clearance_requirement_shape',
        ),
        migrations.RemoveConstraint(
            model_name='clearancerequirement',
            name='clearance_requirement_status_consistent',
        ),
        migrations.AddField(
            model_name='clearancerequirement',
            name='appointment',
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='requirements', to='clearance.departmentalappointment'),
        ),
        migrations.AddField(
            model_name='clearancerequirement',
            name='superseded_at',
            field=apps.accounts.fields.MySQLTimestampField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name='clearancerequirement',
            name='superseded_by',
            field=models.OneToOneField(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='supersedes_legacy_final', to='clearance.clearancerequirement'),
        ),
        migrations.AddField(
            model_name='requirementsignoff',
            name='current_slot',
            field=models.PositiveSmallIntegerField(db_default=1, default=1, editable=False, null=True),
        ),
        migrations.AlterField(
            model_name='clearancerequirement',
            name='kind',
            field=apps.accounts.fields.MySQLEnumField(choices=[('subject_instructor', 'Subject instructor'), ('treasurer_fee', 'Treasurer organizational-fee sign-off'), ('school_admin_final', 'School Admin final approval'), ('computer_lab', 'Computer Lab In-charge'), ('organization_adviser', 'Organization Adviser'), ('class_adviser', 'Class Adviser'), ('department_chairperson', 'Department Chairperson'), ('student_signature', 'Student signature')], max_length=24),
        ),
        migrations.AlterField(
            model_name='clearancerequirement',
            name='status',
            field=apps.accounts.fields.MySQLEnumField(choices=[('Pending', 'Pending'), ('Signed', 'Signed'), ('Superseded', 'Superseded')], db_default='Pending', default='Pending', max_length=10),
        ),
        # Supply the protected requirement FK with a supporting index before dropping the old unique index.
        migrations.AddConstraint(
            model_name='requirementsignoff',
            constraint=models.UniqueConstraint(fields=('requirement', 'current_slot'), name='cl_signoff_one_current'),
        ),
        migrations.AlterField(
            model_name='requirementsignoff',
            name='requirement',
            field=models.ForeignKey(db_column='requirement_id', editable=False, on_delete=django.db.models.deletion.PROTECT, related_name='signoffs', to='clearance.clearancerequirement'),
        ),
        migrations.AddConstraint(
            model_name='clearancerequirement',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('appointment__isnull', True), ('kind', 'subject_instructor'), ('offering__isnull', False), ('subject__isnull', False)), models.Q(('offering__isnull', True), ('subject__isnull', True), models.Q(models.Q(('appointment__isnull', True), ('kind', 'school_admin_final'), ('signatory__isnull', True)), models.Q(('appointment__isnull', True), ('kind', 'treasurer_fee')), models.Q(('appointment__isnull', True), ('kind', 'class_adviser'), ('requirement_key', models.F('kind'))), models.Q(('appointment__isnull', True), ('kind', 'student_signature'), ('requirement_key', models.F('kind')), ('signatory__isnull', False)), models.Q(('kind__in', ['computer_lab', 'organization_adviser', 'department_chairperson']), ('requirement_key', models.F('kind')), models.Q(models.Q(('appointment__isnull', True), ('signatory__isnull', True)), models.Q(('appointment__isnull', False), ('signatory__isnull', False)), _connector='OR')), _connector='OR')), _connector='OR'), name='clearance_requirement_shape_v2'),
        ),
        migrations.AddConstraint(
            model_name='clearancerequirement',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('signed_at__isnull', True), ('status', 'Pending'), ('superseded_at__isnull', True), ('superseded_by__isnull', True)), models.Q(('signed_at__isnull', False), ('status', 'Signed'), ('superseded_at__isnull', True), ('superseded_by__isnull', True)), models.Q(('kind', 'school_admin_final'), ('signed_at__isnull', True), ('status', 'Superseded'), ('superseded_at__isnull', False), ('superseded_by__isnull', False)), _connector='OR'), name='clearance_requirement_state_v2'),
        ),
        migrations.AddConstraint(
            model_name='requirementsignoff',
            constraint=models.CheckConstraint(condition=models.Q(('current_slot', 1), ('current_slot__isnull', True), _connector='OR'), name='cl_signoff_slot_valid'),
        ),
        migrations.AddField(
            model_name='requirementassignmentchange',
            name='new_appointment',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='requirement_transfers', to='clearance.departmentalappointment'),
        ),
        migrations.AddField(
            model_name='requirementassignmentchange',
            name='new_signatory',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='requirementassignmentchange',
            name='previous_appointment',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='clearance.departmentalappointment'),
        ),
        migrations.AddField(
            model_name='requirementassignmentchange',
            name='previous_signatory',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='requirementassignmentchange',
            name='requirement',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='assignment_changes', to='clearance.clearancerequirement'),
        ),
        migrations.AddConstraint(
            model_name='requirementassignmentchange',
            constraint=models.UniqueConstraint(fields=('requirement', 'new_appointment'), name='cl_transfer_one_per_appointment'),
        ),
        migrations.RunPython(migrations.RunPython.noop, preserve_expanded_clearance),
    ]
