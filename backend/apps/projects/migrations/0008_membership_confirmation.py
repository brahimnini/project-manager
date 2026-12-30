from django.db import migrations, models


def copy_confirmations(apps, schema_editor):
    GroupMembership = apps.get_model("projects", "GroupMembership")
    GroupConfirmation = apps.get_model("projects", "GroupConfirmation")
    for confirmation in GroupConfirmation.objects.all():
        GroupMembership.objects.filter(
            group_id=confirmation.group_id,
            user_id=confirmation.user_id,
        ).update(confirmed=True)


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0007_groupconfirmation"),
    ]

    operations = [
        migrations.AddField(
            model_name="groupmembership",
            name="confirmed",
            field=models.BooleanField(default=False, verbose_name="Confirme la finalisation"),
        ),
        migrations.RunPython(copy_confirmations, migrations.RunPython.noop),
        migrations.DeleteModel(name="GroupConfirmation"),
    ]
