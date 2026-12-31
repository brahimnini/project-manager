from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0035_userprofile_notification_email_preference"),
    ]

    operations = [
        migrations.AddField(
            model_name="projectmeeting",
            name="cancellation_reason",
            field=models.TextField(blank=True, verbose_name="Motif d’annulation"),
        ),
        migrations.AddField(
            model_name="projectmeeting",
            name="cancelled_at",
            field=models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Annulée le"),
        ),
        migrations.AlterField(
            model_name="projectmeeting",
            name="status",
            field=models.CharField(
                choices=[
                    ("PROPOSED", "Créneau proposé"),
                    ("ACCEPTED", "Créneau accepté"),
                    ("ALTERNATIVE_PROPOSED", "Autre créneau proposé"),
                    ("REPORT_SUBMITTED", "Compte rendu soumis"),
                    ("REPORT_TO_CORRECT", "Compte rendu à corriger"),
                    ("VALIDATED", "Validée par le tuteur"),
                    ("CANCELLED", "Annulée / réunion non tenue"),
                ],
                default="PROPOSED",
                max_length=25,
            ),
        ),
    ]
