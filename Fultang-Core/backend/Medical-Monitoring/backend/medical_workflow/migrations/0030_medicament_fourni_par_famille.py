"""Médicament apporté par la famille : remis sans sortie de stock, il n'est pas dû à la caisse."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("medical_workflow", "0029_soin_date_heure"),
    ]

    operations = [
        migrations.AddField(
            model_name="medicamentprescrit",
            name="fourni_par_famille",
            field=models.BooleanField(
                default=False,
                help_text="Remis sans sortir du stock de la pharmacie : rien n'est dû à la caisse.",
                verbose_name="Apporté par la famille",
            ),
        ),
    ]
