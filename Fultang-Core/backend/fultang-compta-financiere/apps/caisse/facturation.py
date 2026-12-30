"""
Facturation du patient, règlements, avoirs et clôture de caisse.
Feuille de route compta financière, package 2 :

  2.1  encaisser() : reçu numéroté et écriture automatique (trésorerie / clients) ;
       annuler_recu() : un reçu validé ne se modifie pas, il s'annule avec un motif.
  2.2  facturer() : écriture clients / produits ; chaque règlement met le solde à jour.
  2.3  creer_avoir() : écriture inverse de la facture, au journal des ventes.
  2.4  cloturer_caisse() : écart justifié et comptabilisé, journée verrouillée.

Toutes ces opérations passent par le moteur d'écritures (package 1), dans UNE
transaction : si une règle refuse, ni pièce, ni écriture, ni numéro n'est enregistré.
"""
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.utils import timezone

from config.tenant_routing.transactions import atomic_etablissement

LONGUEUR_MIN_MOTIF = 5


class OperationRefusee(ValidationError):
    """Une règle de caisse refuse l'opération ; `code` permet à l'écran de réagir."""

    def __init__(self, message, code='OPERATION_REFUSEE'):
        super().__init__(message, code=code)
        self.code_metier = code


# ─────────────────────────────────────────────────────────────────────
#  Contrôles communs
# ─────────────────────────────────────────────────────────────────────

def en_francs(valeur, nom='montant', zero_permis=False):
    """Montant en FCFA : un nombre entier de francs, positif."""
    try:
        m = Decimal(str(valeur))
        entier = m.to_integral_value()
    except (InvalidOperation, ValueError, TypeError):
        raise OperationRefusee(f"Le {nom} est obligatoire et doit être un nombre.", 'MONTANT_INVALIDE')
    if not m.is_finite() or m != entier:
        raise OperationRefusee(f"Le {nom} doit être un nombre entier de francs CFA.", 'MONTANT_INVALIDE')
    if m < 0 or (m == 0 and not zero_permis):
        raise OperationRefusee(f"Le {nom} doit être supérieur à zéro.", 'MONTANT_INVALIDE')
    if m >= Decimal('1e13'):
        raise OperationRefusee(f"Le {nom} est trop élevé.", 'MONTANT_INVALIDE')
    return entier


def motif_obligatoire(motif, objet):
    motif = str(motif or '').strip()
    if len(motif) < LONGUEUR_MIN_MOTIF:
        raise OperationRefusee(f"Le motif {objet} est obligatoire ({LONGUEUR_MIN_MOTIF} caractères au moins).",
                               'MOTIF_REQUIS')
    return motif[:300]


def fcfa(montant):
    return f"{int(montant):,} FCFA".replace(',', ' ')


def attribuer_numero(type_piece, exercice):
    """Numéro suivant de la série (type, exercice). À appeler DANS la transaction de la
    pièce : la série reste verrouillée jusqu'à la fin, ni trou ni doublon."""
    from apps.caisse.models import SequencePieceCaisse
    serie, _ = SequencePieceCaisse.objects.select_for_update().get_or_create(
        type_piece=type_piece, exercice=exercice)
    serie.dernier_numero += 1
    serie.save(update_fields=['dernier_numero'])
    return f"{type_piece}-{exercice.annee}-{serie.dernier_numero:06d}"


def exercice_du_jour():
    from apps.comptabilite import moteur
    return moteur.exercice_pour(timezone.localdate())


def date_comptable(jour):
    """`jour`, ou aujourd'hui si son exercice n'est plus ouvert : une vieille caisse se clôture toujours."""
    from apps.comptabilite.models import ExerciceComptable
    ouvert = jour is not None and ExerciceComptable.objects.filter(statut='ouvert', date_debut__lte=jour, date_fin__gte=jour).exists()
    return jour if ouvert else timezone.localdate()


