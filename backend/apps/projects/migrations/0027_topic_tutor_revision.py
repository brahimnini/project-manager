from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0026_userroledeclaration_declared_by"),
    ]

    operations = [
        migrations.AddField(
            model_name="topic",
            name="tutor_revision_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="Dernière modification du tuteur",
            ),
        ),
        migrations.AddField(
            model_name="topic",
            name="tutor_revision_pending",
            field=models.BooleanField(
                default=False,
                verbose_name="Modification du tuteur à relire",
            ),
        ),
    ]
