"""
Changement d'exercice : ouverture de N+1, transfert des soldes, clôture de N.

Principe : l'exercice N+1 s'ouvre AVANT la clôture de N (sinon plus aucune opération n'est
possible le 1er janvier). Les soldes de N y sont transférés dès l'ouverture ; tant que N reste
ouvert, ce transfert est provisoire. Chaque nouvel appel n'enregistre que la DIFFÉRENCE entre
les soldes de N et ce qui a déjà été transféré : on peut le relancer sans risque de doublon, et
la clôture de N passe le complément définitif. Aucune écriture n'est modifiée ni supprimée.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import F, Q, Sum
from django.utils import timezone

from apps.comptabilite import moteur, parametrage
from apps.comptabilite.models import CompteComptable, EcritureComptable, ExerciceComptable, LigneEcriture
from config.tenant_routing.transactions import atomic_etablissement

ZERO = Decimal('0')
CLASSES_BILAN = ('1', '2', '3', '4', '5')
PIECE_REPORT = 'REPORT-'


class ChangementRefuse(ValidationError):
    """Une règle du changement d'exercice refuse l'opération ; `bloquants` détaille les raisons."""

    def __init__(self, message, code='CHANGEMENT_REFUSE', bloquants=None):
        super().__init__(message, code=code)
        self.bloquants = bloquants or []


def _fcfa(montant):
    return f"{int(montant):,} FCFA".replace(',', ' ')


def _soldes(lignes):
    """{compte_id: débit − crédit} des comptes dont le solde n'est pas nul."""
    totaux = lignes.order_by().values_list('compte_id').annotate(d=Sum('montant_debit'), c=Sum('montant_credit'))
    soldes = {compte: (d or ZERO) - (c or ZERO) for compte, d, c in totaux}
    return {compte: solde for compte, solde in soldes.items() if solde}


# ─────────────────────────────────────────────────────────────────────
#  Transfert des soldes (à-nouveaux)
# ─────────────────────────────────────────────────────────────────────

def etat_du_transfert(source):
    """
    Compare les soldes de `source` à ceux déjà transférés dans l'exercice suivant.
    None si l'exercice suivant n'existe pas.
    """
    cible = ExerciceComptable.objects.filter(annee=source.annee + 1).first()
    if cible is None:
        return None

    validees = LigneEcriture.objects.filter(ecriture__exercice=source, ecriture__statut='validee')
    # Tous les comptes, même désactivés : un compte désactivé peut encore porter un solde.
    attendus = _soldes(validees.filter(compte__classe__in=CLASSES_BILAN))
    if attendus:
        # Les charges et produits repartent à zéro ; leur différence, le résultat, va au report à nouveau.
        report = parametrage.compte('report_a_nouveau').id
        attendus[report] = attendus.get(report, ZERO) - sum(attendus.values())
        attendus = {compte: solde for compte, solde in attendus.items() if solde}

    # Écritures de transfert de cette application (les anciennes ne portent que le libellé).
    propres = (Q(piece_justificative=f'{PIECE_REPORT}{source.annee}')
               | Q(libelle=f'Report à nouveau — Exercice {source.annee}'))
    ouverture = EcritureComptable.objects.filter(exercice=cible, statut='validee', journal__code='JRN')
    a_nous = ouverture.filter(propres)
    a_la_main = ouverture.exclude(pk__in=a_nous.values('pk')).filter(contre_passation__isnull=True)
    reportes = _soldes(LigneEcriture.objects.filter(
        Q(ecriture__in=a_nous) | Q(ecriture__contre_passation_de__in=a_nous) | Q(ecriture__in=a_la_main)))

    differences = {
        compte: attendus.get(compte, ZERO) - reportes.get(compte, ZERO)
        for compte in set(attendus) | set(reportes)
        if attendus.get(compte, ZERO) != reportes.get(compte, ZERO)
    }
    if not attendus and a_la_main.exists():
        differences = {}  # exercice vide, soldes de départ saisis à la main dans le suivant : on n'y touche pas
    return {
        'cible': cible, 'attendus': attendus, 'differences': differences,
        'a_jour': not differences, 'manuel': a_la_main.exists(),
    }


