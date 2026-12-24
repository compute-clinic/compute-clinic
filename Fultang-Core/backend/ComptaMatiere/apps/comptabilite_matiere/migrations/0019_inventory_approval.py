"""Validation d'un inventaire par la Direction (CM-S4-04). Aucune donnée existante n'est modifiée."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('comptabilite_matiere', '0018_materiel_catalogue_fields'),
    ]

    operations = [
        migrations.AlterField(
            model_name='archiveinventaire',
            name='statut',
            field=models.CharField(
                choices=[
                    ('OUVERT', 'Ouvert'), ('A_VALIDER', 'En attente de validation'),
                    ('CLOTURE', 'Clôturé'), ('ANNULE', 'Annulé'),
                ],
                default='OUVERT', help_text="État actuel de l'inventaire", max_length=10, verbose_name='Statut',
            ),
        ),
        migrations.AddField(
            model_name='archiveinventaire',
            name='requires_approval',
            field=models.BooleanField(
                default=False, help_text="Le stock ne change qu'après l'accord du Directeur",
                verbose_name='Validation de la Direction requise',
            ),
        ),
        migrations.AddField(
            model_name='archiveinventaire',
            name='submitted_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Date de soumission'),
        ),
        migrations.AddField(
            model_name='archiveinventaire',
            name='submitted_by',
            field=models.CharField(blank=True, default='', max_length=36, verbose_name='ID du soumetteur'),
        ),
        migrations.AddField(
            model_name='archiveinventaire',
            name='decided_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Date de décision'),
        ),
        migrations.AddField(
            model_name='archiveinventaire',
            name='decided_by',
            field=models.CharField(blank=True, default='', max_length=36, verbose_name='ID du décideur'),
        ),
        migrations.AddField(
            model_name='archiveinventaire',
            name='decision_comment',
            field=models.TextField(blank=True, default='', verbose_name='Commentaire de la décision'),
        ),
        migrations.AddField(
            model_name='lignearchiveinventaire',
            name='stock_at_count',
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name='Stock au moment du comptage'),
        ),
        migrations.AddField(
            model_name='lignearchiveinventaire',
            name='purchase_price',
            field=models.DecimalField(
                blank=True, decimal_places=2, help_text="Prix d'achat au démarrage de l'inventaire, pour chiffrer l'écart",
                max_digits=12, null=True, verbose_name="Prix d'achat",
            ),
        ),
    ]
