"""Orientation vers un spécialiste reliée à la visite que l'accueil ouvre pour elle."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0027_hospitalisation_paiement'),
    ]

    operations = [
        migrations.AddField(
            model_name='orientationspecialiste', name='visite_creee',
            field=models.UUIDField(blank=True, null=True, verbose_name='Visite ouverte pour cette orientation'),
        ),
    ]
