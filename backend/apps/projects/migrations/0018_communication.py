from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("projects", "0017_notificationbroadcast")]
    operations = [
        migrations.CreateModel(name="CommunicationTemplate", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("code", models.SlugField(max_length=80, unique=True, verbose_name="Code")), ("name", models.CharField(max_length=150, verbose_name="Nom")),
            ("language", models.CharField(choices=[("fr", "Francais"), ("en", "English")], default="fr", max_length=2, verbose_name="Langue")),
            ("subject", models.CharField(max_length=200, verbose_name="Objet")), ("body", models.TextField(verbose_name="Contenu")), ("active", models.BooleanField(default=True, verbose_name="Modele actif")),
            ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Cree le")), ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Mis a jour le")),
        ], options={"ordering": ["name", "language"]}),
        migrations.CreateModel(name="CommunicationDispatch", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("subject_snapshot", models.CharField(blank=True, max_length=200, verbose_name="Objet prepare")), ("body_snapshot", models.TextField(blank=True, verbose_name="Contenu prepare")),
            ("recipient_count", models.PositiveIntegerField(default=0, verbose_name="Nombre de destinataires")),
            ("status", models.CharField(choices=[("PREPARED", "Prepare"), ("MANUAL_SENT", "Envoye manuellement"), ("EMAIL_SENT", "Envoye par courriel")], default="PREPARED", max_length=20)),
            ("scheduled_at", models.DateTimeField(blank=True, null=True, verbose_name="Programmee le")), ("prepared_at", models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Preparee le")), ("sent_at", models.DateTimeField(blank=True, editable=False, null=True, verbose_name="Envoyee le")), ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Creee le")),
            ("campaign", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="communication_dispatches", to="projects.campaign", verbose_name="Campagne")),
            ("created_by", models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="created_communication_dispatches", to=settings.AUTH_USER_MODEL)),
            ("template", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="dispatches", to="projects.communicationtemplate", verbose_name="Modele")),
            ("groups", models.ManyToManyField(blank=True, related_name="communication_dispatches", to="projects.projectgroup", verbose_name="Groupes")),
            ("recipients", models.ManyToManyField(blank=True, related_name="communication_dispatches", to=settings.AUTH_USER_MODEL, verbose_name="Destinataires directs")),
        ], options={"ordering": ["-created_at"]}),
    ]
