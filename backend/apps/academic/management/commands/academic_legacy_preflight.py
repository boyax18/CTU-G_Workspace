"""Read-only report of legacy academic data that would block or be handled by academic.0005.

Runs inside a MySQL ``START TRANSACTION READ ONLY`` that is always rolled back: nothing can be
written. Prints counts and record IDs only (never names or other personal data) and the database
it inspected. Exit status 1 when blocking conflicts exist, so it can gate a maintenance window.
"""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.academic import legacy


class Command(BaseCommand):
    help = "Report legacy academic data conflicts for academic.0005 (read-only)."

    def handle(self, *args, **options):
        if connection.vendor != "mysql":
            raise CommandError("The academic legacy preflight requires MySQL.")
        with connection.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            try:
                cursor.execute("SELECT DATABASE()")
                database = cursor.fetchone()[0]
                report = legacy.preflight(connection)
            finally:
                cursor.execute("ROLLBACK")
        self.stdout.write(json.dumps({"database": database, **report}, indent=2, sort_keys=True))
        if report["blocking"]:
            raise CommandError("Blocking legacy academic data must be resolved before academic.0005.")
