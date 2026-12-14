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
