"""Catalogue des réglages métier par établissement.

Proposition de l'Axe 1 (document « analyse des workflows », 08/12/2026) :
trois niveaux — le socle (le code), l'établissement (ce catalogue), puis le
service ou le praticien (à venir). Chaque modification crée une NOUVELLE
VERSION complète : une visite garde les règles en vigueur à son ouverture.

Valeurs par défaut : celles qui gardent le fonctionnement décidé par
l'Axe 2 (14/12/2026). Elles sont à confirmer avec le terrain ; l'Axe 1
propose par exemple 14 jours de validité pour une consultation.

Pour ajouter un réglage : une entrée ici (avec son défaut, son libellé et, pour
un choix, le libellé de chaque valeur, affichés par l'écran des réglages), puis
sa lecture dans le service qui l'applique. Tant qu'aucun service ne le lit,
le marquer applique=False : l'écran l'affiche sans permettre de le modifier. Ne jamais lire un réglage absent du catalogue.
"""

BOOLEEN, ENTIER, CHOIX = "booleen", "entier", "choix"

CATALOGUE = {
    # ---------------------------------------------------------------- parcours patient
    "parcours.ordre": dict(
        libelle="Ordre du parcours",
        libelles_choix={"paiement_puis_parametres": "Caisse, puis infirmier", "parametres_puis_paiement": "Infirmier, puis caisse"},
        type=CHOIX, defaut="paiement_puis_parametres",
        choix=["paiement_puis_parametres", "parametres_puis_paiement"],
        domaine="Parcours patient",
        description="Hors urgence : le patient passe à la caisse avant l'infirmier (défaut), "
                    "ou l'infirmier prend les paramètres avant le paiement.",
        utilise_par=["medical"]),
    "consultation.validite_heures": dict(
        libelle="Validité d'une consultation payée (heures)",
        type=ENTIER, defaut=24, minimum=1, maximum=24 * 90,
        domaine="Parcours patient",
        description="Durée, en heures, pendant laquelle le paiement de la consultation donne accès "
                    "aux soins ; passé ce délai, le patient repasse à la caisse. (La réutilisation "
                    "d'une consultation payée pour une visite suivante est un autre réglage, à venir.)",
        utilise_par=["medical"]),
    "urgences.paiement": dict(
        libelle="Paiement aux urgences",
        libelles_choix={"soins_d_abord": "Soins d'abord, paiement ensuite", "selon_gravite": "Selon la gravité", "paiement_d_abord": "Paiement avant tout soin"},
        type=CHOIX, defaut="soins_d_abord",
        choix=["soins_d_abord", "selon_gravite", "paiement_d_abord"],
        domaine="Urgences",
        description="Soins d'abord puis frais à régulariser (défaut) ; selon la gravité (seule "
                    "l'urgence grave passe avant le paiement) ; ou paiement avant tout soin.",
        utilise_par=["medical", "compta-financiere"]),
    "sortie.solde_exige": dict(
        libelle="Sortie refusée tant qu'un frais reste dû",
        type=BOOLEEN, defaut=False,
        domaine="Parcours patient",
        description="Refuser la sortie du patient tant qu'un frais reste dû. Par défaut, la sortie "
                    "est autorisée et le reste dû est affiché.",
        utilise_par=["medical"]),
    "garant.obligatoire": dict(
        applique=False,
        libelle="Garant obligatoire à l'admission",
        type=BOOLEEN, defaut=False,
        domaine="Parcours patient",
        description="Exiger un garant (personne qui répond des frais) à l'admission.",
        utilise_par=["medical"]),
    # ---------------------------------------------------------------- caisse et tarifs
    "assurance.active": dict(
        applique=False,
        libelle="Prise en charge par une assurance",
        type=BOOLEEN, defaut=True,
        domaine="Caisse et tarifs",
        description="Prise en charge d'une part des frais par une assurance (taux de couverture).",
        utilise_par=["compta-financiere"]),
    "remises.actives": dict(
        applique=False,
        libelle="Remises par catégorie de patient",
        type=BOOLEEN, defaut=False,
        domaine="Caisse et tarifs",
        description="Autoriser des remises par catégorie de patient.",
        utilise_par=["compta-financiere"]),
    "hospitalisation.caution": dict(
        applique=False,
        libelle="Caution d'hospitalisation (FCFA)",
        type=ENTIER, defaut=0, minimum=0,
        domaine="Caisse et tarifs",
        description="Caution demandée à l'admission en hospitalisation, en FCFA (0 : aucune).",
        utilise_par=["compta-financiere", "medical"]),
    # ---------------------------------------------------------------- pharmacie et stock
    "produits.fournis_par": dict(
        libelle="Fourniture des médicaments et du matériel",
        libelles_choix={"pharmacie": "La pharmacie de l'établissement", "famille": "La famille du patient", "les_deux": "Les deux"},
        type=CHOIX, defaut="pharmacie",
        choix=["pharmacie", "famille", "les_deux"],
        domaine="Pharmacie et stock",
        description="Qui fournit les médicaments et le matériel prescrits : la pharmacie de "
                    "l'établissement (défaut), la famille, ou les deux.",
        utilise_par=["medical", "compta-matiere"]),
}


def valeurs_par_defaut():
    return {cle: d["defaut"] for cle, d in CATALOGUE.items()}


def valider(cle, valeur):
    """Renvoie la valeur validée, ou lève ValueError avec un message en français."""
    if cle not in CATALOGUE:
        raise ValueError(f"Réglage inconnu : {cle}.")
    d = CATALOGUE[cle]
    if not d.get("applique", True):
        raise ValueError(f"« {d['libelle']} » n'est pas encore pris en compte par l'application : "
                         "il ne peut pas encore être modifié.")
    if d["type"] == BOOLEEN:
        if not isinstance(valeur, bool):
            raise ValueError(f"{cle} attend vrai ou faux.")
        return valeur
    if d["type"] == ENTIER:
        if isinstance(valeur, bool) or not isinstance(valeur, int):
            raise ValueError(f"{cle} attend un nombre entier.")
        if "minimum" in d and valeur < d["minimum"]:
            raise ValueError(f"{cle} doit valoir au moins {d['minimum']}.")
        if "maximum" in d and valeur > d["maximum"]:
            raise ValueError(f"{cle} doit valoir au plus {d['maximum']}.")
        return valeur
    if valeur not in d["choix"]:
        raise ValueError(f"{cle} doit valoir : {', '.join(d['choix'])}.")
    return valeur