def _tresorerie(soldes):
    ids = CompteComptable.objects.filter(pk__in=soldes, classe='5').values_list('pk', flat=True)
    return sum((soldes[i] for i in ids), ZERO)


def tresorerie_a_transferer(exercice):
    """Argent (classe 5) de l'exercice précédent, encore ouvert, pas encore transféré dans `exercice`."""
    precedent = ExerciceComptable.objects.filter(annee=exercice.annee - 1, statut='ouvert').first()
    if precedent is None:
        return ZERO
    try:
        etat = etat_du_transfert(precedent)
    except parametrage.ParametrageIncomplet:
        return ZERO
    return ZERO if etat['manuel'] else _tresorerie(etat['differences'])


def transferer_soldes(source, *, par_nom=None):
    """
    Porte dans l'exercice suivant la différence entre les soldes de `source` et ce qui y a déjà
    été transféré. None si l'exercice suivant n'existe pas.
    """
    with atomic_etablissement():
        source = ExerciceComptable.objects.select_for_update().get(pk=source.pk)
        etat = etat_du_transfert(source)
        if etat is None:
            return None
        cible = etat['cible']
        resultat = {
            'exercice_cible': cible.annee,
            'provisoire': source.statut == 'ouvert',
            'tresorerie_reportee': float(_tresorerie(etat['attendus'])),
        }
        if etat['a_jour']:
            message = (f"Les soldes de {source.annee} sont déjà transférés dans l'exercice {cible.annee}."
                       if etat['attendus'] else 'Aucun solde bilan à reporter.')
            return {**resultat, 'skipped': True, 'message': message}
        if etat['manuel']:
            raise ChangementRefuse(
                f"Des soldes d'ouverture {cible.annee} ont été saisis à la main au journal JRN et ne correspondent pas "
                f"aux soldes de {source.annee}. Contre-passez cette écriture : le transfert automatique prendra le relais.",
                'REPORT_MANUEL')

        comptes = CompteComptable.objects.in_bulk(etat['differences'])
        lignes = []
        for compte_id, ecart in sorted(etat['differences'].items(), key=lambda x: comptes[x[0]].numero_compte):
            compte = comptes[compte_id]
            sens = moteur.debit if ecart > 0 else moteur.credit
            lignes.append(sens(compte, abs(ecart), f"Report {compte.numero_compte}"))
        ecriture = moteur.enregistrer_ecriture(
            journal=parametrage.journal('report_a_nouveau'), date_ecriture=cible.date_debut, exercice=cible,
            libelle=f'Report à nouveau — Exercice {source.annee}',
            piece_justificative=f'{PIECE_REPORT}{source.annee}',
            created_by_nom=par_nom, lignes=lignes,
        )
    return {
        **resultat, 'created': True,
        'message': f"Soldes de {source.annee} transférés dans l'exercice {cible.annee}.",
        'numero_ecriture': ecriture.numero_ecriture, 'numero_piece': ecriture.numero_piece,
        'comptes_reportes': len(etat['attendus']),
    }


# ─────────────────────────────────────────────────────────────────────
#  Ouverture
# ─────────────────────────────────────────────────────────────────────

