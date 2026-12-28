"""Catalogue des réglages métier par établissement.

Source : document de l'Axe 1 « analyse des workflows » (08/12/2026), tableau 3
(catalogue des paramètres), sections 5.1 (trois niveaux), 5.4 (vérifications de
cohérence) et 5.5 (versions). Les noms, valeurs et défauts sont les leurs.

- Défaut : valeur appliquée si l'administrateur ne la change pas ; elle reprend le
  cas le plus fréquent sur le terrain (Axe 1), pas le comportement ancien du code.
  L'hôpital principal garde son fonctionnement en place par une version explicite
  (migration 0015).
- Niveaux (section 5.1) : « etablissement » pour tous ; « service » ou « praticien »
  quand un réglage peut changer à l'intérieur d'un même établissement.
- applique=False : aucun service ne lit encore ce réglage ; l'écran l'affiche sans
  permettre de le modifier, pour ne pas laisser croire qu'il a un effet.
- Chaque modification crée une NOUVELLE VERSION complète : une visite garde les
  règles en vigueur à son ouverture.

Pour ajouter un réglage : une entrée ici (défaut, libellé, et pour un choix le
libellé de chaque valeur), puis sa lecture dans le service qui l'applique ; enfin
retirer applique=False.
"""

BOOLEEN, ENTIER, CHOIX, LISTE, TEXTE, TABLEAU, ETABLISSEMENTS = (
    "booleen", "entier", "choix", "liste", "texte", "tableau", "etablissements")

ETABLISSEMENT, SERVICE, PRATICIEN = "etablissement", "service", "praticien"

# Domaines du tableau 3, et catégorie de l'écran où chacun est présenté (section 5.3 :
# cinq catégories qui suivent les domaines).
DOMAINES = {
    1: ("Accueil et circuit du patient", "circuit"),
    2: ("Paiement, validité et tarifs", "paiement"),
    3: ("Praticiens et rendez-vous", "praticiens"),
    4: ("Examens et résultats", "circuit"),
    5: ("Urgences, maternité et hospitalisation", "urgences"),
    6: ("Chirurgie", "urgences"),
    7: ("Relations avec d'autres établissements", "cooperation"),
}

CATEGORIES = [
    {"cle": "circuit", "libelle": "Circuit du patient"},
    {"cle": "paiement", "libelle": "Paiement et tarifs"},
    {"cle": "praticiens", "libelle": "Praticiens et rendez-vous"},
    {"cle": "urgences", "libelle": "Urgences et hospitalisation"},
    {"cle": "cooperation", "libelle": "Coopération"},
]

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _r(domaine, libelle, type_, defaut, description, terrain, applique=False, niveaux=(ETABLISSEMENT,), **autres):
    return dict(domaine=domaine, libelle=libelle, type=type_, defaut=defaut, description=description,
                terrain=terrain, applique=applique, niveaux=list(niveaux), **autres)


