"""L'hôpital principal : l'établissement auquel sont rattachés les comptes historiques.

Avant, les comptes de l'hôpital Fultang n'appartenaient à aucun établissement
(« pool non assigné »), ce qui contredit la règle : tout agent est rattaché à
un établissement (BF-33, RG-PI-01). L'hôpital principal est un établissement
comme les autres, dont les bases sont celles qui existaient déjà : aucune
donnée n'est recopiée.

Son identifiant est FIXE, pour que tous les services le connaissent sans se
consulter (migration du personnel, passerelle, données de démonstration).
"""
HOPITAL_PRINCIPAL_ID = "00000000-0000-4000-8000-0000000f0174"
HOPITAL_PRINCIPAL_IDENTIFIANT = "fultang"
HOPITAL_PRINCIPAL_NOM = "Hôpital Fultang"

# Fonctionnement en place à l'hôpital principal (décisions de l'Axe 2 du 14/12/2026) :
# mêmes valeurs que les migrations 0015 et 0016. Sur une base neuve, l'hôpital
# n'existe pas encore quand ces migrations passent : la commande
# rattacher_hopital_principal pose alors ces réglages en le créant.
REGLAGES_HOPITAL_PRINCIPAL = {
    "parcours.ordre": "paiement_puis_parametres",
    "consultation.validite": 1,
    "urgences.paiement": "soins_d_abord",
    "sortie.solde_exige": False,
    "produits.fournis_par": "pharmacie",
    "assurance.active": True,
    "garant.obligatoire": "jamais",
    "soins.actes_factures": False,
}
