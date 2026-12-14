"""Quittance : identifiant (UUID) du caissier, que l'ancien champ entier ne pouvait pas contenir."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('caisse', '0004_quittance_visite_message_sortant'),
    ]

    operations = [
        migrations.AddField(
            model_name='quittance', name='caissier_uuid',
            field=models.CharField(blank=True, max_length=36, null=True, verbose_name='Identifiant du caissier',
                                   help_text="# EXT : identifiant (UUID) de l'agent au service du personnel ; "
                                             "caissier_id (entier) ne pouvait pas le contenir et restait vide."),
        ),
    ]
