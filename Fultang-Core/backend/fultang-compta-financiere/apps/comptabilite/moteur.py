"""
Moteur d'écritures comptables — seul point de création des écritures du module.
Feuille de route compta financière, package 1 (socle comptable) :

  1.1  Toute écriture passe ici : lignes contrôlées, équilibre débit = crédit,
       exercice ouvert, enregistrement puis validation. Une écriture validée
       est intangible (garde dans les modèles, voir ecriture_comptable.py).
  1.2  Chaque écriture est rangée dans le journal de son type.
  1.3  Le numéro de pièce est attribué à la VALIDATION, par journal et par
       exercice, sous verrou : ni trou ni doublon, même en cas de validations
       simultanées. Un contrôle de continuité liste les numéros manquants.
  1.4  La contre-passation annule une écriture validée par l'écriture inverse,
       avec un motif obligatoire, une seule fois.

Écarts du groupe traités : API-1 (écriture validée modifiable par l'API),
ECR-1 (écriture déséquilibrée), tâche 3 de la feuille de route du sous-groupe.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from django.core.exceptions import ValidationError
from django.utils import timezone

from config.tenant_routing.transactions import atomic_etablissement

CENTIME = Decimal('0.01')
LONGUEUR_MIN_MOTIF = 5

# Liens vers l'opération d'origine qu'une écriture peut porter.
LIENS_AUTORISES = {
    'quittance_id', 'bon_commande_id', 'ordre_paiement_id', 'depense_menue_id',
    'created_by', 'contre_passation_de', 'motif_contre_passation',
    'facture_patient_id', 'avoir_id', 'caisse_id',
}


class EcritureRefusee(ValidationError):
    """Une règle comptable refuse l'écriture ; le message dit laquelle."""


# ─────────────────────────────────────────────────────────────────────
#  Lignes
# ─────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class LignePrevue:
    """Une ligne d'écriture avant enregistrement : un compte, un sens, un montant."""
    compte: object
    debit: Decimal = None
    credit: Decimal = None
    libelle: str = ''


