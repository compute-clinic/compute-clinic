"""Inventaire physique : déclenchement (CM-S4-02), stock théorique figé (CM-S4-03) et validation
par la Direction (CM-S4-04) ; BF-26, INV-1, RG-CM-009.

- Les rôles « pilotes » démarrent, saisissent, annulent et clôturent un inventaire ; les
  autres peuvent seulement le consulter.
- Un seul inventaire est ouvert à la fois : deux comptages simultanés écraseraient le stock
  l'un de l'autre.
- Au démarrage, une ligne est créée pour chaque article actif, médical ou durable, avec son
  stock du moment. Ce stock théorique ne change plus, même si une livraison ou une sortie a
  lieu pendant le comptage.
- Les lignes ne se modifient que tant que l'inventaire est ouvert.
- Circuit : OUVERT -> A_VALIDER (soumis avec son rapport d'écart) -> CLOTURE (approuvé, stock
  mis à jour) ou retour à OUVERT (rejeté, avec un motif).
- À l'approbation, chaque article reçoit une correction : quantité comptée moins stock du système
  au moment du comptage. Les mouvements faits avant ou après le comptage sont ainsi conservés.
"""
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission

from core.tenant_routing.transactions import atomic_etablissement

from .models import ArchiveInventaire, LigneArchiveInventaire, Materiel, MaterielMedical, Rapport
from .non_conformity import create_incident_report, is_manager

OPEN = ArchiveInventaire.StatutChoices.OUVERT
PENDING = ArchiveInventaire.StatutChoices.A_VALIDER
CLOSED = ArchiveInventaire.StatutChoices.CLOTURE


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


def _roles(user):
    return {str(role).strip().lower() for role in getattr(user, 'roles', None) or []}


class IsInventoryPilotOrReadOnly(BasePermission):
    message = "Votre rôle ne permet pas de gérer un inventaire."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(_roles(request.user) & inventory_pilot_roles())


class IsInventoryApprover(BasePermission):
    message = "Seul le Directeur peut approuver ou rejeter un inventaire."

    def has_permission(self, request, view):
        return is_manager(request.user) or 'admin' in _roles(request.user)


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
            current = ArchiveInventaire.objects.filter(statut__in=(OPEN, PENDING)).first()
            if current:
                advice = (
                    "terminez-le ou annulez-le avant d'en démarrer un autre." if current.statut == OPEN
                    else "il attend la décision du Directeur."
                )
                raise InventoryConflict(
                    f"L'inventaire {current.code_archive} est déjà en cours : {advice}",
                    'INVENTAIRE_EN_COURS',
                )
            archive = ArchiveInventaire.objects.create(
                code_archive=code, id_responsable=str(user.id), observations=notes, requires_approval=True)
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
            purchase_price=material.prix_achat_unitaire,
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
        stocks = dict(Materiel.objects.filter(
            pk__in=[line.id_materiel_id for line in lines]).values_list('pk', 'quantite_stock'))
        for line in lines:
            line.quantite_nouveau_stock = counts[line.pk]
            line.stock_at_count = None if counts[line.pk] is None else stocks[line.id_materiel_id]
            line.calculer_difference()
        LigneArchiveInventaire.objects.bulk_update(
            lines, ['quantite_nouveau_stock', 'stock_at_count', 'difference', 'statut_difference'])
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


def gap_summary(lines):
    """Bilan des corrections : nombre d'articles et valeur au prix d'achat."""
    surplus = [line for line in lines if (line.correction or 0) > 0]
    shortage = [line for line in lines if (line.correction or 0) < 0]
    surplus_value = sum((line.correction_value or 0 for line in surplus), Decimal(0))
    shortage_value = -sum((line.correction_value or 0 for line in shortage), Decimal(0))
    return {
        'counted': sum(line.quantite_nouveau_stock is not None for line in lines),
        'surplus_count': len(surplus),
        'shortage_count': len(shortage),
        'surplus_value': surplus_value,
        'shortage_value': shortage_value,
        'net_value': surplus_value - shortage_value,
    }


def _names(lines, limit=5):
    names = ", ".join(line.nom_materiel for line in lines[:limit])
    return f"{names}..." if len(lines) > limit else names


def _amount(value):
    return f"{value:,.0f}".replace(",", " ") + " FCFA"


