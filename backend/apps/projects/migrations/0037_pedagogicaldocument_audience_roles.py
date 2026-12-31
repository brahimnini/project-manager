from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0036_projectmeeting_cancellation"),
    ]

    operations = [
        migrations.AddField(
            model_name="pedagogicaldocument",
            name="audience_roles",
            field=models.JSONField(blank=True, default=list, verbose_name="Rôles destinataires"),
        ),
    ]
