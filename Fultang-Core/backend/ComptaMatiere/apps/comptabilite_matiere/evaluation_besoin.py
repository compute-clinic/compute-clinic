"""Évaluation d'un besoin à partir du stock réel (Sprint 2, EVA-2, DA-1).

Avant, l'écran faisait ce calcul (services/budgetEvaluationAssistant.js) en
rapprochant les mots du nom demandé de ceux du catalogue : « G1-TEST Compresses
stériles » était pris pour « Compresses stériles », stock 295, rien à commander.
Ici, une ligne n'est évaluée que si elle désigne un article du catalogue ; sinon
elle est signalée « hors catalogue », sans deviner.

Pour chaque ligne : stock, consommation moyenne sur 90 jours (sorties), nombre de
jours avant rupture, quantité servie depuis le stock, quantité à commander et
son montant au prix d'achat du catalogue.

Le contrôle de l'enveloppe budgétaire et de la trésorerie reste à la comptabilité
financière : ce service ne lit pas ses comptes.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.comptabilite_matiere.models import LigneSortie

JOURS_CONSOMMATION = 90
JOURS_CRITIQUE = 7
JOURS_ALERTE = 21


def _consommation_par_jour(materiel):
    depuis = timezone.now() - timedelta(days=JOURS_CONSOMMATION)
    total = (LigneSortie.objects
             .filter(id_materiel=materiel, id_sortie__date_sortie__gte=depuis,
                     # Un rejet de livraison n'est pas une consommation (CM-S3-04).
                     id_sortie__source_delivery__isnull=True)
             .aggregate(t=Sum('quantite'))['t']) or 0
    return Decimal(total) / JOURS_CONSOMMATION


def _niveau(jours_avant_rupture):
    if jours_avant_rupture is None:
        return 'SANS_CONSOMMATION'
    if jours_avant_rupture <= JOURS_CRITIQUE:
        return 'CRITIQUE'
    if jours_avant_rupture <= JOURS_ALERTE:
        return 'ALERTE'
    return 'SUFFISANT'


def evaluer_ligne(ligne):
    base = {
        'id_ligne_besoin': ligne.id_ligne_besoin,
        'materiel_nom': ligne.materiel_nom,
        'quantite_demandee': ligne.quantite_demandee,
        'priorite': ligne.priorite,
    }
    materiel = ligne.id_materiel
    if materiel is None:
        return {**base, 'au_catalogue': False,
                'message': "Article hors catalogue : stock et prix inconnus, à préciser."}

    stock = max(materiel.quantite_stock, 0)
    par_jour = _consommation_par_jour(materiel)
    jours = int(stock / par_jour) if par_jour > 0 else None
    servie = min(stock, ligne.quantite_demandee)
    a_commander = ligne.quantite_demandee - servie
    prix = ligne.prix_unitaire_estime if ligne.prix_unitaire_estime is not None else materiel.prix_achat_unitaire
    return {
        **base,
        'au_catalogue': True,
        'id_materiel': materiel.pk,
        'code_materiel': materiel.code_materiel,
        'stock_actuel': stock,
        'consommation_par_jour': str(par_jour.quantize(Decimal('0.01'))),
        'jours_avant_rupture': jours,
        'niveau_stock': _niveau(jours),
        'quantite_servie_depuis_stock': servie,
        'quantite_a_commander': a_commander,
        'prix_unitaire': str(prix),
        'montant_a_commander': str((prix * a_commander).quantize(Decimal('0.01'))),
    }


def evaluer_besoin(besoin):
    lignes = [evaluer_ligne(l) for l in besoin.lignes.select_related('id_materiel').all()]
    hors_catalogue = [l for l in lignes if not l['au_catalogue']]
    montant = sum((Decimal(l['montant_a_commander']) for l in lignes if l['au_catalogue']), Decimal('0'))
    a_commander = any(l.get('quantite_a_commander') for l in lignes)
    if hors_catalogue:
        proposition = 'A_PRECISER'
    elif a_commander:
        proposition = 'COMMANDER'
    else:
        proposition = 'SERVIR_DEPUIS_STOCK'
    return {
        'idBesoin': besoin.pk,
        'code_besoin': besoin.code_besoin,
        'statut': besoin.statut,
        'lignes': lignes,
        'montant_a_commander': str(montant.quantize(Decimal('0.01'))),
        'lignes_hors_catalogue': len(hors_catalogue),
        'proposition': proposition,
        'periode_consommation_jours': JOURS_CONSOMMATION,
    }