def ouvrir_exercice(*, annee=None, date_debut=None, date_fin=None, observations=None, par_nom=None):
    """
    Ouvre l'exercice qui suit le dernier et y transfère les soldes. Renvoie (exercice, transfert).
    Sans exercice existant, `annee` et les dates sont libres (par défaut : l'année civile en cours).
    """
    with atomic_etablissement():
        existants = list(ExerciceComptable.objects.select_for_update().order_by('annee'))
        dernier = existants[-1] if existants else None
        if dernier:
            suivant = dernier.annee + 1
            if any(e.annee == annee for e in existants):
                raise ChangementRefuse(f"L'exercice {annee} existe déjà.", 'EXERCICE_EXISTANT')
            if annee not in (None, suivant):
                raise ChangementRefuse(
                    f"Les exercices se suivent sans trou : le prochain à ouvrir est {suivant}.", 'EXERCICE_NON_CONSECUTIF')
            en_retard = [str(e.annee) for e in existants[:-1] if e.statut == 'ouvert']
            if en_retard:
                raise ChangementRefuse(
                    f"Clôturez d'abord l'exercice {', '.join(en_retard)} : deux exercices au plus sont ouverts à la fois.",
                    'EXERCICE_PRECEDENT_OUVERT')
            debut = dernier.date_fin + timedelta(days=1)
            # Douze mois, fin de mois comprise (la veille du même jour un an plus tard).
            fin = date(debut.year + 1, debut.month, debut.day) - timedelta(days=1)
            if date_debut not in (None, debut) or date_fin not in (None, fin):
                raise ChangementRefuse(
                    f"L'exercice {suivant} va du {debut:%d/%m/%Y} au {fin:%d/%m/%Y} : il suit l'exercice {dernier.annee}.",
                    'DATES_INVALIDES')
            annee = suivant
        else:
            annee = annee or timezone.localdate().year
            debut, fin = date_debut or date(annee, 1, 1), date_fin or date(annee, 12, 31)
            if fin <= debut:
                raise ChangementRefuse("La date de fin doit suivre la date de début.", 'DATES_INVALIDES')
        exercice = ExerciceComptable.objects.create(
            annee=annee, date_debut=debut, date_fin=fin, statut='ouvert', observations=observations)
        transfert = transferer_soldes(dernier, par_nom=par_nom) if dernier else None
    return exercice, transfert


# ─────────────────────────────────────────────────────────────────────
#  Clôture
# ─────────────────────────────────────────────────────────────────────

def chiffres(exercice):
    """Produits, charges et résultat de l'exercice (écritures validées)."""
    def solde(classe):
        t = LigneEcriture.objects.filter(
            ecriture__exercice=exercice, ecriture__statut='validee', compte__classe=classe,
        ).aggregate(d=Sum('montant_debit'), c=Sum('montant_credit'))
        return (t['d'] or ZERO) - (t['c'] or ZERO)

    charges, produits = solde('6'), -solde('7')
    return {'produits': produits, 'charges': charges, 'resultat': produits - charges}


def comparaison_caisse(exercice):
    """
    Compare le compte de caisse à l'argent du tiroir : (compte, tiroir, certain). None sans caisse.
    `certain` est faux pour une garde à cheval sur deux exercices : son comptage mêle les deux.
    """
    from apps.caisse.models import CaisseJournaliere, Quittance

    if exercice.statut != 'ouvert' or ExerciceComptable.objects.filter(annee__lt=exercice.annee, statut='ouvert').exists():
        return None  # tant que le précédent est ouvert, le tiroir se compare à lui
    caisses = CaisseJournaliere.objects.filter(date__lte=exercice.date_fin)
    caisse = caisses.filter(statut='ouverte').order_by('-date', '-id').first()
    if caisse:
        tiroir = caisse.recalculer_solde_theorique()
    else:
        caisse = caisses.filter(solde_physique__isnull=False).order_by(
            F('date_fermeture').desc(nulls_last=True), '-date', '-id').first()
        if caisse is None:
            return None
        tiroir = caisse.solde_physique
    # Reçus en espèces pas encore comptabilisés : dans le tiroir, pas encore au compte.
    en_attente = Quittance.objects.filter(
        exercice=exercice, mode_paiement='especes', est_validee=True, est_annulee=False, est_comptabilisee=False,
    ).aggregate(t=Sum('montant'))['t'] or ZERO
    lignes = LigneEcriture.objects.filter(
        ecriture__exercice=exercice, ecriture__statut='validee', compte=parametrage.compte('caisse'))
    compte = sum(_soldes(lignes).values(), ZERO)
    fin = caisse.date_fermeture or timezone.now()
    a_cheval = (timezone.localdate(fin) > exercice.date_fin and caisse.periode_fin_prevue
                and timezone.localdate(caisse.periode_fin_prevue) > exercice.date_fin)
    return compte, tiroir - en_attente, not a_cheval


CONTREPARTIES = {
    'banque': "versement ou retrait à la banque non enregistré",
    'report': "fond de caisse de départ ou erreur d'une année antérieure",
    'ecart': "écart de caisse inexpliqué",
}


