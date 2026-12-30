from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0029_topic_student_revision")]
    operations = [
        migrations.AddField(
            model_name="projectmeeting",
            name="pilot_review_notes",
            field=models.TextField(blank=True, verbose_name="Remarques du pilote"),
        ),
    ]
