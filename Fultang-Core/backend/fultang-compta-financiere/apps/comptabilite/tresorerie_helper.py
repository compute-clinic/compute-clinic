"""
Détail de la trésorerie (classe 5) et génération du report à nouveau (journal JRN).

La trésorerie de l'exercice ouvert = soldes reportés (JRN depuis N-1) + mouvements
de l'exercice courant (encaissements, décaissements, quittances comptabilisées…).
"""
from django.db.models import Sum, Q

from apps.comptabilite.models import (
    LigneEcriture,
    EcritureComptable,
    ExerciceComptable,
)


def _lignes_tresorerie(exercice):
    if not exercice:
        return LigneEcriture.objects.none()
    return LigneEcriture.objects.filter(
        ecriture__exercice=exercice,
        ecriture__statut='validee',
        compte__classe='5',
    )


def get_tresorerie_detail(exercice):
    """
    Retourne le solde classe 5 décomposé entre report à nouveau (JRN) et mouvements courants.
    """
    if not exercice:
        return {
            'solde': 0.0,
            'solde_report_a_nouveau': 0.0,
            'solde_mouvements_exercice': 0.0,
            'report_en_attente': 0.0,
            'report_manquant': False,
            'exercice_report_source': None,
            'report_a_nouveau_present': False,
        }

    base = _lignes_tresorerie(exercice)
    total = base.aggregate(d=Sum('montant_debit'), c=Sum('montant_credit'))
    solde_total = float((total['d'] or 0) - (total['c'] or 0))

    report_q = Q(ecriture__journal__code='JRN') | Q(ecriture__libelle__icontains='report à nouveau')
    report_agg = base.filter(report_q).aggregate(d=Sum('montant_debit'), c=Sum('montant_credit'))
    solde_report = float((report_agg['d'] or 0) - (report_agg['c'] or 0))
    solde_mouvements = solde_total - solde_report

    # Exercice précédent pas encore clôturé : ce qui y a bougé depuis le dernier transfert
    # fait partie de l'argent disponible, même si l'écriture n'est pas encore passée.
    from apps.comptabilite.changement_exercice import tresorerie_a_transferer
    en_attente = float(tresorerie_a_transferer(exercice))
    solde_total += en_attente
    solde_report += en_attente

    prev = ExerciceComptable.objects.filter(annee=exercice.annee - 1, statut='cloture').first()
    has_jrn = EcritureComptable.objects.filter(
        exercice=exercice,
        journal__code='JRN',
        statut='validee',
    ).exists()
    report_manquant = bool(prev and not has_jrn)

    return {
        'solde': solde_total,
        'solde_report_a_nouveau': solde_report,
        'solde_mouvements_exercice': solde_mouvements,
        'report_en_attente': en_attente,
        'report_manquant': report_manquant,
        'exercice_report_source': prev.annee if prev else None,
        'report_a_nouveau_present': has_jrn,
    }


def get_solde_tresorerie(exercice):
    """Solde agrégé classe 5 pour l'exercice (report JRN + mouvements)."""
    return get_tresorerie_detail(exercice)['solde']


def generer_report_nouveau(exercice, par_nom=None):
    """
    Transfère les soldes de l'exercice vers N+1 (voir changement_exercice.transferer_soldes).
    Dict du résultat, {'error': …} si une règle refuse, None si N+1 n'existe pas.
    """
    from django.core.exceptions import ValidationError
    from apps.comptabilite.changement_exercice import transferer_soldes
    try:
        return transferer_soldes(exercice, par_nom=par_nom)
    except ValidationError as exc:
        return {'error': exc.messages[0]}
