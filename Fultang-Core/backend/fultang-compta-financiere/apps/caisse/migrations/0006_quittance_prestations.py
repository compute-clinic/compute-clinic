"""Chaque quittance garde la liste des actes qu'elle paie (visite, examen, médicament, hospitalisation).
Reprise de notre correction du 28/11 (ancienne migration 0004_quittance_prestations)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('caisse', '0005_quittance_caissier_uuid'),
    ]

    operations = [
        migrations.AddField(
            model_name='quittance',
            name='prestations',
            field=models.JSONField(
                blank=True, default=list, verbose_name='Actes payés',
                help_text="Identifiants des actes réglés par cette quittance (ex. « examen-<uuid> »).",
            ),
        ),
    ]
