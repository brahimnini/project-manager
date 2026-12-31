from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0034_retake_defenses"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="notification_email_preference",
            field=models.CharField(
                choices=[
                    ("INTERNAL_ONLY", "Notifications internes uniquement"),
                    ("IMPORTANT", "Événements importants par courriel"),
                    ("ALL", "Tous les événements par courriel"),
                ],
                default="INTERNAL_ONLY",
                help_text="Les notifications restent toujours visibles dans l’application. Ce réglage ajoute éventuellement un courriel.",
                max_length=20,
                verbose_name="Courriels de notification",
            ),
        ),
    ]
