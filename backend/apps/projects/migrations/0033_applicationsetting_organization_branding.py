from django.db import migrations, models
import django.core.validators


class Migration(migrations.Migration):
    dependencies = [("projects", "0032_applicationsetting_organization_name")]

    operations = [
        migrations.AddField(
            model_name="applicationsetting",
            name="organization_abbreviation",
            field=models.CharField(blank=True, default="ESAIP", help_text="Abréviation affichée dans les interfaces.", max_length=30, verbose_name="Abréviation de l organisme"),
        ),
        migrations.AddField(
            model_name="applicationsetting",
            name="organization_mark",
            field=models.FileField(blank=True, help_text="Image utilisée comme sigle dans les interfaces et les documents.", null=True, upload_to="branding/", validators=[django.core.validators.FileExtensionValidator(allowed_extensions=["png", "jpg", "jpeg", "webp"])], verbose_name="Sigle de l organisme"),
        ),
    ]