CATALOGUE = {
    # ------------------------------------------------ 1. Accueil et circuit du patient
    "accueil.encaissement": _r(
        1, "Point d'encaissement", CHOIX, "caisse",
        "Qui encaisse : une caisse distincte après l'accueil, ou l'accueil lui-même (il a alors sa page "
        "« Encaissement » et sa caisse du jour). Les soignants n'encaissent jamais.",
        "E1, E5 / E2, E3", applique=True, choix=["caisse", "accueil"],
        libelles_choix={"caisse": "Caisse distincte", "accueil": "L'accueil encaisse"}),
    "accueil.ticket_file": _r(
        1, "Ticket numéroté avant la caisse", BOOLEEN, False,
        "À l'ouverture de la visite, l'accueil donne un ticket numéroté du jour ; la caisse sert dans "
        "l'ordre des tickets (pas en urgence).", "E3", applique=True),
    "accueil.par_service": _r(
        1, "Accueil propre au service", BOOLEEN, False,
        "Un second accueil, tenu par l'infirmière du service, reçoit le patient.", "E3",
        niveaux=(ETABLISSEMENT, SERVICE)),
    "parcours.ordre": _r(
        1, "Ordre caisse / paramètres", CHOIX, "paiement_puis_parametres",
        "Hors urgence : le patient paie avant la prise des paramètres, ou l'infirmier prend les "
        "paramètres avant le paiement.", "E1 à E4", applique=True,
        choix=["paiement_puis_parametres", "parametres_puis_paiement"],
        libelles_choix={"paiement_puis_parametres": "Paiement, puis paramètres",
                        "parametres_puis_paiement": "Paramètres, puis paiement"}),
    "parametres.regle": _r(
        1, "Prise des paramètres", CHOIX, "toujours",
        "Quand l'infirmier prend les paramètres : toujours, jamais, selon le médecin consulté, ou "
        "selon le type de consultation (systématique pour le généraliste, absente pour le spécialiste). "
        "« Jamais » : la visite va du paiement au médecin. En urgence, les paramètres sont toujours pris.",
        "E1, E4", applique=True, niveaux=(ETABLISSEMENT, PRATICIEN),
        choix=["toujours", "jamais", "selon_medecin", "par_type_consultation"],
        libelles_choix={"toujours": "Toujours", "jamais": "Jamais", "selon_medecin": "Selon le médecin",
                        "par_type_consultation": "Selon le type de consultation"}),
    "parametres.mesures": _r(
        1, "Mesures prises", LISTE, ["poids", "temperature", "tension", "glycemie"],
        "Mesures relevées à la prise des paramètres.", "E1, E7",
        choix=["poids", "temperature", "tension", "glycemie", "saturation", "taille", "frequence_cardiaque"],
        libelles_choix={"poids": "Poids", "temperature": "Température", "tension": "Tension",
                        "glycemie": "Glycémie", "saturation": "Saturation", "taille": "Taille",
                        "frequence_cardiaque": "Fréquence cardiaque"}),
    "patient.carnet": _r(
        1, "Carnet vendu à l'inscription (FCFA)", ENTIER, 0,
        "Prix du carnet ou « dossier malade » vendu à l'inscription ; 0 : pas de carnet. Il est dû à la "
        "caisse à la première visite du patient.", "E2, E7", applique=True, minimum=0, unite="FCFA"),
    # ------------------------------------------------ 2. Paiement, validité et tarifs
    "consultation.validite": _r(
        2, "Validité d'une consultation payée (jours)", ENTIER, 14,
        "Durée pendant laquelle une consultation payée permet de revoir le médecin sans repayer ; "
        "0 : chaque visite est payée.", "E2, E3 (E4) / E7, E8, E9", applique=True,
        minimum=0, maximum=365, unite="jours"),
    "consultation.portee": _r(
        2, "Portée de la validité", CHOIX, "etablissement",
        "Où la consultation payée reste valable : chez le même médecin, dans le même service, dans "
        "tout l'établissement, ou aussi dans les établissements liés (la reconnaissance par un autre "
        "établissement viendra avec la coopération ; en attendant, elle vaut dans tout l'établissement).",
        "E1, E5", applique=True,
        choix=["medecin", "service", "etablissement", "etablissements_lies"],
        libelles_choix={"medecin": "Même médecin", "service": "Même service",
                        "etablissement": "Tout l'établissement", "etablissements_lies": "Établissements liés"}),
    "consultation.orientation_payante": _r(
        2, "Orientation vers un spécialiste payante", BOOLEEN, True,
        "L'orientation vers un spécialiste exige une nouvelle consultation ; sinon la visite ouverte chez le "
        "spécialiste est couverte par le paiement de la visite d'origine.", "E1", applique=True),
    "consultation.acces_direct_specialiste": _r(
        2, "Accès direct au spécialiste", BOOLEEN, True,
        "Le patient peut consulter un spécialiste sans passer par le généraliste.", "E1, E3, E9"),
    "examens.paiement": _r(
        2, "Paiement des examens", CHOIX, "apres_prescription",
        "Les examens sont payés à l'accueil avant l'examen, ou après la prescription du médecin.", "E1 / E2",
        choix=["avant_examen", "apres_prescription"],
        libelles_choix={"avant_examen": "Avant l'examen", "apres_prescription": "Après la prescription"}),
    "examens.paiement_differe": _r(
        2, "Paiement différé des examens", BOOLEEN, False,
        "L'examen peut être fait avant d'être payé ; il reste dû à la caisse (et à la sortie si le solde "
        "est exigé).", "E2", applique=True),
    "tarifs.grilles": _r(
        2, "Grilles de prix", TABLEAU, [],
        "Un prix par catégorie de payeur (patient, assuré, convention…) et par niveau de praticien "
        "(généraliste, résident, spécialiste). Vide : une seule grille, celle des tarifs actuels.",
        "E3, E9", niveaux=(ETABLISSEMENT, PRATICIEN),
        colonnes=[
            {"cle": "payeur", "libelle": "Catégorie de payeur", "type": "choix",
             "choix": ["patient", "assure", "convention"],
             "libelles_choix": {"patient": "Patient", "assure": "Assuré", "convention": "Convention"}},
            {"cle": "praticien", "libelle": "Niveau de praticien", "type": "choix",
             "choix": ["generaliste", "resident", "specialiste"],
             "libelles_choix": {"generaliste": "Généraliste", "resident": "Résident",
                                "specialiste": "Spécialiste"}},
            {"cle": "acte", "libelle": "Acte", "type": "texte"},
            {"cle": "prix", "libelle": "Prix (FCFA)", "type": "nombre", "minimum": 0},
        ]),
    "assurance.active": _r(
        2, "Prise en charge par une assurance", BOOLEEN, False,
        "La caisse accepte le paiement par assurance et applique la part de l'assurance ; sinon ce mode de "
        "paiement est refusé.", "E3", applique=True),
    "assurance.pieces": _r(
        2, "Pièces exigées de l'assuré", TEXTE, "",
        "Documents demandés au patient assuré (carte, prise en charge…).", "E3"),
    "caisse.excedent_autorise": _r(
        2, "Encaissement supérieur au solde dû", BOOLEEN, False,
        "La caisse peut recevoir plus que le solde de la facture ; le caissier doit le confirmer et "
        "l'excédent est signalé comme trop-perçu. Sinon, l'encaissement est refusé.", "Axe 2, 2.1",
        applique=True),
    "remises.categories": _r(
        2, "Remises et exonérations", TABLEAU, [],
        "Catégories de patients et taux : personnel, ayants droit, confrères. Une exonération se fait "
        "sur décision de la direction et reste tracée.", "E7, E9",
        colonnes=[
            {"cle": "categorie", "libelle": "Catégorie", "type": "texte"},
            {"cle": "taux", "libelle": "Taux (%)", "type": "nombre", "minimum": 0, "maximum": 100},
            {"cle": "beneficiaires", "libelle": "Bénéficiaires", "type": "texte"},
        ]),
    # ------------------------------------------------ 3. Praticiens et rendez-vous
    "planning.jours_medecin": _r(
        3, "Jours de consultation", LISTE, list(JOURS),
        "Jours de consultation ; se règle surtout médecin par médecin. Un autre jour, l'accueil ne peut ni "
        "orienter un patient vers ce médecin ni lui prendre rendez-vous (sauf urgence).", "E3, E4",
        applique=True, niveaux=(ETABLISSEMENT, PRATICIEN), choix=list(JOURS),
        libelles_choix={j: j.capitalize() for j in JOURS}),
    "planning.rdv_obligatoire": _r(
        3, "Rendez-vous obligatoire", BOOLEEN, False,
        "Le médecin ne reçoit que sur rendez-vous : sans rendez-vous du jour avec lui, l'accueil ne peut pas "
        "lui orienter le patient (sauf urgence).", "E3", applique=True, niveaux=(ETABLISSEMENT, PRATICIEN)),
    "planning.disponibilite_avant_paiement": _r(
        3, "Présence du médecin vérifiée avant paiement", BOOLEEN, True,
        "La caisse vérifie que le médecin est présent avant d'encaisser.", "E3, E4"),
    "praticiens.visiteurs": _r(
        3, "Praticiens visiteurs", BOOLEEN, False,
        "Des spécialistes extérieurs consultent certains jours.", "E1, E6",
        niveaux=(ETABLISSEMENT, PRATICIEN)),
    # ------------------------------------------------ 4. Examens et résultats
    "resultats.remise_externe": _r(
        4, "Remise des résultats", CHOIX, "laboratoire_sur_recu",
        "Où le patient récupère ses résultats : au laboratoire, au laboratoire sur présentation du reçu "
        "(examen payé), ou chez le médecin (le laboratoire ne les remet pas).", "E1, E2, E3", applique=True,
        choix=["laboratoire", "laboratoire_sur_recu", "medecin"],
        libelles_choix={"laboratoire": "Au laboratoire", "laboratoire_sur_recu": "Au laboratoire, sur reçu",
                        "medecin": "Chez le médecin"}),
    "resultats.remise_hospitalise": _r(
        4, "Résultats d'un patient hospitalisé", CHOIX, "medecin_seulement",
        "Les résultats d'un patient hospitalisé ou aux urgences vont au médecin seulement, ou aussi au "
        "patient.", "U", applique=True, choix=["medecin_seulement", "patient"],
        libelles_choix={"medecin_seulement": "Au médecin seulement", "patient": "Aussi au patient"}),
    # ------------------------------------------------ 5. Urgences, maternité et hospitalisation
    "urgences.paiement": _r(
        5, "Paiement aux urgences", CHOIX, "selon_gravite",
        "Soins d'abord puis frais à régulariser ; selon la gravité (seule l'urgence grave passe avant le "
        "paiement) ; ou paiement avant tout soin (un antalgique seul en attendant).", "U, E4, E8 / E7",
        applique=True, choix=["soins_d_abord", "selon_gravite", "paiement_d_abord"],
        libelles_choix={"soins_d_abord": "Soins d'abord", "selon_gravite": "Selon la gravité",
                        "paiement_d_abord": "Paiement d'abord"}),
    "urgences.entretien_facture": _r(
        5, "Entretien facturé aux urgences", BOOLEEN, True,
        "L'entretien d'un patient admis (avec la famille s'il est inconscient) compte comme une "
        "consultation payée ; sinon la caisse ne la facture pas.", "U", applique=True),
    "urgences.duree_max": _r(
        5, "Séjour maximal aux urgences (jours)", ENTIER, 2,
        "Durée sur les lits des urgences avant le transfert en chambre.", "U", minimum=0, unite="jours"),
    "urgences.accompagnants_max": _r(
        5, "Accompagnants admis aux urgences", ENTIER, 1,
        "Nombre de personnes qui peuvent rester avec le patient.", "U", minimum=0),
    "maternite.circuit": _r(
        5, "Circuit de la maternité", CHOIX, "urgences",
        "Les accouchements et césariennes passent par les urgences, ou par un service propre.", "E4",
        choix=["urgences", "service_propre"],
        libelles_choix={"urgences": "Par les urgences", "service_propre": "Service propre"}),
    "hospitalisation.caution": _r(
        5, "Caution d'hospitalisation (FCFA)", ENTIER, 0,
        "Montant exigé à l'admission ; les journées et soins impayés y sont déduits et le reste est "
        "rendu. 0 : aucune caution.", "E9", minimum=0, unite="FCFA"),
    "hospitalisation.prix_journee": _r(
        5, "Prix de la journée d'hospitalisation", TABLEAU, [],
        "Prix par jour selon la catégorie de la chambre (type de salle) ; la caisse facture les jours "
        "d'hospitalisation. Vide, ou catégorie absente : le forfait d'hospitalisation actuel.", "E9", applique=True,
        colonnes=[
            {"cle": "categorie", "libelle": "Catégorie de chambre", "type": "texte"},
            {"cle": "prix", "libelle": "Prix par jour (FCFA)", "type": "nombre", "minimum": 0},
        ]),
    "sortie.solde_exige": _r(
        5, "Sortie bloquée tant qu'un frais reste dû", BOOLEEN, False,
        "La sortie du patient est refusée tant que le solde n'est pas réglé ; sinon elle est autorisée "
        "et le reste dû est affiché.", "E9", applique=True),
    "hospitalisation.isolement": _r(
        5, "Zone d'isolement", BOOLEEN, False,
        "Zone d'isolement pour les maladies contagieuses, avec mesures de protection.", "E8"),
    "hospitalisation.tournees": _r(
        5, "Tournées infirmières", LISTE, ["matin", "midi", "soir"],
        "Moments des tournées des infirmiers.", "U", choix=["matin", "midi", "soir", "nuit"],
        libelles_choix={"matin": "Matin", "midi": "Midi", "soir": "Soir", "nuit": "Nuit"}),
    "produits.fournis_par": _r(
        5, "Fourniture des médicaments et du matériel", CHOIX, "famille",
        "La famille achète les produits sur ordonnance, ou la pharmacie de l'établissement les fournit.",
        "U, E6", applique=True, choix=["famille", "pharmacie", "les_deux"],
        libelles_choix={"famille": "La famille (ordonnance à acheter)",
                        "pharmacie": "La pharmacie de l'établissement", "les_deux": "Les deux"}),
    "garant.obligatoire": _r(
        5, "Garant obligatoire", CHOIX, "urgences",
        "Une personne, pas forcément de la famille, paie et répond pour le patient ; ses coordonnées "
        "sont notées.", "U, E4, E7", choix=["jamais", "urgences", "toujours"],
        libelles_choix={"jamais": "Jamais", "urgences": "Aux urgences", "toujours": "Toujours"}),
    "soins.actes_factures": _r(
        5, "Actes infirmiers facturés à l'unité", BOOLEEN, True,
        "Pansements et autres actes infirmiers payés à l'unité, au prix de la prestation du même nom (ou « SOIN »).",
        "E7", applique=True),
    # ------------------------------------------------ 6. Chirurgie
    "chirurgie.liste_materiel": _r(
        6, "Liste du matériel avant l'opération", BOOLEEN, True,
        "Une liste du matériel à acheter est remise avant l'opération.", "E6"),
    "chirurgie.forfait_bloc": _r(
        6, "Forfait du bloc (FCFA)", ENTIER, 0,
        "Montant du bloc opératoire ; 0 : selon la grille des tarifs.", "E6", minimum=0, unite="FCFA"),
    # ------------------------------------------------ 7. Relations avec d'autres établissements
    "cooperation.etablissements_lies": _r(
        7, "Établissements liés", ETABLISSEMENTS, [],
        "Établissements dont la consultation et le dossier sont reconnus. Le lien ne vaut que s'il est "
        "déclaré des deux côtés.", "E5"),
    "transfert.consultation_offerte": _r(
        7, "Consultation offerte au patient transféré", BOOLEEN, True,
        "Un patient transféré officiellement ne repaie pas la consultation.", "E6"),
    "resultats.externes_acceptes": _r(
        7, "Résultats extérieurs acceptés", BOOLEEN, True,
        "Les résultats d'un autre établissement sont versés au dossier.", "E6"),
}

