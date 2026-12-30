from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("projects", "0020_applicationsetting")]
    operations = [
        migrations.AddField(model_name="campaign", name="defense_period_start", field=models.DateTimeField(blank=True, null=True, verbose_name="Début de la période des soutenances")),
        migrations.AddField(model_name="campaign", name="defense_period_end", field=models.DateTimeField(blank=True, null=True, verbose_name="Fin de la période des soutenances")),
        migrations.AddField(model_name="campaign", name="oral_a_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Pondération oral A")),
        migrations.AddField(model_name="campaign", name="oral_b_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Pondération oral B")),
        migrations.AddField(model_name="campaign", name="report_a_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Pondération rapport A")),
        migrations.AddField(model_name="campaign", name="report_b_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Pondération rapport B")),
    ]
