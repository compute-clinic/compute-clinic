"""Séjour payé à la caisse : l'hospitalisation compte dans le reste dû jusqu'à la sortie."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0026_visite_ticket'),
    ]

    operations = [
        migrations.AddField(model_name='hospitalisation', name='paiement_valide',
                            field=models.BooleanField(default=False, verbose_name='Séjour payé à la caisse')),
        migrations.AddField(model_name='hospitalisation', name='date_paiement',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='hospitalisation', name='quittance_id',
                            field=models.CharField(blank=True, max_length=64, null=True)),
    ]
