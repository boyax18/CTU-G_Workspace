import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0006_offering_mis_code_semester_unique"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="subject",
            name="mis_code",
            field=models.CharField(blank=True, max_length=20, null=True),
        ),
        migrations.AddField(
            model_name="section",
            name="adviser",
            field=models.ForeignKey(blank=True, db_column="adviser_account_id", null=True,
                                    on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="academic_sections_advised", to=settings.AUTH_USER_MODEL),
        ),
    ]
