"""PROPOSED MIS-code uniqueness: one MIS code per semester (UNIQUE(semester_id, mis_code)).

This is NOT confirmed institutional policy. It is applied for isolated implementation and testing
only. Before applying it to ``ctug_workspace`` or releasing the feature, the owner must confirm the
rule (docs/database/MIGRATION_LOG.md). Legacy offerings keep NULL MIS codes, which never collide in
MySQL; the service layer enforces the same rule under the configuration lock.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('academic', '0005_configuration_revision_and_onboarding_provenance'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='subjectoffering',
            constraint=models.UniqueConstraint(fields=('semester', 'mis_code'), name='academic_offerings_semester_mis_unique'),
        ),
    ]
