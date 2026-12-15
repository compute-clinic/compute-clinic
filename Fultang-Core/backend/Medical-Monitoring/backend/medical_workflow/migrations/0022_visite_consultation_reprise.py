"""Visite couverte par une consultation payée encore valable (réglage consultation.validite)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0021_paiement_par_acte_soins_termines'),
    ]

    operations = [
        migrations.AddField(
            model_name='visite',
            name='consultation_reprise_de',
            field=models.UUIDField(blank=True, help_text='Visite dont la consultation payée, encore valable, couvre celle-ci (réglage consultation.validite).', null=True),
        ),
    ]
