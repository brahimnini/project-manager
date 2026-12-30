from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0028_topicselectionconfirmation"),
    ]

    operations = [
        migrations.AddField(
            model_name="topic",
            name="student_revision_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="Dernière version étudiante",
            ),
        ),
        migrations.AddField(
            model_name="topic",
            name="student_revision_pending",
            field=models.BooleanField(
                default=False,
                verbose_name="Nouvelle version étudiante à relire",
            ),
        ),
    ]
