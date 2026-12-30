from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0002_campaign_dates"),
    ]

    operations = [
        migrations.AlterField(
            model_name="projectgroup",
            name="identifier",
            field=models.PositiveIntegerField(
                blank=True,
                editable=False,
                null=True,
                verbose_name="Numero automatique",
                help_text="Attribue automatiquement et definitivement par campagne.",
            ),
        ),
    ]
