from django.db import migrations, models


def copy_campaign_capacities(apps, schema_editor):
    CampaignMembership = apps.get_model("projects", "CampaignMembership")
    TutorCampaignCapacity = apps.get_model("projects", "TutorCampaignCapacity")

    for old_capacity in TutorCampaignCapacity.objects.select_related("tutor", "campaign"):
        membership, _ = CampaignMembership.objects.get_or_create(
            user_id=old_capacity.tutor.user_id,
            campaign_id=old_capacity.campaign_id,
            role="TUTOR",
        )
        if membership.tutor_capacity is None and old_capacity.capacity is not None:
            membership.tutor_capacity = old_capacity.capacity
            membership.save(update_fields=["tutor_capacity"])


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0004_alter_campaign_academic_year_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="campaignmembership",
            name="tutor_capacity",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Nombre maximal de groupes que ce tuteur peut encadrer dans cette campagne.",
                null=True,
                verbose_name="Capacite du tuteur pour cette campagne",
            ),
        ),
        migrations.RunPython(copy_campaign_capacities, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="tutorprofile",
            name="user",
        ),
        migrations.DeleteModel(name="TutorCampaignCapacity"),
        migrations.DeleteModel(name="TutorProfile"),
    ]