def regulariser_caisse(exercice, *, contrepartie, motif, par_nom=None):
    """
    Aligne le compte de caisse sur l'argent du tiroir. Le montant est calculé ici ; le comptable
    dit d'où vient la différence, avec un motif.
    """
    if contrepartie not in CONTREPARTIES:
        raise ChangementRefuse("Indiquez d'où vient la différence.", 'CONTREPARTIE_INVALIDE')
    motif = str(motif or '').strip()
    if len(motif) < moteur.LONGUEUR_MIN_MOTIF:
        raise ChangementRefuse(
            f"Le motif est obligatoire ({moteur.LONGUEUR_MIN_MOTIF} caractères au moins).", 'MOTIF_REQUIS')
    with atomic_etablissement():
        exercice = ExerciceComptable.objects.select_for_update().get(pk=exercice.pk)
        etat = comparaison_caisse(exercice)
        if etat is None or etat[0] == etat[1]:
            raise ChangementRefuse("Le compte de caisse correspond déjà à l'argent du tiroir.", 'CAISSE_CONFORME')
        compte, tiroir, certain = etat
        if not certain:
            raise ChangementRefuse(
                "La dernière caisse est une garde à cheval sur deux exercices : la différence ne peut pas être calculée.",
                'CAISSE_A_CHEVAL')
        ecart = tiroir - compte
        autre = parametrage.compte({
            'banque': 'banque', 'report': 'report_a_nouveau',
            'ecart': 'ecart_caisse_excedent' if ecart > 0 else 'ecart_caisse_manquant',
        }[contrepartie])
        caisse, montant = parametrage.compte('caisse'), abs(ecart)
        lignes = ([moteur.debit(caisse, montant, motif), moteur.credit(autre, montant, motif)] if ecart > 0
                  else [moteur.debit(autre, montant, motif), moteur.credit(caisse, montant, motif)])
        ecriture = moteur.enregistrer_ecriture(
            journal=parametrage.journal('operations_diverses'), exercice=exercice,
            date_ecriture=min(timezone.localdate(), exercice.date_fin),
            libelle=f"Régularisation de la caisse ({CONTREPARTIES[contrepartie]}) — {motif}",
            piece_justificative=f'REGUL-CAISSE-{exercice.annee}', created_by_nom=par_nom, lignes=lignes)
    return ecriture, ecart


# ─────────────────────────────────────────────────────────────────────
#  Accord du directeur
# ─────────────────────────────────────────────────────────────────────

def _nb_ecritures(exercice):
    return EcritureComptable.objects.filter(exercice=exercice, statut='validee').count()


def accord_valable(exercice):
    # Une écriture validée ne change ni ne disparaît : même nombre, mêmes chiffres.
    return exercice.accord_date is not None and exercice.accord_nb_ecritures == _nb_ecritures(exercice)


def donner_accord(exercice, *, par_nom=None):
    """Le directeur approuve les chiffres définitifs : tout le reste doit donc être réglé avant."""
    with atomic_etablissement():
        exercice = ExerciceComptable.objects.select_for_update().get(pk=exercice.pk)
        bloquants = [b for b in controle_cloture(exercice)[0] if b['code'] != 'ACCORD_DIRECTEUR']
        if bloquants:
            raise ChangementRefuse(
                f"L'accord porte sur des chiffres définitifs : {bloquants[0]['message']}", 'ACCORD_IMPOSSIBLE', bloquants)
        exercice.accord_par_nom = (par_nom or '')[:200]
        exercice.accord_date = timezone.now()
        exercice.accord_nb_ecritures = _nb_ecritures(exercice)
        exercice.save(update_fields=['accord_par_nom', 'accord_date', 'accord_nb_ecritures'])
    return exercice


