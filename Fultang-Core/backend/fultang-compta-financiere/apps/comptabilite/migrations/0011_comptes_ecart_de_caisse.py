"""Comptes d'écart de caisse (2.4) ajoutés aux plans de comptes déjà en place.

658 et 758 ne sont créés que si l'établissement a un plan de comptes (compte de caisse
présent) et ne les a pas encore : un compte existant n'est jamais modifié.
"""
from django.db import migrations

COMPTES = [
    ('658', 'Charges diverses — écarts de caisse (manquants)', '6', 'charge'),
    ('758', 'Produits divers — écarts de caisse (excédents)', '7', 'produit'),
]


def ajouter(apps, schema_editor):
    base = schema_editor.connection.alias
    Compte = apps.get_model('comptabilite', 'CompteComptable')
    if not Compte.objects.using(base).filter(numero_compte__startswith='57').exists():
        return
    for numero, libelle, classe, type_compte in COMPTES:
        Compte.objects.using(base).get_or_create(
            numero_compte=numero, defaults={'libelle': libelle, 'classe': classe, 'type_compte': type_compte})


class Migration(migrations.Migration):

    dependencies = [('comptabilite', '0010_liens_facturation_patient')]

    operations = [migrations.RunPython(ajouter, migrations.RunPython.noop)]
