"""Remise des résultats au patient (réglages « resultats.remise_externe » et « resultats.remise_hospitalise »)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0023_visite_parametres_dispenses'),
    ]

    operations = [
        migrations.AddField(
            model_name='examen',
            name='remis_au_patient_le',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Résultats remis au patient le'),
        ),
        migrations.AddField(
            model_name='examen',
            name='remis_par',
            field=models.CharField(blank=True, default='', max_length=100, verbose_name='Remis par'),
        ),
    ]
