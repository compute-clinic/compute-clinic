"""Catalogue des réglages métier par établissement.

Proposition de l'Axe 1 (document « analyse des workflows », 08/12/2026) :
trois niveaux — le socle (le code), l'établissement (ce catalogue), puis le
service ou le praticien (à venir). Chaque modification crée une NOUVELLE
VERSION complète : une visite garde les règles en vigueur à son ouverture.

Valeurs par défaut : celles qui gardent le fonctionnement décidé par
l'Axe 2 (14/12/2026). Elles sont à confirmer avec le terrain ; l'Axe 1
propose par exemple 14 jours de validité pour une consultation.

Pour ajouter un réglage : une entrée ici (avec son défaut), puis sa lecture
dans le service qui l'applique. Ne jamais lire un réglage absent du catalogue.
"""

BOOLEEN, ENTIER, CHOIX = "booleen", "entier", "choix"

CATALOGUE = {
    # ---------------------------------------------------------------- parcours patient
    "parcours.ordre": dict(
        type=CHOIX, defaut="paiement_puis_parametres",
        choix=["paiement_puis_parametres", "parametres_puis_paiement"],
        domaine="Parcours patient",
        description="Hors urgence : le patient passe à la caisse avant l'infirmier (défaut), "
                    "ou l'infirmier prend les paramètres avant le paiement.",
        utilise_par=["medical"]),
    "consultation.validite_heures": dict(
        type=ENTIER, defaut=24, minimum=1, maximum=24 * 90,
        domaine="Parcours patient",
        description="Durée, en heures, pendant laquelle le paiement de la consultation donne accès "
                    "aux soins ; passé ce délai, le patient repasse à la caisse. (La réutilisation "
                    "d'une consultation payée pour une visite suivante est un autre réglage, à venir.)",
        utilise_par=["medical"]),
    "urgences.paiement": dict(
        type=CHOIX, defaut="soins_d_abord",
        choix=["soins_d_abord", "selon_gravite", "paiement_d_abord"],
        domaine="Urgences",
        description="Soins d'abord puis frais à régulariser (défaut) ; selon la gravité (seule "
                    "l'urgence grave passe avant le paiement) ; ou paiement avant tout soin.",
        utilise_par=["medical", "compta-financiere"]),
    "sortie.solde_exige": dict(
        type=BOOLEEN, defaut=False,
        domaine="Parcours patient",
        description="Refuser la sortie du patient tant qu'un frais reste dû. Par défaut, la sortie "
                    "est autorisée et le reste dû est affiché.",
        utilise_par=["medical"]),
    "garant.obligatoire": dict(
        type=BOOLEEN, defaut=False,
        domaine="Parcours patient",
        description="Exiger un garant (personne qui répond des frais) à l'admission.",
        utilise_par=["medical"]),
    # ---------------------------------------------------------------- caisse et tarifs
    "assurance.active": dict(
        type=BOOLEEN, defaut=True,
        domaine="Caisse et tarifs",
        description="Prise en charge d'une part des frais par une assurance (taux de couverture).",
        utilise_par=["compta-financiere"]),
    "remises.actives": dict(
        type=BOOLEEN, defaut=False,
        domaine="Caisse et tarifs",
        description="Autoriser des remises par catégorie de patient.",
        utilise_par=["compta-financiere"]),
    "hospitalisation.caution": dict(
        type=ENTIER, defaut=0, minimum=0,
        domaine="Caisse et tarifs",
        description="Caution demandée à l'admission en hospitalisation, en FCFA (0 : aucune).",
        utilise_par=["compta-financiere", "medical"]),
    # ---------------------------------------------------------------- pharmacie et stock
    "produits.fournis_par": dict(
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
