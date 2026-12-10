"""Upgrade eligible legacy open clearance records and preserve original approvals."""

from collections import Counter

from django.db import migrations
from django.utils import timezone

POSITIONS = ('computer_lab', 'organization_adviser', 'department_chairperson')


class ReconciliationRollbackRefused(RuntimeError):
    pass


def reconcile_legacy_requirements(apps, schema_editor):
    alias = schema_editor.connection.alias
    requirements = apps.get_model('clearance', 'ClearanceRequirement').objects.using(alias)
    appointments = apps.get_model('clearance', 'DepartmentalAppointment').objects.using(alias)
    signoffs = apps.get_model('clearance', 'RequirementSignoff').objects.using(alias)
    memberships = apps.get_model('access_control', 'AccountRole').objects.using(alias)
    participation_subjects = apps.get_model('academic', 'ParticipationSubject').objects.using(alias)

    def eligible(account_id, student_id):
        return account_id is not None and account_id != student_id and memberships.filter(
            account_id=account_id, role__role_name='Instructor', role__is_active=True,
            account__is_active=True, account__request_status='Approved', account__is_staff=False,
            account__is_superuser=False,
        ).exists()

    counts = Counter()
    scope = requirements.filter(kind='school_admin_final').select_related('clearance__semester', 'clearance__participation__section')
    for legacy in scope.order_by('pk').iterator(chunk_size=100):
        clearance = legacy.clearance
        if clearance.status == 'Cleared':
            counts['completed_retained'] += 1
            continue
        if clearance.semester.status == 'Archived':
            counts['archived_retained'] += 1
            continue
        if legacy.status == 'Superseded':
            continue
        if legacy.status != 'Pending' or signoffs.filter(requirement=legacy).exists():
            counts['legacy_approval_review'] += 1
            continue
        participation = clearance.participation
        existing = list(requirements.filter(clearance=clearance))
        enrolled_rows = list(participation_subjects.filter(participation=participation).values_list(
            'subject_id', 'offering_id', 'offering__subject_id', 'offering__semester_id'))
        subjects = {(row.subject_id, row.offering_id) for row in existing if row.kind == 'subject_instructor'}
        fees = [row for row in existing if row.kind == 'treasurer_fee']
        if (not enrolled_rows or participation.student_id != clearance.student_id
                or participation.semester_id != clearance.semester_id
                or any(subject != offered_subject or semester != clearance.semester_id
                       for subject, _, offered_subject, semester in enrolled_rows)
                or subjects != {(subject, offering) for subject, offering, _, _ in enrolled_rows}
                or len(existing) != len(subjects) + 2 or legacy.requirement_key != 'school_admin_final'
                or len(fees) != 1 or fees[0].requirement_key != 'treasurer_fee'
                or any(row.requirement_key != f'subject:{row.subject_id}' for row in existing if row.kind == 'subject_instructor')):
            counts['record_conflict_review'] += 1
            continue

        adviser = participation.section.adviser_id if participation.section_id else None
        requirements.create(clearance=clearance, kind='class_adviser', requirement_key='class_adviser',
                            signatory_id=adviser if eligible(adviser, clearance.student_id) else None)
        requirements.create(clearance=clearance, kind='student_signature', requirement_key='student_signature',
                            signatory_id=clearance.student_id)
        active = {row.position: row for row in appointments.filter(semester_id=clearance.semester_id, active_slot=1,
                                                                 position__in=POSITIONS)}
        created = {}
        for position in POSITIONS:
            source = active.get(position)
            if source and not eligible(source.account_id, clearance.student_id):
                source = None
            created[position] = requirements.create(clearance=clearance, kind=position, requirement_key=position,
                                                    appointment=source, signatory_id=source.account_id if source else None)
        requirements.filter(pk=legacy.pk).update(status='Superseded', superseded_at=timezone.now(),
                                                 superseded_by=created['department_chairperson'])
        counts['reconciled'] += 1
    if counts:
        print('CL-02 legacy reconciliation: ' + ', '.join(f'{key}={value}' for key, value in sorted(counts.items())))


def preserve_reconciliation(apps, schema_editor):
    requirements = apps.get_model('clearance', 'ClearanceRequirement').objects.using(schema_editor.connection.alias)
    if requirements.filter(status='Superseded').exists():
        raise ReconciliationRollbackRefused('Reconciled clearance history cannot be reversed. Restore a verified backup to roll back.')


class Migration(migrations.Migration):
    dependencies = [('clearance', '0004_expand_clearance_requirements')]

    operations = [migrations.RunPython(reconcile_legacy_requirements, preserve_reconciliation)]
