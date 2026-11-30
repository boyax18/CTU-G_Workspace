"""Academic Configuration revision and automatic Student Semester Onboarding (30 Nov 2026).

Hand-written, forward-only staged migration (never edit an applied migration). MySQL DDL is not
transactional, so the read-only legacy preflight (apps.academic.legacy) runs FIRST: with any
blocking legacy conflict it raises before a single schema change and the database stays at 0004.

Stages:
 1. Preflight (read-only): subjects with both lecture and laboratory units, section names that cannot
    be normalized to A-D for their own course and year level, and canonical duplicates refuse.
 2. Subjects: CHECK lecture_units IS NULL OR lab_units IS NULL. The retired ``classification`` column
    is kept with its values (state-only change: no longer editable).
 3. Sections: new canonical ``section_letter`` backfilled from the legacy name (same primary keys),
    NOT NULL, UNIQUE(course, year_level, section_letter), CHECK A-D. The legacy ``name`` column is kept
    (nullable) as ``legacy_name``; the old UNIQUE(course, year_level, name) is replaced.
 4. Curricula: nullable ``year_level`` (NULL = pre-0005 course-wide version); label unique per
    course and year level; curriculum subjects unique per (curriculum, year level, term, subject).
    New unique indexes are created before the old ones are dropped (foreign keys stay indexed).
 5. Offerings: nullable ``mis_code`` text (leading zeros preserved), never blank. Legacy offerings keep
    NULL: no MIS code is invented. The proposed per-semester uniqueness is academic.0006.
 6. Onboarding: nullable ``section``; every legacy PendingVerification row returns to an editable
    Draft whose academic information and subjects must be confirmed again (version advanced; nothing
    else is created), then the status ENUM drops PendingVerification.
 7. Participations: ``verification_basis`` (existing rows: verified_evidence - each had evidence),
    nullable ``evidence``, nullable ``section``, and the provenance CHECK.
"""

import django.db.models.deletion
from django.db import migrations, models

import apps.accounts.fields


def preflight(apps, schema_editor):
    from apps.academic import legacy
    legacy.assert_safe(schema_editor.connection)


def backfill_section_letters(apps, schema_editor):
    from apps.academic import legacy
    Section = apps.get_model("academic", "Section")
    alias = schema_editor.connection.alias
    for pk, letter in legacy.section_letters(schema_editor.connection).items():
        Section.objects.using(alias).filter(pk=pk).update(section_letter=letter)


