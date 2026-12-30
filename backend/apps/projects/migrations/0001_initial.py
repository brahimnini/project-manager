from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Campaign",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150)),
                ("programme", models.CharField(choices=[("BACHELOR", "Bachelor 3"), ("MSC", "MSc")], max_length=20)),
                ("academic_year", models.CharField(max_length=20)),
                ("promotion", models.CharField(max_length=100)),
                ("default_language", models.CharField(choices=[("fr", "Francais"), ("en", "English")], default="fr", max_length=2)),
                ("min_group_size", models.PositiveSmallIntegerField()),
                ("max_group_size", models.PositiveSmallIntegerField()),
                ("required_meetings", models.PositiveSmallIntegerField(default=3)),
                ("defense_duration_minutes", models.PositiveSmallIntegerField(default=40)),
                ("report_deadline_hours", models.PositiveSmallIntegerField(default=48)),
                ("group_formation_deadline", models.DateTimeField(blank=True, null=True)),
                ("subject_deadline", models.DateTimeField(blank=True, null=True)),
                ("publication_deadline", models.DateTimeField(blank=True, null=True)),
                ("archived_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-academic_year", "name"]},
        ),
        migrations.CreateModel(
            name="ProjectGroup",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("identifier", models.PositiveIntegerField()),
                ("name", models.CharField(blank=True, max_length=150)),
                ("finalized_at", models.DateTimeField(blank=True, null=True)),
                ("pedagogically_validated_at", models.DateTimeField(blank=True, null=True)),
                ("campaign", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="groups", to="projects.campaign")),
                ("responsible", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="responsible_project_groups", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["campaign", "identifier"]},
        ),
        migrations.CreateModel(
            name="CampaignMembership",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("PILOT", "Pilote"), ("TUTOR", "Tuteur"), ("JURY_MEMBER", "Membre du jury"), ("ASSISTANT", "Assistant(e)"), ("STUDENT", "Etudiant")], max_length=20)),
                ("campaign", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="projects.campaign")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["campaign", "role", "user__last_name", "user__first_name"]},
        ),
        migrations.CreateModel(
            name="GroupMembership",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("joined_at", models.DateTimeField(auto_now_add=True)),
                ("group", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="members", to="projects.projectgroup")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["group", "joined_at"]},
        ),
        migrations.AddConstraint(
            model_name="campaign",
            constraint=models.UniqueConstraint(fields=("name", "academic_year", "promotion"), name="unique_campaign_period"),
        ),
        migrations.AddConstraint(
            model_name="projectgroup",
            constraint=models.UniqueConstraint(fields=("campaign", "identifier"), name="unique_group_identifier_per_campaign"),
        ),
        migrations.AddConstraint(
            model_name="campaignmembership",
            constraint=models.UniqueConstraint(fields=("user", "campaign", "role"), name="unique_user_campaign_role"),
        ),
        migrations.AddConstraint(
            model_name="groupmembership",
            constraint=models.UniqueConstraint(fields=("group", "user"), name="unique_group_member"),
        ),
    ]
