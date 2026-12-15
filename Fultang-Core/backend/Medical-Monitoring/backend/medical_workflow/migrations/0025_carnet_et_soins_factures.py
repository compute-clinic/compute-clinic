"""Carnet vendu à l'inscription (« patient.carnet ») et actes infirmiers payés à l'unité (« soins.actes_factures »)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0024_examen_remise_au_patient'),
    ]

    operations = [
        migrations.AddField(
            model_name='visite', name='carnet_montant',
            field=models.PositiveIntegerField(default=0, help_text='Prix du carnet dû à cette visite (FCFA).'),
        ),
        migrations.AddField(model_name='visite', name='carnet_paye', field=models.BooleanField(default=False)),
        migrations.AddField(
            model_name='soinadministre', name='facture',
            field=models.BooleanField(default=False, verbose_name="Facturé à l'unité"),
        ),
        migrations.AddField(
            model_name='soinadministre', name='paiement_valide',
            field=models.BooleanField(default=False, verbose_name='Payé à la caisse'),
        ),
        migrations.AddField(model_name='soinadministre', name='date_paiement',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='soinadministre', name='quittance_id',
                            field=models.CharField(blank=True, max_length=64, null=True)),
    ]
