from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def copy_existing_roles(apps, schema_editor):
    UserRoleDeclaration = apps.get_model("projects", "UserRoleDeclaration")
    CampaignMembership = apps.get_model("projects", "CampaignMembership")
    managed_roles = {"STUDENT", "TUTOR", "JURY_MEMBER"}
    roles_by_user = {}
    for user_id, role in CampaignMembership.objects.values_list("user_id", "role").distinct():
        if role in managed_roles:
            roles_by_user.setdefault(user_id, set()).add(role)
    for user_id, roles in roles_by_user.items():
        # Les anciennes données peuvent contenir une incohérence ; l'étudiant est prioritaire.
        if "STUDENT" in roles:
            UserRoleDeclaration.objects.get_or_create(user_id=user_id, role="STUDENT")
        else:
            for role in roles:
                UserRoleDeclaration.objects.get_or_create(user_id=user_id, role=role)


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0024_userprofile"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="UserRoleDeclaration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("STUDENT", "Étudiant"), ("TUTOR", "Tuteur"), ("JURY_MEMBER", "Membre du jury")], max_length=20, verbose_name="Rôle de base")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="role_declarations", to=settings.AUTH_USER_MODEL, verbose_name="Utilisateur")),
            ],
            options={
                "ordering": ["user", "role"],
                "constraints": [models.UniqueConstraint(fields=("user", "role"), name="unique_user_declared_role")],
            },
        ),
        migrations.RunPython(copy_existing_roles, migrations.RunPython.noop),
    ]
