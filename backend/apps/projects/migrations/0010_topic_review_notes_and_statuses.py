from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0009_topic_requested_tutor"),
    ]

    operations = [
        migrations.AddField(
            model_name="topic",
            name="review_notes",
            field=models.TextField(
                blank=True,
                help_text="Commentaires et corrections demandes par le pilote.",
                verbose_name="Remarques du pilote",
            ),
        ),
        migrations.AlterField(
            model_name="topic",
            name="status",
            field=models.CharField(
                choices=[
                    ("DRAFT", "Brouillon"),
                    ("AVAILABLE", "Disponible"),
                    ("TO_CORRECT", "A corriger"),
                    ("REFUSED", "Refuse"),
                    ("RESERVED", "Reserve"),
                    ("VALIDATED", "Valide"),
                    ("ASSIGNED", "Attribue"),
                ],
                default="DRAFT",
                max_length=20,
            ),
        ),
    ]