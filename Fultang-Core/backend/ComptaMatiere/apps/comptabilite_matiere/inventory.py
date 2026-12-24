"""Inventaire physique : déclenchement (CM-S4-02) et stock théorique figé (CM-S4-03, BF-26, INV-1).

- Les rôles « pilotes » démarrent, saisissent, annulent et clôturent un inventaire ; les
  autres peuvent seulement le consulter.
- Un seul inventaire est ouvert à la fois : deux comptages simultanés écraseraient le stock
  l'un de l'autre.
- Au démarrage, une ligne est créée pour chaque article actif, médical ou durable, avec son
  stock du moment. Ce stock théorique ne change plus, même si une livraison ou une sortie a
  lieu pendant le comptage.
- Les lignes ne se modifient que tant que l'inventaire est ouvert.
"""
from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission

from core.tenant_routing.transactions import atomic_etablissement

from .models import ArchiveInventaire, LigneArchiveInventaire, Materiel, MaterielMedical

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
            archive = ArchiveInventaire.objects.create(
                code_archive=code, id_responsable=str(user.id), observations=notes)
            _freeze_stock(archive)
            return archive
    except IntegrityError:
        raise InventoryConflict(
            "Un autre inventaire vient d'être démarré. Actualisez la page.", 'INVENTAIRE_EN_COURS')


def _freeze_stock(archive):
    """Crée les lignes de comptage. Une seule lecture : tous les stocks sont pris au même instant."""
    sale_prices = MaterielMedical.objects.filter(is_active=True).values_list('pk', 'prix_vente_unitaire')
    price_by_material = dict(sale_prices)
    name_length = LigneArchiveInventaire._meta.get_field('nom_materiel').max_length
    LigneArchiveInventaire.objects.bulk_create([
        LigneArchiveInventaire(
            id_archive=archive,
            id_materiel=material,
            code_materiel=material.code_materiel,
            nom_materiel=material.nom_Materiel[:name_length],
            prix_vente=price_by_material.get(material.pk),
            quantite_ancien_stock=material.quantite_stock,
        )
        for material in Materiel.objects.filter(is_active=True)
    ])


def lock_open_inventory(archive_id):
    """Verrouille l'inventaire (transaction ouverte par l'appelant) et refuse s'il n'est plus ouvert."""
    archive = ArchiveInventaire.objects.select_for_update().get(pk=archive_id)
    if archive.statut != OPEN:
        raise InventoryConflict(
            f"L'inventaire {archive.code_archive} n'est plus ouvert : ses quantités ne peuvent plus changer.",
            'INVENTAIRE_NON_OUVERT',
        )
    return archive


def save_counts(counts):
    """Enregistre les quantités comptées, toutes ou aucune.

    counts : {identifiant de ligne: quantité, ou None pour effacer le comptage}.
    """
    with atomic_etablissement():
        archive_ids = set(LigneArchiveInventaire.objects.filter(pk__in=counts).values_list('id_archive', flat=True))
        for archive_id in sorted(archive_ids):
            lock_open_inventory(archive_id)
        lines = list(LigneArchiveInventaire.objects.filter(pk__in=counts))
        missing = sorted(set(counts) - {line.pk for line in lines})
        if missing:
            raise ValidationError({'updates': [f"Ligne d'inventaire introuvable : {pk}." for pk in missing]})
        for line in lines:
            line.quantite_nouveau_stock = counts[line.pk]
            line.calculer_difference()
        LigneArchiveInventaire.objects.bulk_update(
            lines, ['quantite_nouveau_stock', 'difference', 'statut_difference'])
    return [line.pk for line in lines]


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
