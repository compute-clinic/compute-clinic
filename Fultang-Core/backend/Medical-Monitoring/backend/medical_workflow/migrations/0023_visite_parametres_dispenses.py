"""Paramètres dispensés selon le réglage « parametres.regle », et valeurs propres à un service ou à un médecin."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0022_visite_consultation_reprise'),
    ]

    operations = [
        migrations.AddField(
            model_name='visite',
            name='parametres_dispenses',
            field=models.BooleanField(default=False, help_text='Paramètres non requis pour cette visite (réglage parametres.regle) : elle va du paiement au médecin.'),
        ),
        migrations.AddField(
            model_name='visite',
            name='reglages_surcharges',
            field=models.JSONField(blank=True, default=dict, help_text="Valeurs propres à un service ou à un médecin en vigueur à l'ouverture (troisième niveau de réglage)."),
        ),
    ]
