from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0019_platformmembership")]
    operations = [migrations.CreateModel(name="ApplicationSetting", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("platform_name", models.CharField(default="ESAIP Projets", max_length=150, verbose_name="Nom de la plateforme")),
        ("default_language", models.CharField(choices=[("fr", "Francais"), ("en", "English")], default="fr", max_length=2, verbose_name="Langue par defaut")),
        ("email_mode", models.CharField(choices=[("DISABLED", "Desactive"), ("MANUAL", "Preparation manuelle"), ("SMTP", "SMTP automatique")], default="MANUAL", max_length=10, verbose_name="Mode courriel")),
        ("smtp_host", models.CharField(blank=True, max_length=200, verbose_name="Serveur SMTP")), ("smtp_port", models.PositiveIntegerField(default=587, verbose_name="Port SMTP")), ("smtp_sender", models.EmailField(blank=True, max_length=254, verbose_name="Adresse expediteur")),
        ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Mis a jour le")),
        ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="updated_application_settings", to=settings.AUTH_USER_MODEL)),
    ])]
