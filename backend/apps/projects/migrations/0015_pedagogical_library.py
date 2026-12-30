from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0014_evaluation")]
    operations = [
        migrations.CreateModel(name="PedagogicalDocument", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("title", models.CharField(max_length=200, verbose_name="Titre")),
            ("kind", models.CharField(choices=[("GUIDE", "Guide"), ("PRESENTATION", "Presentation"), ("INSTRUCTION", "Consigne"), ("TEMPLATE", "Modele"), ("OTHER", "Autre")], max_length=20, verbose_name="Type")),
            ("language", models.CharField(choices=[("fr", "Francais"), ("en", "English")], default="fr", max_length=2, verbose_name="Langue")),
            ("description", models.TextField(blank=True, verbose_name="Description")), ("version", models.PositiveIntegerField(default=1, verbose_name="Version")),
            ("file", models.FileField(upload_to="pedagogical-library/%Y/%m/", verbose_name="Document")), ("active", models.BooleanField(default=True, verbose_name="Document actif")),
            ("uploaded_at", models.DateTimeField(auto_now_add=True, verbose_name="Depose le")), ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Mis a jour le")),
            ("campaigns", models.ManyToManyField(blank=True, related_name="pedagogical_documents", to="projects.campaign", verbose_name="Campagnes concernees")),
        ], options={"ordering": ["title", "-version"]}),
        migrations.CreateModel(name="DocumentReadConfirmation", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("read_at", models.DateTimeField(auto_now_add=True, verbose_name="Lu le")),
            ("document", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="read_confirmations", to="projects.pedagogicaldocument")), ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="document_read_confirmations", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-read_at"]}),
        migrations.AddConstraint(model_name="pedagogicaldocument", constraint=models.UniqueConstraint(fields=("title", "version"), name="unique_pedagogical_document_version")),
        migrations.AddConstraint(model_name="documentreadconfirmation", constraint=models.UniqueConstraint(fields=("document", "user"), name="unique_document_read_confirmation")),
    ]
