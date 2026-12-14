"""Rendez-vous : identifiant du personnel concerné (rempli depuis l'ancien champ texte quand c'est un UUID)."""
import uuid

from django.db import migrations, models


def remplir_personnel_id(apps, schema_editor):
    RendezVous = apps.get_model('patient_informations', 'RendezVous')
    for rdv in RendezVous.objects.using(schema_editor.connection.alias).filter(personnel_id__isnull=True):
        try:
            rdv.personnel_id = uuid.UUID(str(rdv.personnel_concerne or '').strip())
        except ValueError:
            continue
        rdv.save(update_fields=['personnel_id'])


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