def caisse_pour_operation(verrouiller=True):
    """Caisse ouverte du jour. Sans elle, aucune opération : c'est le verrou de la clôture (2.4)."""
    from apps.caisse.models import CaisseJournaliere
    ouverte = CaisseJournaliere.get_ouverte()
    if ouverte and verrouiller:  # une clôture simultanée attend la fin de l'opération, ou l'inverse
        ouverte = CaisseJournaliere.objects.select_for_update().filter(pk=ouverte.pk, statut='ouverte').first()
    if not ouverte:
        raise OperationRefusee("Aucune caisse ouverte actuellement : ouvrez la caisse journalière avant cette opération.",
                               'CAISSE_FERMEE')
    if ouverte.est_perimee():
        raise OperationRefusee(
            f"La caisse ouverte le {ouverte.date:%d/%m/%Y} n'a pas été clôturée. "
            "Clôturez-la (comptage et rapport), puis ouvrez la caisse du jour.", 'CAISSE_NON_CLOTUREE')
    return ouverte


def verifier_disponible(caisse, montant):
    """On ne sort pas de la caisse plus d'argent qu'elle n'en contient."""
    disponible = caisse.recalculer_solde_theorique()
    if montant > disponible:
        raise OperationRefusee(
            f"La caisse ne contient que {fcfa(disponible)} : une sortie de {fcfa(montant)} est impossible.",
            'CAISSE_INSUFFISANTE')


# ─────────────────────────────────────────────────────────────────────
#  2.2 — Facture
# ─────────────────────────────────────────────────────────────────────

def _verifier_actes_libres(patient_id, prestations, a_renouveler=None):
    """Un acte n'est facturé qu'une fois (sauf si sa facture a été annulée par avoir).

    `a_renouveler` : {consultation: date d'expiration de son paiement}, d'après le suivi médical.
    Elle se facture à nouveau si sa facture la plus récente est soldée et si rien n'a été
    encaissé depuis l'expiration ; relu ici, sous le verrou, contre deux caissiers simultanés.
    """
    from apps.caisse.models import FacturePatient, Quittance
    demandes = set(prestations)
    if not demandes:
        return
    from apps.integration.medical_client import paye_depuis
    a_renouveler = {a for a, expire_le in (a_renouveler or {}).items() if not paye_depuis(patient_id, a, expire_le)}
    vus = set()
    for facture in FacturePatient.objects.filter(patient_id=patient_id).order_by('-date_creation', '-id'):
        actes = demandes & set(facture.prestations) - vus
        vus |= actes
        if facture.solde <= 0:
            actes -= a_renouveler
        if actes and not facture.est_annulee:
            raise OperationRefusee(f"Un des actes choisis est déjà sur la facture {facture.numero}.",
                                   'ACTE_DEJA_FACTURE')
    for q in Quittance.objects.filter(patient_id=patient_id, est_validee=True, est_annulee=False, facture=None):
        if (demandes - a_renouveler) & {str(p) for p in q.prestations or []}:
            raise OperationRefusee(f"Un des actes choisis est déjà réglé par le reçu {q.reference}.",
                                   'ACTE_DEJA_REGLE')


# Renseignements facultatifs de la facture, saisis à la caisse : champ → longueur maximale.
RENSEIGNEMENTS = {'service': 100, 'prescripteur': 200, 'payeur': 200, 'payeur_telephone': 30,
                  'assureur': 200, 'numero_police': 100, 'observations': 1000}


def _renseignements(donnees, jour):
    propres = {}
    for champ, longueur in RENSEIGNEMENTS.items():
        valeur = str(donnees.get(champ) or '').strip()
        if len(valeur) > longueur:
            raise OperationRefusee(f"« {champ.replace('_', ' ')} » est trop long ({longueur} caractères au plus).",
                                   'CHAMP_TROP_LONG')
        propres[champ] = valeur
    echeance = str(donnees.get('date_echeance') or '').strip()
    propres['date_echeance'] = None
    if echeance:
        try:
            propres['date_echeance'] = date.fromisoformat(echeance[:10])
        except ValueError:
            raise OperationRefusee("La date d'échéance est invalide.", 'ECHEANCE_INVALIDE')
        if propres['date_echeance'] < jour:
            raise OperationRefusee("L'échéance ne peut pas être avant la date de la facture.", 'ECHEANCE_INVALIDE')
    return propres


