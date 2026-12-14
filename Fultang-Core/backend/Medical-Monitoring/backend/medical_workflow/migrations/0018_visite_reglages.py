"""Réglages de l'établissement copiés dans chaque visite à son ouverture ; urgence grave."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0017_examen_medecin_prescripteur_nom'),
    ]

    operations = [
        migrations.AddField(
            model_name='visite', name='urgence_grave',
            field=models.BooleanField(
                default=False, verbose_name='Urgence grave',
                help_text=("Avec le réglage « urgences.paiement = selon_gravite », seule une urgence grave "
                           "passe avant le paiement."),
            ),
        ),
        migrations.AddField(
            model_name='visite', name='reglages_version',
            field=models.PositiveIntegerField(blank=True, null=True,
                                              verbose_name="Version des réglages de l'établissement"),
        ),
        migrations.AddField(
            model_name='visite', name='reglages',
            field=models.JSONField(
                blank=True, default=dict, verbose_name="Réglages en vigueur à l'ouverture",
                help_text=("Copie des réglages de l'établissement au moment où la visite a été ouverte : "
                           "un changement de réglage ne modifie pas une visite en cours."),
            ),
        ),
    ]
