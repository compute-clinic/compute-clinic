"""Rendez-vous : identifiant du personnel concerné (rempli depuis l'ancien champ texte quand c'est un UUID)."""
import uuid

from django.db import migrations, models


def remplir_personnel_id(apps, schema_editor):
    RendezVous = apps.get_model('patient_informations', 'RendezVous')
    base = schema_editor.connection.alias
    # Toujours préciser la base : pendant une migration, aucun établissement
    # n'est fixé dans le contexte, et le routeur refuserait d'en choisir une.
    for pk, concerne in RendezVous.objects.using(base).filter(personnel_id__isnull=True).values_list('pk', 'personnel_concerne'):
        try:
            personnel_id = uuid.UUID(str(concerne or '').strip())
        except ValueError:
            continue
        RendezVous.objects.using(base).filter(pk=pk).update(personnel_id=personnel_id)


class Migration(migrations.Migration):

    dependencies = [
        ('patient_informations', '0009_donneescliniques_poids_taille_optional'),
    ]

    operations = [
        migrations.AddField(
            model_name='rendezvous', name='personnel_id',
            field=models.UUIDField(blank=True, db_index=True, null=True,
                                   verbose_name='Identifiant du personnel concerné'),
        ),
        migrations.RunPython(remplir_personnel_id, migrations.RunPython.noop),
    ]