def release_pending_verification(apps, schema_editor):
    """Legacy PendingVerification -> editable Draft. Fresh Step 2/3 confirmation and current validation
    are required; no participation, clearance or financial record is created here."""
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("UPDATE academic_semester_onboardings SET status = 'Draft', course_confirmed = 0, "
                       "subjects_confirmed = 0, version = version + 1, updated_at = CURRENT_TIMESTAMP "
                       "WHERE status = 'PendingVerification'")


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('academic', '0004_student_semester_onboarding'),
    ]

    operations = [
        migrations.RunPython(preflight, noop, elidable=False),

        # ---- Subjects -------------------------------------------------------------------------
        migrations.AlterField(
            model_name='subject',
            name='classification',
            field=models.CharField(blank=True, editable=False, max_length=60, null=True),
        ),
        migrations.AddConstraint(
            model_name='subject',
            constraint=models.CheckConstraint(
                condition=models.Q(('lecture_units__isnull', True), ('lab_units__isnull', True), _connector='OR'),
                name='academic_subjects_units_exclusive'),
        ),

        # ---- Sections -------------------------------------------------------------------------
        migrations.AddField(
            model_name='section',
            name='section_letter',
            field=models.CharField(max_length=1, null=True),
        ),
        migrations.RunPython(backfill_section_letters, noop, elidable=False),
        migrations.AlterField(
            model_name='section',
            name='section_letter',
            field=models.CharField(max_length=1),
        ),
        migrations.AddConstraint(
            model_name='section',
            constraint=models.UniqueConstraint(fields=('course', 'year_level', 'section_letter'),
                                               name='academic_sections_canonical_unique'),
        ),
        migrations.RemoveConstraint(
            model_name='section',
            name='academic_sections_unique',
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RenameField(model_name='section', old_name='name', new_name='legacy_name'),
                migrations.AlterField(
                    model_name='section',
                    name='legacy_name',
                    field=models.CharField(blank=True, db_column='name', editable=False, max_length=20, null=True),
                ),
            ],
            database_operations=[
                migrations.AlterField(
                    model_name='section',
                    name='name',
                    field=models.CharField(blank=True, max_length=20, null=True),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name='section',
            constraint=models.CheckConstraint(condition=models.Q(('section_letter__in', ('A', 'B', 'C', 'D'))),
                                              name='academic_sections_letter_valid'),
        ),

        # ---- Curricula ------------------------------------------------------------------------
        migrations.AddField(
            model_name='curriculumversion',
            name='year_level',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name='curriculumversion',
            constraint=models.CheckConstraint(
                condition=models.Q(('year_level__isnull', True), models.Q(('year_level__gte', 1), ('year_level__lte', 6)),
                                   _connector='OR'),
                name='academic_curricula_year_level_range'),
        ),
        migrations.AddConstraint(
            model_name='curriculumversion',
            constraint=models.UniqueConstraint(fields=('course', 'year_level', 'label'),
                                               name='academic_curricula_plan_label_unique'),
        ),
        migrations.RemoveConstraint(
            model_name='curriculumversion',
            name='academic_curricula_course_label_unique',
        ),
        migrations.AddConstraint(
            model_name='curriculumsubject',
            constraint=models.UniqueConstraint(fields=('curriculum', 'year_level', 'term', 'subject'),
                                               name='academic_curriculum_plan_subject_unique'),
        ),
        migrations.RemoveConstraint(
            model_name='curriculumsubject',
            name='academic_curriculum_subject_unique',
        ),

        # ---- Offerings ------------------------------------------------------------------------
        migrations.AddField(
            model_name='subjectoffering',
            name='mis_code',
            field=models.CharField(blank=True, max_length=20, null=True),
        ),
        migrations.AddConstraint(
            model_name='subjectoffering',
            constraint=models.CheckConstraint(
                condition=models.Q(('mis_code__isnull', True), models.Q(('mis_code', ''), _negated=True), _connector='OR'),
                name='academic_offerings_mis_code_not_blank'),
        ),

        # ---- Onboarding -----------------------------------------------------------------------
        migrations.AddField(
            model_name='semesteronboarding',
            name='section',
            field=models.ForeignKey(blank=True, db_column='section_id', null=True,
                                    on_delete=django.db.models.deletion.PROTECT, related_name='onboardings',
                                    to='academic.section'),
        ),
        migrations.RunPython(release_pending_verification, noop, elidable=False),
        migrations.AlterField(
            model_name='semesteronboarding',
            name='status',
            field=apps.accounts.fields.MySQLEnumField(choices=[('Draft', 'Draft'), ('Completed', 'Completed')],
                                                      db_default='Draft', default='Draft', max_length=9),
        ),

        # ---- Participations -------------------------------------------------------------------
        migrations.AddField(
            model_name='semesterparticipation',
            name='verification_basis',
            field=apps.accounts.fields.MySQLEnumField(
                choices=[('student_confirmed', 'Student-confirmed'), ('verified_evidence', 'Independently verified')],
                default='verified_evidence', max_length=17),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name='semesterparticipation',
            name='evidence',
            field=models.ForeignKey(blank=True, db_column='evidence_id', null=True,
                                    on_delete=django.db.models.deletion.PROTECT, related_name='participations',
                                    to='academic.enrollmentevidence'),
        ),
        migrations.AddField(
            model_name='semesterparticipation',
            name='section',
            field=models.ForeignKey(blank=True, db_column='section_id', null=True,
                                    on_delete=django.db.models.deletion.PROTECT, related_name='participations',
                                    to='academic.section'),
        ),
        migrations.AddConstraint(
            model_name='semesterparticipation',
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(('evidence__isnull', False), ('verification_basis', 'verified_evidence')),
                    models.Q(('evidence__isnull', True), ('source', 'onboarding'), ('verification_basis', 'student_confirmed')),
                    _connector='OR'),
                name='academic_participation_basis_consistent'),
        ),
    ]
