"""Filtrage par exercice comptable ouvert (vues opérationnelles)."""
from apps.comptabilite.models import ExerciceComptable


def get_exercice_ouvert():
    """Exercice ouvert qui couvre aujourd'hui, sinon le plus récent des exercices ouverts, ou None.

    En janvier, l'exercice écoulé reste ouvert le temps de sa clôture : deux exercices
    sont ouverts à la fois, c'est la date du jour qui dit lequel est le bon.
    """
    from django.utils import timezone
    ouverts = ExerciceComptable.objects.filter(statut='ouvert').order_by('-annee')
    jour = timezone.localdate()
    return ouverts.filter(date_debut__lte=jour, date_fin__gte=jour).first() or ouverts.first()


def resolve_exercice_id(request, allow_historique=False):
    """
    - Param ?exercice= : consultation historique (si allow_historique).
    - Sinon : exercice ouvert.
    """
    ex_param = request.query_params.get('exercice') if request else None
    if ex_param and allow_historique:
        return int(ex_param)
    ex = get_exercice_ouvert()
    return ex.id if ex else None


def filter_queryset_par_exercice_courant(qs, request, field='exercice_id', allow_historique=False):
    ex_id = resolve_exercice_id(request, allow_historique=allow_historique)
    if ex_id:
        return qs.filter(**{field: ex_id})
    return qs.none()
