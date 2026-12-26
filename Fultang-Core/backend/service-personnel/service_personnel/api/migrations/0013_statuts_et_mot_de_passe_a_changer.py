"""Statuts d'agent fiables et mot de passe à changer (IP-S1-03).

1. Deux statuts rejoignent le modèle : « Licencié » et « Retraité » (l'écran du
   RH les proposait déjà, sans que le modèle les connaisse).
2. Les statuts mal écrits enregistrés par l'ancienne modification générique
   (« actif », « licencie »…) sont remis à la valeur exacte du modèle ; une
   valeur qui ne désigne aucun statut devient « Autre ».
3. Nouveau champ doit_changer_mot_de_passe (faux pour les comptes existants).
"""
import unicodedata

from django.db import migrations, models

MODELES = ['medecin', 'medecingeneraliste', 'infirmiere', 'receptionniste', 'comptablefinancier',
           'comptablematiere', 'caissier', 'laborantin', 'pharmacien', 'directeur', 'admin', 'responsablerh']

STATUTS = ['Actif', 'Congé', 'Suspendu', 'Licencié', 'Retraité', 'Autre']
CHOIX = [(s, s) for s in STATUTS]


def _cle(texte):
    return ''.join(c for c in unicodedata.normalize('NFD', texte) if unicodedata.category(c) != 'Mn').strip().lower()


def remettre_les_statuts(apps, schema_editor):
    base = schema_editor.connection.alias
    exacts = {_cle(s): s for s in STATUTS}
    for nom in MODELES:
        modele = apps.get_model('api', nom)
        for valeur in modele.objects.using(base).exclude(statut__in=STATUTS).values_list('statut', flat=True).distinct():
            cible = exacts.get(_cle(valeur or ''), 'Autre')
            modele.objects.using(base).filter(statut=valeur).update(statut=cible)


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0012_etablissement_obligatoire'),
    ]

    operations = [
        *[migrations.AlterField(
            model_name=nom,
            name='statut',
            field=models.CharField(choices=CHOIX, default='Actif', max_length=20),
        ) for nom in MODELES],
        migrations.RunPython(remettre_les_statuts, migrations.RunPython.noop),
        *[migrations.AddField(
            model_name=nom,
            name='doit_changer_mot_de_passe',
            field=models.BooleanField(default=False),
        ) for nom in MODELES],
    ]
