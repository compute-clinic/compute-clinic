# Sprint 2 : machine à états des besoins, historique, lien au catalogue.

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def codes_existants(apps, schema_editor):
    """Les besoins déjà créés gardent le code que l'écran affichait (BES-<numéro>).

    Les demandes d'achat déjà transmises à la comptabilité financière portent ce code
    dans leur description : le changer casserait leur lien avec le besoin.
    """
    alias = schema_editor.connection.alias
    Besoin = apps.get_model('comptabilite_matiere', 'Besoin')
    for besoin in Besoin.objects.using(alias).filter(code_besoin__isnull=True).only('pk'):
        Besoin.objects.using(alias).filter(pk=besoin.pk).update(code_besoin=f"BES-{besoin.pk}")


class Migration(migrations.Migration):

    dependencies = [
        ('comptabilite_matiere', '0015_besoin_fournisseur_souhaite'),
    ]

    operations = [
        migrations.AddField(
            model_name='besoin',
            name='code_besoin',
            field=models.CharField(
                blank=True, max_length=30, null=True, unique=True,
                help_text='Référence unique, générée à la création (BES-<numéro>-<suffixe>)',
                verbose_name='Code du besoin',
            ),
        ),
        migrations.AddField(
            model_name='lignebesoin',
            name='id_materiel',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='lignes_besoin', to='comptabilite_matiere.materiel',
                verbose_name='Article du catalogue',
            ),
        ),
        migrations.AddField(
            model_name='lignebesoin',
            name='prix_unitaire_estime',
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=12, null=True,
                help_text="Prix d'achat du catalogue au moment de la demande",
                verbose_name='Prix unitaire estimé',
            ),
        ),
        migrations.CreateModel(
            name='HistoriqueStatutBesoin',
            fields=[
                ('id_historique', models.AutoField(primary_key=True, serialize=False)),
                ('ancien_statut', models.CharField(max_length=20, verbose_name='Ancien statut')),
                ('nouveau_statut', models.CharField(max_length=20, verbose_name='Nouveau statut')),
                ('id_personnel', models.CharField(
                    blank=True, default='', max_length=36,
                    help_text="Identifiant de l'agent connecté (en-tête de la passerelle)",
                    verbose_name='Auteur du changement')),
                ('commentaire', models.TextField(blank=True, default='', verbose_name='Commentaire')),
                ('date_changement', models.DateTimeField(
                    default=django.utils.timezone.now, verbose_name='Date du changement')),
                ('id_besoin', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name='historique',
                    to='comptabilite_matiere.besoin', verbose_name='Besoin')),
            ],
            options={
                'verbose_name': "Changement d'état d'un besoin",
                'verbose_name_plural': "Changements d'état des besoins",
                'db_table': 'comptabilite_matiere_historique_statut_besoin',
                'ordering': ['id_besoin', 'date_changement', 'id_historique'],
            },
        ),
        migrations.RunPython(codes_existants, migrations.RunPython.noop),
    ]
