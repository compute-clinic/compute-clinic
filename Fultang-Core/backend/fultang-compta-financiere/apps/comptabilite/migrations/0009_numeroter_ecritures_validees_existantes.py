"""
Numérotation des écritures déjà validées avant la numérotation continue
(feuille de route 1.3).

Pour chaque couple (journal, exercice), les écritures validées sans numéro de
pièce sont numérotées dans l'ordre chronologique (date de l'écriture, date de
validation, identifiant), puis le compteur de la série est réglé sur le
dernier numéro attribué. Aucun montant ni aucune ligne n'est modifié.

La migration écrit dans la base en cours de migration
(`schema_editor.connection.alias`) : chaque établissement a sa propre base.
"""
from django.db import migrations


def numeroter(apps, schema_editor):
    base = schema_editor.connection.alias
    Ecriture = apps.get_model('comptabilite', 'EcritureComptable')
    Sequence = apps.get_model('comptabilite', 'SequencePiece')

    a_numeroter = (
        Ecriture.objects.using(base)
        .filter(statut='validee', numero_piece__isnull=True, exercice__isnull=False)
        .select_related('journal', 'exercice')
        .order_by('journal_id', 'exercice_id', 'date_ecriture', 'date_validation', 'id')
    )

    courante = None
    rang = 0
    for ecriture in a_numeroter.iterator():
        cle = (ecriture.journal_id, ecriture.exercice_id)
        if cle != courante:
            courante = cle
            sequence, _ = Sequence.objects.using(base).get_or_create(
                journal_id=ecriture.journal_id, exercice_id=ecriture.exercice_id,
            )
            rang = sequence.dernier_numero
        rang += 1
        numero = f"{ecriture.journal.code}-{ecriture.exercice.annee}-{rang:06d}"
        # update() : les modèles historiques n'ont pas la garde d'intangibilité,
        # et seul le numéro de pièce est renseigné.
        Ecriture.objects.using(base).filter(pk=ecriture.pk).update(numero_piece=numero)
        Sequence.objects.using(base).filter(
            journal_id=ecriture.journal_id, exercice_id=ecriture.exercice_id,
        ).update(dernier_numero=rang)


class Migration(migrations.Migration):

    dependencies = [
        ('comptabilite', '0008_socle_ecritures_numerotation_contre_passation'),
    ]

    operations = [
        migrations.RunPython(numeroter, migrations.RunPython.noop),
    ]
