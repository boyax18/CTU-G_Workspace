"""AC-V04 (owner-approved 1 Dec 2026): reversible semester deactivation.

Adds ``Deactivated`` to the ``semesters.status`` ENUM (appended last, so every stored value keeps its
meaning) and replaces ``semesters_lifecycle_consistent`` with a version that also accepts a
Deactivated semester: it has been activated, is not closed or archived and has complete dates.
Nothing else changes. No row is rewritten, ``active_slot`` stays NULL for every non-Active semester
(``semesters_active_slot_matches_status`` is unchanged) and Closed/Archived remain permanent.
"""

from django.db import migrations, models
from django.db.models import Q

import apps.accounts.fields


def _lifecycle():
    rows = [
        Q(status="Draft", activated_at__isnull=True, closed_at__isnull=True, archived_at__isnull=True),
        Q(status="Active", activated_at__isnull=False, closed_at__isnull=True, archived_at__isnull=True,
          start_date__isnull=False, end_date__isnull=False),
    ]
    rows += [
        Q(status="Deactivated", activated_at__isnull=False, closed_at__isnull=True, archived_at__isnull=True,
          start_date__isnull=False, end_date__isnull=False),
        Q(status="Closed", activated_at__isnull=False, closed_at__isnull=False, archived_at__isnull=True,
          start_date__isnull=False, end_date__isnull=False),
        Q(status="Archived", activated_at__isnull=False, closed_at__isnull=False, archived_at__isnull=False,
          start_date__isnull=False, end_date__isnull=False),
    ]
    condition = rows[0]
    for row in rows[1:]:
        condition |= row
    return models.CheckConstraint(condition=condition, name="semesters_lifecycle_consistent")


class Migration(migrations.Migration):

    dependencies = [
        ("academic", "0007_subject_mis_code_section_adviser"),
    ]

    operations = [
        migrations.AlterField(
            model_name="semester",
            name="status",
            field=apps.accounts.fields.MySQLEnumField(
                choices=[("Draft", "Draft"), ("Active", "Active"), ("Closed", "Closed"), ("Archived", "Archived"),
                         ("Deactivated", "Deactivated")],
                db_default="Draft", default="Draft", max_length=11),
        ),
        migrations.RemoveConstraint(model_name="semester", name="semesters_lifecycle_consistent"),
        migrations.AddConstraint(model_name="semester", constraint=_lifecycle()),
    ]
