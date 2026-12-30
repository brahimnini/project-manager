from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0008_membership_confirmation"),
    ]

    operations = [
        migrations.AddField(
            model_name="topic",
            name="requested_tutor",
            field=models.ForeignKey(
                blank=True,
                help_text="Preference exprimee par le groupe ; elle doit etre confirmee par le pilote.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="requested_student_topics",
                to=settings.AUTH_USER_MODEL,
                verbose_name="Tuteur souhaite",
            ),
        ),
    ]