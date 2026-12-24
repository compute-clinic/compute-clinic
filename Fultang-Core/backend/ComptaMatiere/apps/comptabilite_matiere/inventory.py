"""Déclenchement de l'inventaire physique (CM-S4-02, BF-26, INV-1).

- Les rôles « pilotes » démarrent, saisissent, annulent et clôturent un inventaire ; les
  autres peuvent seulement le consulter.
- Un seul inventaire est ouvert à la fois : deux comptages simultanés écraseraient le stock
  l'un de l'autre.
"""
from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS, BasePermission

from core.tenant_routing.transactions import atomic_etablissement

from .models import ArchiveInventaire

OPEN = ArchiveInventaire.StatutChoices.OUVERT


class InventoryConflict(APIException):
    """Action impossible dans l'état actuel des inventaires."""

    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message, code):
        super().__init__({'detail': message, 'code': code})


def inventory_pilot_roles():
    """Rôles qui pilotent l'inventaire.

    Seul endroit à modifier pour lire le réglage de l'établissement, quand l'Axe 1 l'aura
    ajouté à son catalogue (tenant-service, parametres_catalogue.py).
    """
    return {role.strip().lower() for role in settings.INVENTORY_PILOT_ROLES} | {'admin'}


class IsInventoryPilotOrReadOnly(BasePermission):
    message = "Votre rôle ne permet pas de gérer un inventaire."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        roles = {str(role).strip().lower() for role in getattr(request.user, 'roles', None) or []}
        return bool(roles & inventory_pilot_roles())


def _next_code():
    prefix = f"ARC-{timezone.localdate():%Y%m%d}-"
    codes = ArchiveInventaire.objects.filter(code_archive__startswith=prefix).values_list('code_archive', flat=True)
    numbers = [int(code[len(prefix):]) for code in codes if code[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:02d}"


def start_inventory(user, notes=''):
    """Ouvre un inventaire au nom de l'utilisateur connecté."""
    # Le code est choisi avant de chercher un inventaire ouvert : si deux personnes démarrent en
    # même temps, la seconde voit l'inventaire de la première ou se heurte à l'unicité du code.
    code = _next_code()
    try:
        with atomic_etablissement():
            current = ArchiveInventaire.objects.filter(statut=OPEN).first()
            if current:
                raise InventoryConflict(
                    f"L'inventaire {current.code_archive} est déjà en cours : "
                    "terminez-le ou annulez-le avant d'en démarrer un autre.",
                    'INVENTAIRE_EN_COURS',
                )
            return ArchiveInventaire.objects.create(
                code_archive=code, id_responsable=str(user.id), observations=notes)
    except IntegrityError:
        raise InventoryConflict(
            "Un autre inventaire vient d'être démarré. Actualisez la page.", 'INVENTAIRE_EN_COURS')


def cancel_inventory(archive):
    """Annule un inventaire ouvert ; le stock ne change pas."""
    with atomic_etablissement():
        locked = ArchiveInventaire.objects.select_for_update().get(pk=archive.pk)
        if locked.statut != OPEN:
            raise InventoryConflict(
                f"L'inventaire {locked.code_archive} n'est plus ouvert : il ne peut pas être annulé.",
                'INVENTAIRE_NON_OUVERT',
            )
        locked.annuler()
    return locked
