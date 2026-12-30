from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("projects", "0013_defensesession_defensejurymember")]
    operations = [
        migrations.AddField(model_name="campaign", name="technique_a_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Ponderation technique A")),
        migrations.AddField(model_name="campaign", name="technique_b_weight", field=models.PositiveSmallIntegerField(default=3, verbose_name="Ponderation technique B")),
        migrations.AddField(model_name="campaign", name="final_oral_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Ponderation finale oral")),
        migrations.AddField(model_name="campaign", name="final_report_weight", field=models.PositiveSmallIntegerField(default=1, verbose_name="Ponderation finale rapport")),
        migrations.AddField(model_name="campaign", name="final_technical_weight", field=models.PositiveSmallIntegerField(default=2, verbose_name="Ponderation finale technique")),
        migrations.CreateModel(name="EvaluationSheet", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("oral_a", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True, verbose_name="Oral A")), ("oral_b", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True, verbose_name="Oral B")),
            ("report_a", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True, verbose_name="Rapport A")), ("report_b", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True, verbose_name="Rapport B")),
            ("technical_a", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True, verbose_name="Technique A")), ("technical_b", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True, verbose_name="Technique B")),
            ("conformity_confirmed", models.BooleanField(default=False, verbose_name="Conformite confirmee")), ("comments", models.TextField(blank=True, verbose_name="Commentaires")),
            ("status", models.CharField(choices=[("DRAFT", "Brouillon"), ("SUBMITTED", "Soumise"), ("VALIDATED", "Validee definitivement")], default="DRAFT", max_length=15)),
            ("submitted_at", models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Soumise le")), ("validated_at", models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Validee le")), ("published_at", models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Publiee le")),
            ("group", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="evaluation", to="projects.projectgroup", verbose_name="Groupe")),
        ], options={"ordering": ["group"]}),
        migrations.CreateModel(name="EvaluationAdjustment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("adjustment", models.DecimalField(decimal_places=2, max_digits=4, verbose_name="Ajustement individuel")), ("justification", models.TextField(verbose_name="Justification")),
            ("evaluation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="adjustments", to="projects.evaluationsheet")), ("student", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL, verbose_name="Etudiant")),
        ]),
        migrations.AddConstraint(model_name="evaluationadjustment", constraint=models.UniqueConstraint(fields=("evaluation", "student"), name="unique_evaluation_student_adjustment")),
    ]