def controle_cloture(exercice):
    """
    Ce qui empêche la clôture (bloquants) et ce qu'il faut savoir avant (avertissements).
    Une fois l'exercice clôturé, rien ne peut plus y être enregistré : ce qui est resté en
    suspens serait perdu pour la comptabilité.
    """
    from apps.caisse.models import CaisseJournaliere, FacturePatient, Quittance
    from apps.sorties.models import Facture, OrdrePaiement

    annee = exercice.annee
    bloquants, avertissements = [], []

    def bloque(code, message, nombre=None, elements=()):
        bloquants.append({'code': code, 'message': message, 'nombre': nombre, 'elements': list(elements)[:20]})

    def avertit(code, message, nombre=None):
        avertissements.append({'code': code, 'message': message, 'nombre': nombre})

    if exercice.statut != 'ouvert':
        bloque('DEJA_CLOTURE', "Cet exercice est déjà clôturé.")
        return bloquants, avertissements

    if timezone.localdate() <= exercice.date_fin:
        bloque('NON_ECHU', f"L'exercice {annee} court jusqu'au {exercice.date_fin:%d/%m/%Y} inclus : il se clôture à "
                           f"partir du {exercice.date_fin + timedelta(days=1):%d/%m/%Y}.")

    precedent = ExerciceComptable.objects.filter(annee__lt=annee).order_by('-annee').first()
    if precedent and precedent.statut == 'ouvert':
        bloque('PRECEDENT_OUVERT', f"L'exercice {precedent.annee} doit être clôturé avant celui-ci.")
    elif precedent and precedent.annee == annee - 1:
        etat = etat_du_transfert(precedent)
        if not etat['a_jour'] and not etat['manuel']:
            bloque('REPORT_PRECEDENT_ABSENT',
                   f"Les soldes de {precedent.annee} ne sont pas entièrement transférés dans {annee} : actualisez le transfert.")

    suivant = ExerciceComptable.objects.filter(annee=annee + 1).first()
    if suivant and suivant.statut != 'ouvert':
        bloque('SUIVANT_CLOTURE', f"L'exercice {annee + 1} est déjà clôturé : les soldes ne peuvent plus y être transférés.")
    elif suivant:
        etat = etat_du_transfert(exercice)
        if etat['manuel'] and not etat['a_jour']:
            bloque('REPORT_MANUEL', f"Les soldes d'ouverture {annee + 1} saisis à la main au journal JRN ne correspondent pas "
                                    f"aux soldes de {annee} : contre-passez cette écriture.")

    caisse = CaisseJournaliere.objects.filter(statut='ouverte', date__lte=exercice.date_fin).first()
    if caisse:
        bloque('CAISSE_OUVERTE', f"La caisse du {caisse.date:%d/%m/%Y} n'est pas clôturée.", 1)

    brouillons = EcritureComptable.objects.filter(exercice=exercice, statut='brouillon')
    if brouillons.exists():
        bloque('BROUILLONS', "Écritures en brouillon à valider ou à supprimer.", brouillons.count(),
               brouillons.order_by('id').values_list('numero_ecriture', flat=True)[:20])

    recus = Quittance.objects.filter(exercice=exercice, est_validee=True, est_annulee=False, est_comptabilisee=False)
    if recus.exists():
        total = recus.aggregate(t=Sum('montant'))['t']
        bloque('RECUS_A_COMPTABILISER', f"Reçus encaissés mais pas encore comptabilisés ({_fcfa(total)}).", recus.count(),
               recus.order_by('id').values_list('numero', flat=True)[:20])

    totaux = LigneEcriture.objects.filter(ecriture__exercice=exercice, ecriture__statut='validee').aggregate(
        d=Sum('montant_debit'), c=Sum('montant_credit'))
    if (totaux['d'] or ZERO) != (totaux['c'] or ZERO):
        bloque('BALANCE', "La balance n'est pas équilibrée : le total des débits diffère du total des crédits.")

    etat_caisse = comparaison_caisse(exercice)
    if etat_caisse and etat_caisse[0] != etat_caisse[1]:
        compte, tiroir, certain = etat_caisse
        message = f"Le compte de caisse indique {_fcfa(compte)} alors que le tiroir contient {_fcfa(tiroir)}"
        if certain:
            bloque('CAISSE_DIFFERENTE', f"{message} : le bilan serait faux. Régularisez la différence.")
        else:
            avertit('CAISSE_DIFFERENTE', f"{message} : la dernière garde est à cheval sur deux exercices, vérifiez.")

    tresorerie = _soldes(LigneEcriture.objects.filter(
        ecriture__exercice=exercice, ecriture__statut='validee', compte__classe='5'))
    for compte in CompteComptable.objects.filter(pk__in=tresorerie).order_by('numero_compte'):
        if tresorerie[compte.pk] < 0:
            avertit('TRESORERIE_NEGATIVE', f"Le compte {compte.numero_compte} ({compte.libelle}) est négatif de "
                                           f"{_fcfa(-tresorerie[compte.pk])} : comparez avec le relevé de la banque.")

    sans_ecriture = OrdrePaiement.objects.filter(
        statut='execute', date_execution__date__lte=exercice.date_fin,
    ).exclude(pk__in=EcritureComptable.objects.filter(
        ordre_paiement_id__isnull=False).values('ordre_paiement_id'))
    if sans_ecriture.exists():
        bloque('ORDRES_SANS_ECRITURE', "Ordres de paiement exécutés sans écriture comptable.", sans_ecriture.count(),
               sans_ecriture.order_by('id').values_list('numero', flat=True)[:20])

    impayees = FacturePatient.objects.filter(exercice=exercice, solde__gt=0)
    if impayees.exists():
        avertit('FACTURES_IMPAYEES', f"Factures de patients non réglées ({_fcfa(impayees.aggregate(t=Sum('solde'))['t'])}) : "
                                     f"elles restent dues et s'encaissent en {annee + 1}.", impayees.count())
    fournisseurs = Facture.objects.filter(est_comptabilisee=False)
    if fournisseurs.exists():
        avertit('FACTURES_FOURNISSEURS', f"Factures de fournisseurs non comptabilisées : après la clôture, leur charge "
                                         f"comptera pour {annee + 1}.", fournisseurs.count())
    ordres = OrdrePaiement.objects.filter(statut='execute', date_execution__isnull=True)
    if ordres.exists():
        avertit('ORDRES_SANS_DATE', "Ordres de paiement marqués exécutés sans date d'exécution : ils ne comptent pas "
                                    "dans les chiffres, à vérifier.", ordres.count())
    a_payer = OrdrePaiement.objects.exclude(statut__in=('execute', 'refuse'))
    if a_payer.exists():
        avertit('ORDRES_EN_COURS', f"Ordres de paiement pas encore exécutés : ils resteront à payer en {annee + 1}.",
                a_payer.count())

    if not accord_valable(exercice):
        bloque('ACCORD_DIRECTEUR', "Des écritures ont été ajoutées depuis l'accord du directeur : il doit le redonner."
               if exercice.accord_date else "Le directeur n'a pas encore donné son accord.")
    return bloquants, avertissements


