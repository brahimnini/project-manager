from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0022_programme_promotion_free_text"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name="AuditEvent", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("action", models.CharField(max_length=80, verbose_name="Action")),
        ("object_type", models.CharField(blank=True, max_length=100, verbose_name="Type d objet")),
        ("object_id", models.CharField(blank=True, max_length=100, verbose_name="Identifiant objet")),
        ("details", models.JSONField(blank=True, default=dict, verbose_name="Details")),
        ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Date")),
        ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="audit_events", to=settings.AUTH_USER_MODEL)),
        ("campaign", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="audit_events", to="projects.campaign")),
    ], options={"ordering": ["-created_at"], "verbose_name": "Evenement de journalisation", "verbose_name_plural": "Journalisation des actions"})]
