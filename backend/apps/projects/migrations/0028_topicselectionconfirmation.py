from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("projects", "0027_topic_tutor_revision"),
    ]

    operations = [
        migrations.CreateModel(
            name="TopicSelectionConfirmation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("confirmed_at", models.DateTimeField(auto_now_add=True)),
                ("reservation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="confirmations", to="projects.topicreservation")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="topic_selection_confirmations", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="topicselectionconfirmation",
            constraint=models.UniqueConstraint(fields=("reservation", "user"), name="unique_topic_selection_confirmation"),
        ),
    ]
