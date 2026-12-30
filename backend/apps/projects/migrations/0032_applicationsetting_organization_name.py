from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0031_evaluation_documents_signatures")]

    operations = [
        migrations.AddField(
            model_name="applicationsetting",
            name="organization_name",
            field=models.CharField(
                default="ESAIP",
                help_text="Nom utilisé dans les documents officiels et les exports.",
                max_length=150,
                verbose_name="Nom de l organisme",
            ),
        ),
    ]
