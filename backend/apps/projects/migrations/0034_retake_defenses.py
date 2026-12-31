from django.db import migrations, models
import django.db.models.deletion


def attach_existing_evaluations(apps, schema_editor):
    DefenseSession = apps.get_model("projects", "DefenseSession")
    EvaluationSheet = apps.get_model("projects", "EvaluationSheet")
    normal_kind = "NORMAL"
    for evaluation in EvaluationSheet.objects.filter(session__isnull=True):
        session = DefenseSession.objects.filter(group_id=evaluation.group_id, kind=normal_kind).first()
        if session:
            evaluation.session_id = session.pk
            evaluation.save(update_fields=["session"])


class Migration(migrations.Migration):
    dependencies = [("projects", "0033_applicationsetting_organization_branding")]

    operations = [
        migrations.AddField(
            model_name="campaign",
            name="retake_passing_mark",
            field=models.DecimalField(decimal_places=2, default=10, max_digits=4, verbose_name="Seuil de réussite (sur 20)"),
        ),
        migrations.AddField(
            model_name="defensesession",
            name="kind",
            field=models.CharField(
                choices=[("NORMAL", "Soutenance"), ("RETAKE", "Soutenance de rattrapage")],
                default="NORMAL",
                max_length=10,
                verbose_name="Type de soutenance",
            ),
        ),
        migrations.AlterField(
            model_name="defensesession",
            name="group",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="defense_sessions",
                to="projects.projectgroup",
            ),
        ),
        migrations.CreateModel(
            name="DefenseSessionParticipant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="participants", to="projects.defensesession")),
                ("membership", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="defense_session_participations", to="projects.groupmembership")),
            ],
            options={"ordering": ["session", "membership__joined_at"]},
        ),
        migrations.AddConstraint(
            model_name="defensesession",
            constraint=models.UniqueConstraint(fields=("group", "kind"), name="unique_group_defense_kind"),
        ),
        migrations.AddConstraint(
            model_name="defensesessionparticipant",
            constraint=models.UniqueConstraint(fields=("session", "membership"), name="unique_defense_session_participant"),
        ),
        migrations.AlterField(
            model_name="evaluationsheet",
            name="group",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="evaluations",
                to="projects.projectgroup",
                verbose_name="Groupe",
            ),
        ),
        migrations.AddField(
            model_name="evaluationsheet",
            name="session",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="evaluation_sheets",
                to="projects.defensesession",
                verbose_name="Soutenance",
            ),
        ),
        migrations.RunPython(attach_existing_evaluations, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="evaluationsheet",
            constraint=models.UniqueConstraint(
                condition=models.Q(("session__isnull", False)),
                fields=("session",),
                name="unique_evaluation_per_defense_session",
            ),
        ),
    ]
