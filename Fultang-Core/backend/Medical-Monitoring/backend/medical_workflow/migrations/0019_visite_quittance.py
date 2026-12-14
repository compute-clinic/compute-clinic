"""Lien entre la visite et la quittance qui a payé sa consultation."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0018_visite_reglages'),
    ]

    operations = [
        migrations.AddField(
            model_name='visite', name='quittance_id',
            field=models.CharField(blank=True, max_length=64, null=True,
                                   verbose_name='Quittance qui a payé la consultation'),
        ),
    ]
