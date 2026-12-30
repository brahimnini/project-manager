from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0016_notification")]
    operations = [migrations.CreateModel(name="NotificationBroadcast", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("title", models.CharField(max_length=200, verbose_name="Titre")),
        ("message", models.TextField(verbose_name="Message")),
        ("priority", models.CharField(choices=[("LOW", "Faible"), ("NORMAL", "Normale"), ("HIGH", "Haute"), ("URGENT", "Urgente")], default="NORMAL", max_length=10, verbose_name="Priorite")),
        ("mandatory", models.BooleanField(default=False, verbose_name="Notification obligatoire")),
        ("link", models.URLField(blank=True, verbose_name="Lien")),
        ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Creee le")),
        ("dispatched_at", models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Diffusee le")),
        ("campaign", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notification_broadcasts", to="projects.campaign", verbose_name="Campagne")),
        ("groups", models.ManyToManyField(related_name="notification_broadcasts", to="projects.projectgroup", verbose_name="Groupes destinataires")),
    ])]
