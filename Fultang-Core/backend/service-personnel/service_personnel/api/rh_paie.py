"""Calcul de la paie mensuelle (RG-PI-02, BF-32).

Règles retenues pour le Sprint 2, à confirmer avec la comptabilité financière :
- salaire de base : celui du contrat qui couvre le mois, au prorata des jours couverts (mois compté 30 jours) ;
- primes : toutes les primes de l'agent actives pendant le mois (modèle Prime) ;
- retenue d'absence : base / 30 par jour de congé sans solde approuvé dans le mois ;
- cotisation sociale salariale : PAIE_TAUX_COTISATION_SALARIE (4,2 % par défaut) du brut,
  plafonné à PAIE_PLAFOND_COTISATION (750 000 FCFA par défaut) ;
- pas d'impôt sur le revenu : barème à fournir par la comptabilité (écart connu).
"""
import calendar
import datetime
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings

from .models import Conge, Contrat, Prime, StatutConge, StatutContrat, TypeConge

DEUX = Decimal('0.01')


def bornes_du_mois(periode):
    """« 2026-12 » → (1er décembre, 31 décembre). ValueError si la période est mal écrite."""
    try:
        annee, mois = (int(x) for x in str(periode).split('-'))
        debut = datetime.date(annee, mois, 1)
    except (TypeError, ValueError):
        raise ValueError("Période attendue au format AAAA-MM, par exemple 2026-12.")
    fin = datetime.date(annee, mois, calendar.monthrange(annee, mois)[1])
    return debut, fin


def _jours_communs(debut_a, fin_a, debut_b, fin_b):
    debut = max(debut_a, debut_b)
    fin = min(fin_a, fin_b)
    return max(0, (fin - debut).days + 1)


def contrat_du_mois(personnel_id, debut, fin):
    """Le contrat (en cours ou terminé) qui couvre le plus de jours du mois, ou None."""
    candidats = Contrat.objects.filter(personnel_id=personnel_id, date_debut__lte=fin).exclude(
        date_fin__lt=debut)
    meilleur, jours_max = None, 0
    for contrat in candidats:
        jours = _jours_communs(contrat.date_debut, contrat.date_fin or fin, debut, fin)
        if jours > jours_max:
            meilleur, jours_max = contrat, jours
    return meilleur, jours_max


def _taux():
    return Decimal(str(getattr(settings, 'PAIE_TAUX_COTISATION_SALARIE', '0.042')))


def _plafond():
    return Decimal(str(getattr(settings, 'PAIE_PLAFOND_COTISATION', '750000')))


def calculer_fiche(personnel_id, periode):
    """Renvoie le dictionnaire des montants de la fiche, ou None si aucun contrat ne couvre le mois."""
    debut, fin = bornes_du_mois(periode)
    contrat, jours_contrat = contrat_du_mois(personnel_id, debut, fin)
    if contrat is None:
        return None
    jours_du_mois = (fin - debut).days + 1
    lignes = []
    base_mensuelle = Decimal(contrat.salaire_base)
    if jours_contrat >= jours_du_mois:
        base = base_mensuelle
        lignes.append({'libelle': f"Salaire de base ({contrat.get_type_contrat_display()})", 'montant': str(base)})
    else:
        base = (base_mensuelle * jours_contrat / Decimal(30)).quantize(DEUX, ROUND_HALF_UP)
        lignes.append({'libelle': f"Salaire de base, {jours_contrat} jour(s) sous contrat", 'montant': str(base)})

    total_primes = Decimal(0)
    primes = Prime.objects.filter(personnel_id=personnel_id, date_debut__lte=fin).exclude(date_fin__lt=debut)
    for prime in primes:
        total_primes += Decimal(prime.montant_fcfa)
        lignes.append({'libelle': f"Prime : {prime.motif or prime.service.nom_service}",
                       'montant': str(Decimal(prime.montant_fcfa).quantize(DEUX))})

    jours_sans_solde = 0
    conges = Conge.objects.filter(personnel_id=personnel_id, statut=StatutConge.APPROUVE,
                                  type_conge=TypeConge.SANS_SOLDE, date_debut__lte=fin, date_fin__gte=debut)
    for conge in conges:
        jours_sans_solde += _jours_communs(conge.date_debut, conge.date_fin, debut, fin)
    retenue_absences = (base_mensuelle * jours_sans_solde / Decimal(30)).quantize(DEUX, ROUND_HALF_UP)
    retenue_absences = min(retenue_absences, base)
    if retenue_absences:
        lignes.append({'libelle': f"Retenue : {jours_sans_solde} jour(s) de congé sans solde",
                       'montant': str(-retenue_absences)})

    brut = (base + total_primes - retenue_absences).quantize(DEUX)
    cotisation = (min(brut, _plafond()) * _taux()).quantize(DEUX, ROUND_HALF_UP)
    taux_affiche = f"{(_taux() * 100).normalize():f}".replace('.', ',')
    lignes.append({'libelle': f"Cotisation sociale salariale ({taux_affiche} %)",
                   'montant': str(-cotisation)})
    net = (brut - cotisation).quantize(DEUX)
    return {
        'contrat': contrat,
        'salaire_base': base,
        'total_primes': total_primes.quantize(DEUX),
        'retenue_absences': retenue_absences,
        'salaire_brut': brut,
        'cotisation_sociale': cotisation,
        'net_a_payer': net,
        'lignes': lignes,
    }


def contrat_en_cours(personnel_id, jour=None):
    jour = jour or datetime.date.today()
    return Contrat.objects.filter(personnel_id=personnel_id, statut=StatutContrat.EN_COURS,
                                  date_debut__lte=jour).exclude(date_fin__lt=jour).first()
