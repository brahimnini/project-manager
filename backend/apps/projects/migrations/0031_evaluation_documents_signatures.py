from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0030_projectmeeting_pilot_review"),
    ]

    operations = [
        migrations.CreateModel(
            name="EvaluationDocument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("GENERATED", "Fiche générée"), ("SIGNED", "Fiche signée")], max_length=20, verbose_name="Type de document")),
                ("file", models.FileField(upload_to="evaluation-sheets/%Y/%m/", verbose_name="Fichier PDF")),
                ("version", models.PositiveIntegerField(default=1, verbose_name="Version")),
                ("note", models.TextField(blank=True, verbose_name="Note")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Créé le")),
                ("evaluation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="documents", to="projects.evaluationsheet", verbose_name="Fiche d'évaluation")),
                ("uploaded_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="uploaded_evaluation_documents", to=settings.AUTH_USER_MODEL, verbose_name="Déposé par")),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.CreateModel(
            name="EvaluationSignature",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("signed_at", models.DateTimeField(auto_now_add=True, verbose_name="Signé le")),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True, verbose_name="Adresse IP")),
                ("evaluation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="signatures", to="projects.evaluationsheet", verbose_name="Fiche d'évaluation")),
                ("signer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="evaluation_signatures", to=settings.AUTH_USER_MODEL, verbose_name="Signataire")),
            ],
            options={"ordering": ["-signed_at"]},
        ),
        migrations.AddConstraint(
            model_name="evaluationsignature",
            constraint=models.UniqueConstraint(fields=("evaluation", "signer"), name="unique_evaluation_signature"),
        ),
    ]