def cloturer_exercice(exercice, *, par_nom=None):
    """
    Clôture tout ou rien : contrôles, ouverture de N+1 s'il manque, résultat, transfert définitif.
    Renvoie un dict (exercice, produits, charges, resultat, transfert, exercice_suivant).
    """
    with atomic_etablissement():
        # Verrou complet : une opération en cours sur cet exercice se termine avant, ou sera refusée après.
        exercice = ExerciceComptable.objects.select_for_update().get(pk=exercice.pk)
        bloquants, _ = controle_cloture(exercice)
        if bloquants:
            raise ChangementRefuse(
                f"L'exercice {exercice.annee} ne peut pas être clôturé. " + ' '.join(
                    b['message'] + (f" ({b['nombre']})" if b['nombre'] else '') for b in bloquants),
                'CLOTURE_IMPOSSIBLE', bloquants)

        transfert = None
        if not ExerciceComptable.objects.filter(annee=exercice.annee + 1).exists():
            _, transfert = ouvrir_exercice(annee=exercice.annee + 1, par_nom=par_nom)

        totaux = chiffres(exercice)
        exercice.statut = 'cloture'
        exercice.resultat_net = totaux['resultat']
        exercice.date_cloture = timezone.now()
        exercice.cloture_par_nom = (par_nom or '')[:200]
        exercice.save()

        complement = transferer_soldes(exercice, par_nom=par_nom)
        if not transfert or not transfert.get('created') or complement.get('created'):
            transfert = complement
        transfert['provisoire'] = False
        if not etat_du_transfert(exercice)['a_jour']:  # filet : jamais de clôture avec un solde non transféré
            raise ChangementRefuse("Le transfert des soldes est incomplet : la clôture est annulée.", 'TRANSFERT_INCOMPLET')
    return {
        'exercice': exercice, **totaux, 'transfert': transfert, 'exercice_suivant': exercice.annee + 1,
    }
