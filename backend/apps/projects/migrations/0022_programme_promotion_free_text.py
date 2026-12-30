from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0021_campaign_settings")]

    operations = [
        migrations.AlterField(
            model_name="campaign",
            name="programme",
            field=models.CharField(max_length=100, verbose_name="Programme / formation"),
        ),
        migrations.AlterField(
            model_name="campaign",
            name="promotion",
            field=models.CharField(max_length=100, verbose_name="Promotion"),
        ),
    ]