def _montant_ligne(ligne, libelle):
    """(quantité, prix unitaire, montant) ; sans prix unitaire, `montant` vaut pour une unité."""
    if ligne.get('prix_unitaire') in (None, ''):
        montant = en_francs(ligne.get('montant'), f"montant de « {libelle} »")
        return 1, montant, montant
    prix = en_francs(ligne['prix_unitaire'], f"prix de « {libelle} »")
    quantite = ligne.get('quantite', 1)
    if isinstance(quantite, bool) or not str(quantite).isdecimal() or not 1 <= int(quantite) <= 10000:
        raise OperationRefusee(f"La quantité de « {libelle} » doit être un nombre entier entre 1 et 10 000.",
                               'QUANTITE_INVALIDE')
    return int(quantite), prix, en_francs(prix * int(quantite), f"montant de « {libelle} »")


def facturer(*, patient_id, lignes, patient_nom='', visite_id='', motif='', par_nom='', renseignements=None,
             a_renouveler=None):
    """Crée la facture et son écriture : débit clients, crédit produits (journal des ventes).

    Une ligne : libelle, type_recette, et soit quantite + prix_unitaire, soit montant.
    `renseignements` : voir RENSEIGNEMENTS, et date_echeance.
    `a_renouveler` : voir _verifier_actes_libres.
    """
    from apps.caisse.models import FacturePatient
    from apps.comptabilite import moteur, parametrage
    from apps.comptabilite.models import CompteComptable

    patient_id = str(patient_id or '').strip()
    if not patient_id:
        raise OperationRefusee("Le patient est obligatoire.", 'PATIENT_REQUIS')
    if not lignes:
        raise OperationRefusee("La facture doit contenir au moins un acte.", 'ACTE_REQUIS')
    propres, par_compte = [], {}
    for ligne in lignes:
        libelle = str(ligne.get('libelle') or '').strip()
        if not libelle:
            raise OperationRefusee("Chaque acte facturé doit avoir un libellé.", 'ACTE_REQUIS')
        type_recette = ligne.get('type_recette') or 'autre'
        if type_recette not in parametrage.TYPES_RECETTE:
            type_recette = 'autre'
        quantite, prix, montant = _montant_ligne(ligne, libelle)
        propres.append({'prestation': str(ligne.get('prestation') or ''), 'libelle': libelle[:300],
                        'type_recette': type_recette, 'quantite': quantite, 'prix_unitaire': int(prix),
                        'montant': int(montant)})
        compte = parametrage.compte_produit(type_recette)
        par_compte[compte.id] = par_compte.get(compte.id, 0) + int(montant)
    prestations = [l['prestation'] for l in propres if l['prestation']]
    if len(prestations) != len(set(prestations)):
        raise OperationRefusee("Le même acte figure deux fois sur la facture.", 'ACTE_DEJA_FACTURE')

    total = Decimal(sum(par_compte.values()))
    motif = (str(motif or '').strip() or ' ; '.join(l['libelle'] for l in propres))[:300]
    jour = timezone.localdate()
    renseignements = _renseignements(renseignements or {}, jour)
    with atomic_etablissement():
        exercice = exercice_du_jour()
        # Le numéro d'abord : la série verrouillée fait attendre une facturation simultanée
        # du même acte, qui est alors refusée juste après.
        numero = attribuer_numero('FAC', exercice)
        _verifier_actes_libres(patient_id, prestations, a_renouveler)
        facture = FacturePatient.objects.create(
            numero=numero, exercice=exercice, date_facture=jour, patient_id=patient_id,
            patient_nom=str(patient_nom or '')[:200], visite_id=str(visite_id or '')[:36], motif=motif,
            lignes=propres, montant_total=total, solde=total, cree_par_nom=par_nom or '',
            ventilation={str(pk): m for pk, m in par_compte.items()}, **renseignements,
        )
        comptes = CompteComptable.objects.in_bulk(par_compte)
        moteur.enregistrer_ecriture(
            journal=parametrage.journal('ventes'), date_ecriture=jour, exercice=exercice,
            libelle=f"Facture {numero} — {facture.patient_nom or motif}",
            piece_justificative=numero, facture_patient_id=facture.id, created_by_nom=par_nom,
            lignes=[moteur.debit(parametrage.compte('clients'), total, f"Facture {numero}")]
                   + [moteur.credit(comptes[pk], m, f"Prestations — {numero}") for pk, m in par_compte.items()],
        )
    return facture


