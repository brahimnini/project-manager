from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(
            model_name="campaign",
            old_name="group_formation_deadline",
            new_name="group_creation_deadline",
        ),
        migrations.AddField(
            model_name="campaign",
            name="start_date",
            field=models.DateField(
                null=True,
                verbose_name="Date de debut de la campagne",
            ),
        ),
    ]
