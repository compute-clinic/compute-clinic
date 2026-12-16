"""Date de chaque soin administré, pour le dossier du patient (les soins déjà enregistrés n'en ont pas)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("medical_workflow", "0028_orientation_visite_creee"),
    ]

    operations = [
        migrations.AddField(
            model_name="soinadministre",
            name="date_heure",
            field=models.DateTimeField(auto_now_add=True, null=True, verbose_name="Date et heure du soin"),
        ),
    ]