def _gap_report_body(archive, lines):
    summary = gap_summary(lines)
    gaps = [line for line in lines if line.difference or line.correction]
    body = (
        f"L'inventaire {archive.code_archive}, démarré le "
        f"{timezone.localtime(archive.date_creation):%d/%m/%Y à %H:%M}, attend votre décision "
        f"dans la page « Inventaires ».\n\n"
        f"Articles comptés : {summary['counted']}\n"
        f"Excédents : {summary['surplus_count']} ({_amount(summary['surplus_value'])})\n"
        f"Déficits : {summary['shortage_count']} ({_amount(summary['shortage_value'])})\n"
        f"Valeur nette : {_amount(summary['net_value'])}"
    )
    if gaps:
        body += "\n\nDétail (l'écart compare le comptage au stock figé ; la correction tient compte des mouvements " \
                "faits entre-temps) :\n" + "\n".join(
                    f"- {line.nom_materiel} ({line.code_materiel}) : stock figé {line.quantite_ancien_stock}, "
                    f"compté {line.quantite_nouveau_stock}, écart {line.difference:+d}, correction {line.correction:+d}"
                    for line in gaps
                )
    else:
        body += "\n\nAucun écart."
    if archive.observations:
        body += f"\n\nObservations : {archive.observations}"
    return body


def submit_inventory(archive_id, user):
    """Soumet le comptage au Directeur avec son rapport d'écart ; le stock ne change pas."""
    with atomic_etablissement():
        archive = lock_open_inventory(archive_id)
        lines = list(archive.lignes.all())
        uncounted = [line for line in lines if line.quantite_nouveau_stock is None]
        if not lines or uncounted:
            raise InventoryConflict(
                f"Articles non comptés : {len(uncounted)} ({_names(uncounted)}). "
                "Comptez-les avant de soumettre l'inventaire." if lines
                else "Cet inventaire ne contient aucun article.",
                'ARTICLES_NON_COMPTES',
            )
        archive.rapport_associe = create_incident_report(
            subject=f"Inventaire {archive.code_archive} : rapport d'écart",
            body=_gap_report_body(archive, lines),
            report_type=Rapport.TypeRapportChoices.INVENTAIRE,
            sender_id=str(user.id),
            archive=archive,
        )
        archive.statut = PENDING
        archive.requires_approval = True
        archive.submitted_at, archive.submitted_by = timezone.now(), str(user.id)
        archive.decided_at, archive.decided_by, archive.decision_comment = None, '', ''
        archive.save()
    return archive


def _lock_pending_inventory(archive_id):
    archive = ArchiveInventaire.objects.select_for_update().get(pk=archive_id)
    if archive.statut != PENDING:
        raise InventoryConflict(
            f"L'inventaire {archive.code_archive} n'attend pas de décision. Actualisez la page.",
            'INVENTAIRE_NON_SOUMIS',
        )
    return archive


def _record_decision(archive, user, comment, new_status):
    archive.statut = new_status
    archive.decided_at, archive.decided_by, archive.decision_comment = timezone.now(), str(user.id), comment
    if new_status == CLOSED:
        archive.date_termine = archive.decided_at
    archive.save()
    return archive


def approve_inventory(archive_id, user, comment=''):
    """Applique les corrections au stock et clôture l'inventaire, en une seule transaction."""
    with atomic_etablissement():
        archive = _lock_pending_inventory(archive_id)
        lines = {line.id_materiel_id: line for line in archive.lignes.all() if line.correction}
        # Verrouillés dans le même ordre que les livraisons et les sorties.
        materials = list(Materiel.objects.select_for_update().filter(pk__in=lines).order_by('pk'))
        impossible = []
        for material in materials:
            material.quantite_stock += lines[material.pk].correction
            if material.quantite_stock < 0 or not material.is_active:
                impossible.append(lines[material.pk])
        if impossible:
            raise InventoryConflict(
                f"Correction impossible pour : {_names(impossible)}. Le stock a baissé depuis le comptage ou "
                "l'article est désactivé. Rejetez l'inventaire pour faire recompter ces articles.",
                'CORRECTION_IMPOSSIBLE',
            )
        for material in materials:
            material.save(update_fields=['quantite_stock', 'date_derniere_modification'])
        return _record_decision(archive, user, comment, CLOSED)


def reject_inventory(archive_id, user, comment):
    """Rouvre l'inventaire avec ses quantités, pour correction ; le stock ne change pas."""
    with atomic_etablissement():
        return _record_decision(_lock_pending_inventory(archive_id), user, comment, OPEN)
