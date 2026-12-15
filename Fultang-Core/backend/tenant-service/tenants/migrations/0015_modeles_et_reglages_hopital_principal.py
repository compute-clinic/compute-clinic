"""Modèles d'établissement de l'Axe 1 et réglages en place de l'hôpital principal.

1. Les quatre modèles de départ du document de l'Axe 1 (section 5.2). Ce que le
   terrain ne précise pas (prix du carnet, montant de la caution) ou ce sur quoi
   les établissements divergent (validité, urgences) est demandé à la création
   (`a_demander`), jamais inventé.
2. L'hôpital principal reçoit une première version qui garde son fonctionnement
   actuel, s'il n'a encore aucun réglage : les nouveaux défauts du catalogue
   (ceux du terrain) ne s'appliquent pas à lui sans décision.
"""
from django.db import migrations

HOPITAL_PRINCIPAL_ID = "00000000-0000-4000-8000-0000000f0174"

MODELES = [
    {
        "nom": "Hôpital public", "ordre": 10,
        "description": "Caisse distincte ; carnet payant ; paramètres systématiques, après le paiement ; "
                       "examens payés après prescription ; caution à l'hospitalisation et sortie "
                       "subordonnée au solde (E2, E7, E9).",
        "valeurs": {
            "accueil.encaissement": "caisse", "parametres.regle": "toujours",
            "parcours.ordre": "paiement_puis_parametres", "examens.paiement": "apres_prescription",
            "sortie.solde_exige": True,
        },
        "a_demander": ["consultation.validite", "urgences.paiement", "patient.carnet", "hospitalisation.caution"],
    },
    {
        "nom": "Hôpital privé", "ordre": 20,
        "description": "Ticket puis caisse ; accueil par service ; assurance active avec une grille "
                       "« assuré » distincte ; rendez-vous obligatoire possible par médecin ; validité "
                       "14 jours ; résultats remis sur reçu (E3).",
        "valeurs": {
            "accueil.encaissement": "caisse", "accueil.ticket_file": True, "accueil.par_service": True,
            "assurance.active": True, "consultation.validite": 14,
            "resultats.remise_externe": "laboratoire_sur_recu",
        },
        "a_demander": [],
    },
    {
        "nom": "Clinique", "ordre": 30,
        "description": "Accueil unique qui vérifie la validité ; disponibilité du médecin vérifiée avant "
                       "paiement ; paramètres selon le médecin ; accouchements et césariennes par les "
                       "urgences (E4).",
        "valeurs": {
            "accueil.par_service": False, "planning.disponibilite_avant_paiement": True,
            "parametres.regle": "selon_medecin", "maternite.circuit": "urgences",
        },
        "a_demander": [],
    },
    {
        "nom": "Petit hôpital ou centre de santé", "ordre": 40,
        "description": "L'accueil encaisse ; paramètres pour le généraliste seulement ; spécialistes "
                       "visiteurs ; retour avec les résultats sans repayer (E1).",
        "valeurs": {
            "accueil.encaissement": "accueil", "parametres.regle": "par_type_consultation",
            "praticiens.visiteurs": True,
        },
        "a_demander": ["consultation.validite"],
    },
]

# Fonctionnement en place à l'hôpital principal (décisions de l'Axe 2 du 14/12/2026).
REGLAGES_HOPITAL_PRINCIPAL = {
    "parcours.ordre": "paiement_puis_parametres",
    "consultation.validite": 1,
    "urgences.paiement": "soins_d_abord",
    "sortie.solde_exige": False,
    "produits.fournis_par": "pharmacie",
    "assurance.active": True,
    "garant.obligatoire": "jamais",
}


def charger(apps, schema_editor):
    alias = schema_editor.connection.alias
    Modele = apps.get_model("tenants", "ModeleEtablissement")
    for m in MODELES:
        Modele.objects.using(alias).get_or_create(nom=m["nom"], defaults={
            "description": m["description"], "valeurs": m["valeurs"], "a_demander": m["a_demander"],
            "ordre": m["ordre"]})
    Tenant = apps.get_model("tenants", "Tenant")
    Conf = apps.get_model("tenants", "ConfigurationParametres")
    hopital = Tenant.objects.using(alias).filter(id=HOPITAL_PRINCIPAL_ID).first()
    if hopital is not None and not Conf.objects.using(alias).filter(tenant=hopital).exists():
        Conf.objects.using(alias).create(
            tenant=hopital, version=1, valeurs=REGLAGES_HOPITAL_PRINCIPAL, surcharges={},
            cree_par="migration", motif="Fonctionnement en place avant le catalogue de l'Axe 1")


class Migration(migrations.Migration):

    dependencies = [
        ("tenants", "0014_parametres_surcharges_et_modeles"),
    ]

    operations = [
        migrations.RunPython(charger, migrations.RunPython.noop),
    ]
