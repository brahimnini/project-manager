from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0015_pedagogical_library")]
    operations = [migrations.CreateModel(name="Notification", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("title", models.CharField(max_length=200, verbose_name="Titre")),
        ("message", models.TextField(verbose_name="Message")),
        ("priority", models.CharField(choices=[("LOW", "Faible"), ("NORMAL", "Normale"), ("HIGH", "Haute"), ("URGENT", "Urgente")], default="NORMAL", max_length=10, verbose_name="Priorite")),
        ("mandatory", models.BooleanField(default=False, verbose_name="Notification obligatoire")),
        ("link", models.URLField(blank=True, verbose_name="Lien")),
        ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Creee le")),
        ("read_at", models.DateTimeField(blank=True, null=True, verbose_name="Lue le")),
        ("campaign", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="projects.campaign", verbose_name="Campagne")),
        ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to=settings.AUTH_USER_MODEL, verbose_name="Destinataire")),
    ])]