# ─────────────────────────────────────────────────────────────────────
#  2.1 / 2.2 — Règlement et reçu
# ─────────────────────────────────────────────────────────────────────

def poser_recu(quittance, caisse, par_nom=''):
    """Validation d'un reçu : numéro de la série REC, caisse et auteur (2.1)."""
    if not quittance.numero_recu:
        # L'exercice du jour où l'argent entre : une quittance préparée en décembre et validée
        # en janvier appartient au nouvel exercice.
        exercice = exercice_du_jour()
        quittance.exercice = exercice
        quittance.numero_recu = attribuer_numero('REC', exercice)
    quittance.caisse = caisse
    quittance.date_validation = timezone.now()
    quittance.valide_par_nom = par_nom or ''


def _type_recette(facture):
    types = {l.get('type_recette') or 'autre' for l in facture.lignes}
    return types.pop() if len(types) == 1 else 'autre'


def encaisser(facture, *, montant, mode_paiement='especes', payeur='', taux_couverture=None,
              assurance_id=None, compte_tiers=None, caissier_id=None, caissier_uuid=None, par_nom='',
              details=None):
    """
    Règlement d'une facture, en une fois. Renvoie la quittance validée (le reçu).

    Assurance : `montant` est la somme prise en charge à `taux_couverture` % ; seule la part
    de l'assureur est réglée, la part du patient reste due sur la facture.
    `details(quittance)` enregistre le chèque, le mobile money… dans la même transaction.
    """
    from apps.caisse.models import FacturePatient, Quittance
    from apps.comptabilite import moteur, parametrage

    if mode_paiement not in dict(Quittance.MODE_PAIEMENT_CHOICES):
        raise OperationRefusee("Mode de paiement inconnu.", 'MODE_INVALIDE')
    montant = en_francs(montant, 'montant reçu')
    taux = None
    if mode_paiement == 'assurance' and taux_couverture not in (None, ''):
        taux = taux_valide(taux_couverture)
        montant = (montant * taux / 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
        if montant <= 0:
            raise OperationRefusee("La part de l'assurance est nulle.", 'MONTANT_INVALIDE')

    with atomic_etablissement():
        caisse = caisse_pour_operation()
        facture = FacturePatient.objects.select_for_update().get(pk=facture.pk)
        if facture.solde <= 0:
            raise OperationRefusee(f"La facture {facture.numero} est soldée : elle ne peut plus recevoir de règlement.",
                                   'FACTURE_SOLDEE')
        if montant > facture.solde:
            raise OperationRefusee(
                f"Le montant reçu ({fcfa(montant)}) dépasse le solde dû ({fcfa(facture.solde)}).", 'EXCEDENT_REFUSE')
        if montant < facture.solde and mode_paiement != 'assurance':
            raise OperationRefusee(
                f"Aucun versement partiel : le patient doit régler les {fcfa(facture.solde)} dus en une fois.",
                'PAIEMENT_PARTIEL_REFUSE')

        exercice = exercice_du_jour()
        journal = parametrage.journal(parametrage.JOURNAL_PAR_MODE_QUITTANCE[mode_paiement])
        quittance = Quittance(
            montant=montant, motif=facture.motif, type_recette=_type_recette(facture), mode_paiement=mode_paiement,
            est_validee=True, facture=facture, patient_id=facture.patient_id, visite_id=facture.visite_id or None,
            payeur=(str(payeur or '').strip() or facture.payeur or facture.patient_nom)[:200],
            exercice=exercice, journal=journal,
            caissier_id=caissier_id, caissier_uuid=caissier_uuid, compte_tiers=compte_tiers,
        )
        if mode_paiement == 'assurance':
            quittance.est_assure, quittance.taux_couverture = True, taux
            quittance.assurance_id = assurance_id
            quittance.montant_assurance, quittance.montant_patient = montant, Decimal('0')
        poser_recu(quittance, caisse, par_nom)
        quittance.save()
        if details:
            details(quittance)

        role = parametrage.TRESORERIE_PAR_MODE_QUITTANCE[mode_paiement]
        compte_debit = compte_tiers if (mode_paiement == 'assurance' and compte_tiers) else parametrage.compte(role)
        moteur.enregistrer_ecriture(
            journal=journal, date_ecriture=timezone.localdate(), exercice=exercice,
            libelle=f"Reçu {quittance.numero_recu} — règlement facture {facture.numero}",
            piece_justificative=quittance.numero_recu, quittance_id=quittance.id, facture_patient_id=facture.id,
            created_by_nom=par_nom,
            lignes=[moteur.debit(compte_debit, montant, f"Encaissement {quittance.numero_recu}"),
                    moteur.credit(parametrage.compte('clients'), montant, f"Règlement facture {facture.numero}")],
        )
        quittance.est_comptabilisee = True
        quittance.save(update_fields=['est_comptabilisee'])
        facture.recalculer()
        _signaler_actes_payes(facture)
        actualiser_solde(caisse)
    quittance.refresh_from_db()
    return quittance


def taux_valide(valeur):
    try:
        taux = Decimal(str(valeur))
        if taux.is_finite() and 0 <= taux <= 100:
            return taux
    except (InvalidOperation, ValueError, TypeError):
        pass
    raise OperationRefusee("Le taux de couverture doit être compris entre 0 et 100 %.", 'TAUX_INVALIDE')


def actualiser_solde(caisse):
    caisse.solde_theorique = caisse.recalculer_solde_theorique()
    caisse.save(update_fields=['solde_theorique'])


def _signaler_actes_payes(facture):
    """Facture soldée par de l'argent : son dernier reçu porte la liste des actes, et le suivi
    médical est prévenu (la visite, le laboratoire et la pharmacie travaillent dessus)."""
    from apps.integration.relais import enfiler_paiements
    if facture.solde > 0 or facture.est_annulee or not facture.prestations:
        return
    dernier = facture.reglements_valides().order_by('-date_creation', '-id').first()
    if dernier is None:
        return
    dernier.prestations = facture.prestations
    visites = [p.partition('-')[2] for p in facture.prestations if p.startswith('visite-')]
    if visites:
        dernier.visite_id, dernier.couvre_consultation = visites[0], True
    dernier.save(update_fields=['prestations', 'visite_id', 'couvre_consultation', 'date_modification'])
    enfiler_paiements(dernier)


def annuler_recu(quittance, *, motif, par_nom=''):
    """
    Annule un reçu validé : le numéro est gardé avec la mention « annulé », l'écriture est
    contre-passée, la facture redevient due. Un reçu en espèces d'une caisse déjà clôturée
    est rendu par la caisse du jour : la caisse clôturée ne bouge plus.
    """
    from apps.caisse.models import CaisseJournaliere, FacturePatient, MessageSortant, Quittance
    from apps.comptabilite import moteur
    from apps.comptabilite.models import EcritureComptable

    motif = motif_obligatoire(motif, "de l'annulation")
    with atomic_etablissement():
        # Même ordre de verrouillage que encaisser() : caisse, facture, reçu.
        especes = quittance.mode_paiement == 'especes'
        caisse = caisse_pour_operation() if especes else None
        facture = (FacturePatient.objects.select_for_update().get(pk=quittance.facture_id)
                   if quittance.facture_id else None)
        quittance = Quittance.objects.select_for_update().get(pk=quittance.pk)
        if not quittance.est_validee:
            raise OperationRefusee("Ce reçu n'est pas validé : il se corrige ou se supprime directement.", 'NON_VALIDE')
        if quittance.est_annulee:
            raise OperationRefusee(f"Le reçu {quittance.reference} est déjà annulé.", 'DEJA_ANNULE')

        meme_caisse = True
        if especes:
            meme_caisse = caisse.quittances_du_jour().filter(pk=quittance.pk).exists()
            verifier_disponible(caisse, quittance.montant)
        elif quittance.caisse_id:
            meme_caisse = CaisseJournaliere.objects.filter(pk=quittance.caisse_id, statut='ouverte').exists()
        else:  # ancien reçu, sans caisse enregistrée
            meme_caisse = timezone.localdate(quittance.date_creation) == timezone.localdate()

        ecriture = (EcritureComptable.objects
                    .filter(quittance_id=quittance.id, statut='validee', contre_passation_de=None,
                            contre_passation__isnull=True)
                    .first())
        if ecriture:
            moteur.contre_passer(ecriture, motif=motif, par_nom=par_nom, depuis_operation=True,
                                 date_ecriture=None if meme_caisse else timezone.localdate())
        quittance.refresh_from_db()
        quittance.est_annulee = True
        quittance.motif_annulation = motif
        quittance.annulee_par = par_nom or ''
        quittance.date_annulation = timezone.now()
        quittance.caisse_annulation = caisse
        quittance.save()
        # Paiement pas encore annoncé au suivi médical : il ne doit plus partir.
        MessageSortant.objects.filter(
            cle_idempotence__endswith=f':{quittance.id}', statut=MessageSortant.EN_ATTENTE,
        ).update(statut=MessageSortant.ABANDONNE, derniere_erreur='Reçu annulé avant envoi')
        if facture:
            facture.recalculer()
        if caisse:
            actualiser_solde(caisse)
    return quittance


# ─────────────────────────────────────────────────────────────────────
#  2.3 — Avoir
# ─────────────────────────────────────────────────────────────────────

def _repartir(montant, facture):
    """Répartit l'avoir sur les comptes de produits de la facture, au prorata de ce qui
    n'a pas encore été repris ; la somme des parts est exactement le montant."""
    restes = {pk: int(m) for pk, m in facture.ventilation.items()}
    for avoir in facture.avoirs.all():
        for pk, m in avoir.ventilation.items():
            restes[pk] -= int(m)
    a_repartir, total, parts = int(montant), sum(restes.values()), {}
    for pk, reste in sorted(restes.items(), key=lambda x: int(x[0])):
        if reste <= 0:
            continue
        part = (2 * reste * a_repartir + total) // (2 * total)
        if part:
            parts[pk] = part
        a_repartir -= part
        total -= reste
    return parts


def creer_avoir(facture, *, montant=None, motif, par_nom=''):
    """Avoir total (sans montant) ou partiel : débit produits, crédit clients, au journal des ventes."""
    from apps.caisse.models import AvoirPatient, FacturePatient
    from apps.comptabilite import moteur, parametrage
    from apps.comptabilite.models import CompteComptable

    motif = motif_obligatoire(motif, "de l'avoir")
    jour = timezone.localdate()
    with atomic_etablissement():
        facture = FacturePatient.objects.select_for_update().get(pk=facture.pk)
        possible = facture.montant_total - facture.total_avoirs
        if possible <= 0:
            raise OperationRefusee(f"La facture {facture.numero} est déjà annulée par avoir.", 'FACTURE_ANNULEE')
        montant = possible if montant in (None, '') else en_francs(montant, "montant de l'avoir")
        if montant > possible:
            raise OperationRefusee(
                f"L'avoir ({fcfa(montant)}) dépasse ce qui peut encore être annulé sur la facture "
                f"{facture.numero} ({fcfa(possible)}).", 'AVOIR_TROP_ELEVE')
        parts = _repartir(montant, facture)
        exercice = exercice_du_jour()
        avoir = AvoirPatient.objects.create(
            numero=attribuer_numero('AV', exercice), facture=facture, exercice=exercice, date_avoir=jour,
            montant=montant, motif=motif, ventilation=parts, cree_par_nom=par_nom or '',
        )
        comptes = CompteComptable.objects.in_bulk([int(pk) for pk in parts])
        moteur.enregistrer_ecriture(
            journal=parametrage.journal('ventes'), date_ecriture=jour, exercice=exercice,
            libelle=f"Avoir {avoir.numero} sur facture {facture.numero} — {motif}",
            piece_justificative=avoir.numero, avoir_id=avoir.id, facture_patient_id=facture.id,
            created_by_nom=par_nom,
            lignes=[moteur.debit(comptes[int(pk)], m, f"Avoir {avoir.numero}") for pk, m in parts.items()]
                   + [moteur.credit(parametrage.compte('clients'), montant, f"Avoir sur facture {facture.numero}")],
        )
        facture.recalculer()
        _signaler_actes_payes(facture)
    avoir.facture = facture
    return avoir


# ─────────────────────────────────────────────────────────────────────
#  2.4 — Clôture de caisse
# ─────────────────────────────────────────────────────────────────────

def cloturer_caisse(caisse, *, solde_physique, motif_ecart='', par_nom=''):
    """
    Théorique = ouverture + encaissements − décaissements ; écart = compté − théorique.
    Un écart exige un motif et passe dans le compte d'écart de caisse. La caisse
    clôturée n'accepte plus aucune opération.
    """
    from apps.caisse.models import CaisseJournaliere
    from apps.comptabilite import moteur, parametrage

    if solde_physique in (None, ''):
        raise OperationRefusee("solde_physique est requis : comptez l'argent de la caisse.", 'COMPTAGE_REQUIS')
    compte_physique = en_francs(solde_physique, 'montant compté', zero_permis=True)
    with atomic_etablissement():
        caisse = CaisseJournaliere.objects.select_for_update().get(pk=caisse.pk)
        if caisse.statut == 'fermee':
            raise OperationRefusee("Cette caisse est déjà fermée.", 'CAISSE_FERMEE')
        theorique = caisse.recalculer_solde_theorique()
        ecart = compte_physique - theorique
        if ecart:
            if len(str(motif_ecart or '').strip()) < LONGUEUR_MIN_MOTIF:
                raise OperationRefusee(
                    f"Écart de {'-' if ecart < 0 else '+'}{fcfa(abs(ecart))} entre le montant compté "
                    f"({fcfa(compte_physique)}) et le solde théorique ({fcfa(theorique)}) : indiquez-en le motif.",
                    'ECART_A_JUSTIFIER')
            caisse.motif_ecart = str(motif_ecart).strip()[:300]
            tresorerie = parametrage.compte('caisse')
            if ecart < 0:
                lignes = [moteur.debit(parametrage.compte('ecart_caisse_manquant'), -ecart, caisse.motif_ecart),
                          moteur.credit(tresorerie, -ecart, caisse.motif_ecart)]
            else:
                lignes = [moteur.debit(tresorerie, ecart, caisse.motif_ecart),
                          moteur.credit(parametrage.compte('ecart_caisse_excedent'), ecart, caisse.motif_ecart)]
            moteur.enregistrer_ecriture(
                journal=parametrage.journal('caisse'), date_ecriture=date_comptable(caisse.date),
                libelle=f"Écart de caisse du {caisse.date:%d/%m/%Y} — {caisse.motif_ecart}",
                piece_justificative=f"CLOTURE-{caisse.id}", caisse_id=caisse.id, created_by_nom=par_nom,
                lignes=lignes,
            )
        caisse.solde_theorique = theorique
        caisse.solde_physique = compte_physique
        caisse.ecart = ecart
        caisse.statut = 'fermee'
        caisse.date_fermeture = timezone.now()
        caisse.cloturee_par_nom = par_nom or ''
        caisse.save()
    return caisse