def montant(valeur):
    """Montant en Decimal arrondi au centime ; None ou 0 donnent None."""
    if valeur in (None, ''):
        return None
    try:
        m = Decimal(str(valeur)).quantize(CENTIME, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise EcritureRefusee(f"Montant invalide : « {valeur} ».")
    return m if m != 0 else None


def debit(compte, valeur, libelle=''):
    return LignePrevue(compte=compte, debit=montant(valeur), credit=None, libelle=libelle or '')


def credit(compte, valeur, libelle=''):
    return LignePrevue(compte=compte, debit=None, credit=montant(valeur), libelle=libelle or '')


def controler_lignes(lignes):
    """
    Vérifie les règles de la partie double et renvoie (total_debit, total_credit).
    Refuse : moins de deux lignes, ligne sans compte, ligne à la fois au débit et
    au crédit (ou sur aucun des deux), montant négatif, absence de débit ou de
    crédit, et surtout total débit différent du total crédit.
    """
    lignes = list(lignes)
    if len(lignes) < 2:
        raise EcritureRefusee("Une écriture doit contenir au moins deux lignes (un débit et un crédit).")

    total_debit = Decimal('0')
    total_credit = Decimal('0')
    for numero, ligne in enumerate(lignes, start=1):
        d = montant(ligne.debit)
        c = montant(ligne.credit)
        if ligne.compte is None:
            raise EcritureRefusee(f"Ligne {numero} : aucun compte comptable.")
        if d is not None and c is not None:
            raise EcritureRefusee(f"Ligne {numero} : une ligne est au débit OU au crédit, pas les deux.")
        if d is None and c is None:
            raise EcritureRefusee(f"Ligne {numero} : aucun montant au débit ni au crédit.")
        if (d or c) < 0:
            raise EcritureRefusee(
                f"Ligne {numero} : un montant est toujours positif ; c'est le sens (débit ou crédit) qui porte l'information."
            )
        total_debit += d or 0
        total_credit += c or 0

    if total_debit == 0 or total_credit == 0:
        raise EcritureRefusee("Une écriture doit avoir au moins une ligne au débit et une ligne au crédit.")
    if total_debit != total_credit:
        raise EcritureRefusee(
            f"Écriture déséquilibrée : total débit {total_debit:,.2f} ≠ total crédit {total_credit:,.2f} "
            f"(écart {abs(total_debit - total_credit):,.2f}). Une écriture doit être équilibrée."
            .replace(',', ' ')
        )
    return total_debit, total_credit


# ─────────────────────────────────────────────────────────────────────
#  Exercice et journal
# ─────────────────────────────────────────────────────────────────────

def exercice_pour(date_ecriture, exercice=None):
    """
    Exercice de l'écriture : celui fourni, sinon celui qui couvre la date.
    Refuse un exercice clôturé et une date hors de l'exercice.
    """
    from apps.comptabilite.models import ExerciceComptable

    if date_ecriture is None:
        raise EcritureRefusee("La date comptable de l'écriture est obligatoire.")
    if exercice is None:
        exercice = ExerciceComptable.objects.filter(
            date_debut__lte=date_ecriture, date_fin__gte=date_ecriture,
        ).order_by('-annee').first()
        if exercice is None:
            raise EcritureRefusee(f"Aucun exercice comptable ne couvre la date du {date_ecriture:%d/%m/%Y}.")
    if exercice.statut != 'ouvert':
        raise EcritureRefusee(
            f"L'exercice {exercice.annee} est clôturé : aucune écriture ne peut y être enregistrée."
        )
    if not (exercice.date_debut <= date_ecriture <= exercice.date_fin):
        raise EcritureRefusee(
            f"La date du {date_ecriture:%d/%m/%Y} n'appartient pas à l'exercice {exercice.annee} "
            f"({exercice.date_debut:%d/%m/%Y} – {exercice.date_fin:%d/%m/%Y})."
        )
    return exercice


def _verrouiller_exercice(exercice, date_ecriture):
    """Relit l'exercice sous verrou : s'il vient d'être clôturé pendant l'opération, l'écriture est
    refusée. Sinon elle entrerait dans un exercice dont les soldes sont déjà transférés."""
    from apps.comptabilite.models import ExerciceComptable
    return exercice_pour(date_ecriture, ExerciceComptable.objects.select_for_update(no_key=True).get(pk=exercice.pk))


def _journal(valeur):
    from apps.comptabilite.models import Journal

    if isinstance(valeur, Journal):
        return valeur
    trouve = Journal.objects.filter(code=valeur).first()
    if trouve is None:
        raise EcritureRefusee(f"Le journal « {valeur} » n'existe pas.")
    return trouve


# ─────────────────────────────────────────────────────────────────────
#  1.3 — Numérotation continue
# ─────────────────────────────────────────────────────────────────────

def format_numero_piece(code_journal, annee, rang):
    return f"{code_journal}-{annee}-{rang:06d}"


def attribuer_numero_piece(journal, exercice):
    """
    Numéro suivant de la série (journal, exercice). À appeler DANS une
    transaction : le compteur est verrouillé jusqu'à la fin de celle-ci, donc
    une validation concurrente attend et reçoit le numéro d'après.
    """
    from apps.comptabilite.models import SequencePiece

    sequence, _ = SequencePiece.objects.select_for_update().get_or_create(
        journal=journal, exercice=exercice,
    )
    sequence.dernier_numero += 1
    sequence.save(update_fields=['dernier_numero'])
    return format_numero_piece(journal.code, exercice.annee, sequence.dernier_numero)


def controle_continuite(exercice=None, journal=None):
    """
    Pour chaque série (journal, exercice), compare les numéros attendus
    (1 à dernier attribué) aux pièces présentes et liste les manquants.
    Signale aussi les écritures validées sans numéro de pièce.
    """
    from apps.comptabilite.models import SequencePiece, EcritureComptable

    sequences = SequencePiece.objects.select_related('journal', 'exercice')
    if exercice is not None:
        sequences = sequences.filter(exercice=exercice)
    if journal is not None:
        sequences = sequences.filter(journal=journal)

    series = []
    for seq in sequences.order_by('-exercice__annee', 'journal__code'):
        prefixe = format_numero_piece(seq.journal.code, seq.exercice.annee, 0)[:-6]
        numeros = EcritureComptable.objects.filter(
            numero_piece__startswith=prefixe,
        ).values_list('numero_piece', flat=True)
        presents = set()
        for numero in numeros:
            try:
                presents.add(int(numero.rsplit('-', 1)[1]))
            except (ValueError, IndexError):
                continue
        manquants = [
            format_numero_piece(seq.journal.code, seq.exercice.annee, rang)
            for rang in range(1, seq.dernier_numero + 1) if rang not in presents
        ]
        series.append({
            'journal_code': seq.journal.code,
            'journal_libelle': seq.journal.libelle,
            'exercice': seq.exercice.annee,
            'premier_numero': format_numero_piece(seq.journal.code, seq.exercice.annee, 1) if seq.dernier_numero else None,
            'dernier_numero': format_numero_piece(seq.journal.code, seq.exercice.annee, seq.dernier_numero) if seq.dernier_numero else None,
            'nombre_attribues': seq.dernier_numero,
            'nombre_presents': len(presents),
            'manquants': manquants,
            'conforme': not manquants,
        })

    sans_numero = EcritureComptable.objects.filter(statut='validee', numero_piece__isnull=True)
    if exercice is not None:
        sans_numero = sans_numero.filter(exercice=exercice)
    if journal is not None:
        sans_numero = sans_numero.filter(journal=journal)

    nombre_sans_numero = sans_numero.count()
    return {
        'conforme': all(s['conforme'] for s in series) and nombre_sans_numero == 0,
        'nombre_ruptures': sum(len(s['manquants']) for s in series),
        'ecritures_validees_sans_numero': nombre_sans_numero,
        'series': series,
    }


# ─────────────────────────────────────────────────────────────────────
#  1.1 — Enregistrement et validation
# ─────────────────────────────────────────────────────────────────────

def enregistrer_ecriture(*, journal, date_ecriture, libelle, lignes, exercice=None,
                         piece_justificative=None, created_by_nom=None, valider=True,
                         valide_par_nom=None, date_validation=None, **liens):
    """
    Construit et enregistre une écriture équilibrée ; la valide si `valider`.
    Tout est fait dans une seule transaction : si une règle refuse, rien n'est
    enregistré (ni écriture, ni ligne, ni numéro consommé).
    """
    from apps.comptabilite.models import EcritureComptable, LigneEcriture

    inconnus = set(liens) - LIENS_AUTORISES
    if inconnus:
        raise TypeError(f"Liens non pris en charge : {', '.join(sorted(inconnus))}")

    libelle = (libelle or '').strip()
    if not libelle:
        raise EcritureRefusee("Le libellé de l'écriture est obligatoire.")

    lignes = list(lignes)
    controler_lignes(lignes)
    journal = _journal(journal)
    exercice = exercice_pour(date_ecriture, exercice)

    with atomic_etablissement():
        # Deux écritures simultanées calculaient le même identifiant interne (EC-…) et la
        # seconde échouait : l'exercice verrouillé les fait passer l'une après l'autre.
        # (no_key : n'empêche pas d'insérer une pièce rattachée à cet exercice.)
        exercice = _verrouiller_exercice(exercice, date_ecriture)
        ecriture = EcritureComptable.objects.create(
            date_ecriture=date_ecriture,
            libelle=libelle[:300],
            journal=journal,
            exercice=exercice,
            statut='brouillon',
            piece_justificative=(piece_justificative or None) and str(piece_justificative)[:100],
            created_by_nom=created_by_nom,
            **liens,
        )
        for ligne in lignes:
            LigneEcriture.objects.create(
                ecriture=ecriture,
                compte=ligne.compte,
                libelle=(ligne.libelle or libelle)[:300],
                montant_debit=montant(ligne.debit),
                montant_credit=montant(ligne.credit),
            )
        if valider:
            ecriture = valider_ecriture(
                ecriture,
                valide_par_nom=valide_par_nom or created_by_nom,
                date_validation=date_validation,
            )
    return ecriture


def valider_ecriture(ecriture, *, valide_par_nom=None, date_validation=None):
    """
    Valide une écriture en brouillon : contrôle à nouveau les lignes ENREGISTRÉES,
    vérifie l'exercice, attribue le numéro de pièce. Après cela, l'écriture est
    intangible.
    """
    from apps.comptabilite.models import EcritureComptable

    with atomic_etablissement():
        verrouillee = EcritureComptable.objects.select_for_update().get(pk=ecriture.pk)
        if verrouillee.statut != 'brouillon':
            raise EcritureRefusee(
                f"Impossible de valider l'écriture {verrouillee.reference} : son statut est « {verrouillee.statut} »."
            )
        lignes = [
            LignePrevue(compte=l.compte, debit=l.montant_debit, credit=l.montant_credit, libelle=l.libelle)
            for l in verrouillee.lignes.select_related('compte')
        ]
        controler_lignes(lignes)
        exercice = exercice_pour(verrouillee.date_ecriture, verrouillee.exercice)
        exercice = _verrouiller_exercice(exercice, verrouillee.date_ecriture)

        verrouillee.exercice = exercice
        verrouillee.numero_piece = attribuer_numero_piece(verrouillee.journal, exercice)
        verrouillee.statut = 'validee'
        verrouillee.date_validation = date_validation or timezone.now()
        verrouillee.valide_par_nom = valide_par_nom
        verrouillee.save()
    return verrouillee


# ─────────────────────────────────────────────────────────────────────
#  1.4 — Contre-passation
# ─────────────────────────────────────────────────────────────────────

def contre_passer(ecriture, *, motif, par_nom=None, date_ecriture=None, depuis_operation=False):
    """
    Annule une écriture validée par l'écriture inverse (débits et crédits
    échangés), datée du même jour, rangée au journal des opérations diverses,
    liée à l'origine et validée aussitôt. Renvoie l'écriture de contre-passation.

    `date_ecriture` : autre date que celle de l'origine (reçu annulé après la clôture
    de sa caisse : l'annulation est datée du jour où elle a lieu).
    `depuis_operation` : l'appel vient de l'annulation du reçu lui-même. Sinon, l'écriture
    d'une facture patient, d'un de ses reçus ou d'un avoir est refusée : la contre-passer
    seule laisserait la facture « réglée » alors que la comptabilité dit le contraire.
    """
    from apps.comptabilite import parametrage
    from apps.comptabilite.models import EcritureComptable

    motif = (motif or '').strip()
    if len(motif) < LONGUEUR_MIN_MOTIF:
        raise EcritureRefusee(
            f"Le motif de la contre-passation est obligatoire ({LONGUEUR_MIN_MOTIF} caractères au moins)."
        )

    with atomic_etablissement():
        origine = EcritureComptable.objects.select_for_update().get(pk=ecriture.pk)
        if origine.statut != 'validee':
            raise EcritureRefusee(
                "Seule une écriture validée se contre-passe. Une écriture en brouillon se corrige directement."
            )
        if origine.contre_passation_de_id:
            raise EcritureRefusee(
                f"L'écriture {origine.reference} est elle-même une contre-passation : elle ne peut pas être "
                "contre-passée. Enregistrez une nouvelle écriture correcte."
            )
        deja = EcritureComptable.objects.filter(contre_passation_de=origine).first()
        if deja is not None:
            raise EcritureRefusee(
                f"L'écriture {origine.reference} a déjà été contre-passée par {deja.reference}."
            )

        if not depuis_operation and (origine.facture_patient_id or origine.avoir_id):
            raise EcritureRefusee(
                f"L'écriture {origine.reference} vient de la facturation d'un patient : corrigez l'opération "
                "(annulation du reçu ou avoir sur la facture), l'écriture inverse sera passée automatiquement."
            )

        lignes_inverses = [
            LignePrevue(
                compte=l.compte,
                debit=l.montant_credit,
                credit=l.montant_debit,
                libelle=f"Contre-passation — {l.libelle or origine.libelle}",
            )
            for l in origine.lignes.select_related('compte').order_by('id')
        ]
        inverse = enregistrer_ecriture(
            journal=parametrage.journal('contre_passation'),
            date_ecriture=date_ecriture or origine.date_ecriture,
            exercice=None if date_ecriture else origine.exercice,
            libelle=f"Contre-passation de {origine.reference} — {origine.libelle}",
            lignes=lignes_inverses,
            piece_justificative=origine.reference,
            created_by_nom=par_nom,
            valide_par_nom=par_nom,
            contre_passation_de=origine,
            motif_contre_passation=motif,
        )

        # Une quittance dont l'écriture est annulée redevient « à comptabiliser » :
        # le comptable peut alors générer l'écriture correcte (feuille de route 1.4,
        # « permettre ensuite la saisie de l'écriture corrigée »).
        if origine.quittance_id:
            from apps.caisse.models import Quittance
            Quittance.objects.filter(pk=origine.quittance_id).update(est_comptabilisee=False)

    return inverse
