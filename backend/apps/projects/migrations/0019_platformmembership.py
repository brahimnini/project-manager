from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0018_communication")]
    operations = [migrations.CreateModel(name="PlatformMembership", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("role", models.CharField(choices=[("PLATFORM_ADMIN", "Administrateur de plateforme"), ("TECHNICAL_ADMIN", "Administrateur technique")], default="PLATFORM_ADMIN", max_length=20, verbose_name="Role systeme")),
        ("active", models.BooleanField(default=True, verbose_name="Acces actif")),
        ("assigned_at", models.DateTimeField(auto_now_add=True, verbose_name="Attribue le")),
        ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="platform_membership", to=settings.AUTH_USER_MODEL, verbose_name="Utilisateur")),
    ])]