# Anciennes clés (avant le catalogue complet) et leur conversion.
ANCIENNES_CLES = {
    "consultation.validite_heures": ("consultation.validite", lambda h: max(1, -(-int(h) // 24))),
}

# Réglages demandés à la création d'un établissement (section 5.3, étape « Fonctionnement »),
# après le choix du modèle d'établissement.
CREATION = ["accueil.encaissement", "parcours.ordre", "consultation.validite", "urgences.paiement",
            "assurance.active"]


def _copie(valeur):
    return list(valeur) if isinstance(valeur, list) else valeur


def valeurs_par_defaut():
    return {cle: _copie(d["defaut"]) for cle, d in CATALOGUE.items()}


def convertir_anciennes(valeurs):
    """Valeurs d'une ancienne version, traduites vers les clés du catalogue actuel."""
    resultat = dict(valeurs or {})
    for ancienne, (nouvelle, conversion) in ANCIENNES_CLES.items():
        if ancienne in resultat:
            valeur = resultat.pop(ancienne)
            resultat.setdefault(nouvelle, conversion(valeur))
    return resultat


def _nombre(valeur, nom, minimum=None, maximum=None):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f"{nom} attend un nombre.")
    if minimum is not None and valeur < minimum:
        raise ValueError(f"{nom} doit valoir au moins {minimum}.")
    if maximum is not None and valeur > maximum:
        raise ValueError(f"{nom} doit valoir au plus {maximum}.")
    return valeur


def valider(cle, valeur, *, exiger_applique=True):
    """Renvoie la valeur validée, ou lève ValueError avec un message en français."""
    if cle not in CATALOGUE:
        raise ValueError(f"Réglage inconnu : {cle}.")
    d = CATALOGUE[cle]
    nom = f"« {d['libelle']} »"
    if exiger_applique and not d.get("applique", True):
        raise ValueError(f"{nom} n'est pas encore pris en compte par l'application : il ne peut pas encore "
                         "être modifié.")
    t = d["type"]
    if t == BOOLEEN:
        if not isinstance(valeur, bool):
            raise ValueError(f"{nom} attend oui ou non.")
        return valeur
    if t == ENTIER:
        if isinstance(valeur, float) and valeur.is_integer():
            valeur = int(valeur)
        if isinstance(valeur, bool) or not isinstance(valeur, int):
            raise ValueError(f"{nom} attend un nombre entier.")
        return _nombre(valeur, nom, d.get("minimum"), d.get("maximum"))
    if t == CHOIX:
        if valeur not in d["choix"]:
            raise ValueError(f"{nom} doit valoir : {', '.join(d['choix'])}.")
        return valeur
    if t == LISTE:
        if not isinstance(valeur, list) or any(v not in d["choix"] for v in valeur):
            raise ValueError(f"{nom} attend une liste parmi : {', '.join(d['choix'])}.")
        return [c for c in d["choix"] if c in valeur]  # ordre du catalogue, sans doublon
    if t == TEXTE:
        if not isinstance(valeur, str) or len(valeur) > 500:
            raise ValueError(f"{nom} attend un texte de 500 caractères au plus.")
        return valeur.strip()
    if t == ETABLISSEMENTS:
        if not isinstance(valeur, list) or any(not isinstance(v, str) or not v for v in valeur):
            raise ValueError(f"{nom} attend une liste d'identifiants d'établissements.")
        return sorted(set(valeur))
    if t == TABLEAU:
        if not isinstance(valeur, list) or len(valeur) > 200:
            raise ValueError(f"{nom} attend une liste de lignes (200 au plus).")
        lignes = []
        for i, ligne in enumerate(valeur, start=1):
            if not isinstance(ligne, dict):
                raise ValueError(f"{nom}, ligne {i} : ligne invalide.")
            propre = {}
            for col in d["colonnes"]:
                v = ligne.get(col["cle"])
                lib = f"{nom}, ligne {i}, « {col['libelle']} »"
                if col["type"] == "nombre":
                    propre[col["cle"]] = _nombre(v, lib, col.get("minimum"), col.get("maximum"))
                elif col["type"] == "choix":
                    if v not in col["choix"]:
                        raise ValueError(f"{lib} doit valoir : {', '.join(col['choix'])}.")
                    propre[col["cle"]] = v
                else:
                    if not isinstance(v, str) or not v.strip():
                        raise ValueError(f"{lib} est obligatoire.")
                    propre[col["cle"]] = v.strip()[:200]
            lignes.append(propre)
        return lignes
    raise ValueError(f"{nom} : type inconnu.")


def verifier_coherence(valeurs, services_actifs, reciproques=None):
    """Vérifications de la section 5.4 : renvoie la liste des incohérences (vide si tout va bien).

    services_actifs : codes des services fonctionnels activés pour l'établissement.
    reciproques : identifiants des établissements qui déclarent aussi le lien en retour.
    """
    erreurs = []
    lignes_grilles = valeurs.get("tarifs.grilles") or []
    if any(l.get("payeur") == "assure" for l in lignes_grilles) and not valeurs.get("assurance.active"):
        erreurs.append("Une grille de prix « assuré » exige que la prise en charge par une assurance soit "
                       "activée.")
    if valeurs.get("produits.fournis_par") in ("pharmacie", "les_deux") and "PHARMACIE" not in services_actifs:
        erreurs.append("La fourniture des produits par la pharmacie exige le service Pharmacie, désactivé "
                       "pour cet établissement.")
    if valeurs.get("parametres.regle") != "jamais" and "SOINS_INFIRMIERS" not in services_actifs:
        erreurs.append("La prise des paramètres exige le service Soins infirmiers, désactivé pour cet "
                       "établissement : choisissez « Jamais » ou activez le service.")
    if (valeurs.get("parcours.ordre") == "paiement_puis_parametres"
            and valeurs.get("accueil.encaissement") != "accueil" and "CAISSE" not in services_actifs):
        erreurs.append("Le paiement avant les paramètres exige un point d'encaissement : activez le service "
                       "Caisse, ou laissez l'accueil encaisser.")
    if valeurs.get("consultation.portee") == "etablissements_lies":
        lies = set(valeurs.get("cooperation.etablissements_lies") or [])
        if not lies or not (lies & set(reciproques or [])):
            erreurs.append("Une validité étendue aux établissements liés exige au moins un établissement lié "
                           "qui déclare aussi le lien de son côté.")
    # Section 5.4 : « une règle d'urgence SELON_GRAVITE exige un niveau de gravité saisi à
    # l'admission » — l'admission aux urgences demande toujours la gravité (Visite.urgence_grave).
    return erreurs


def catalogue_public():
    """Catalogue pour les écrans (libellés, types, choix, défauts, niveaux, catégorie)."""
    resultat = []
    for cle, d in CATALOGUE.items():
        domaine, categorie = DOMAINES[d["domaine"]]
        resultat.append({"cle": cle, **d, "domaine_libelle": domaine, "categorie": categorie})
    return resultat
