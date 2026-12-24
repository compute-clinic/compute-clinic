"""
Recalcule le stock de chaque matériel selon la règle métier :

    stock = Σ(quantite_conforme des lignes de livraison)
          − Σ(quantite des lignes de sortie, sauf les rejets de livraison)
          + Σ(corrections des inventaires clôturés)

Un rejet de livraison (sortie liée à sa livraison) n'est jamais entré en stock.

Certains historiques anciens ne permettent pas ce calcul ; l'article garde alors son stock
et la commande le signale :
- une sortie « Défectueux » antérieure à la migration 0017 peut être un rejet de livraison
  ou un vrai retrait du stock : rien ne permettait de les distinguer ;
- un inventaire clôturé avant la migration 0019 n'a pas gardé la correction appliquée.

Usage :
  python manage.py recompute_stock
  python manage.py recompute_stock --dry-run
  python manage.py recompute_stock --code MED-015
"""
from django.core.management.base import BaseCommand
from django.db import connections, transaction
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Sum

from core.tenant_routing.context import reset_tenant_context, set_tenant_context
from apps.comptabilite_matiere.models import (
    ArchiveInventaire,
    LigneArchiveInventaire,
    LigneLivraison,
    LigneSortie,
    Materiel,
    Sortie,
)

REJECTION_LINK_MIGRATION = ('comptabilite_matiere', '0017_sortie_source_delivery')


def rejection_link_date():
    """Date à partir de laquelle un rejet de livraison est toujours lié à sa livraison."""
    applied = MigrationRecorder(connections[Materiel.objects.db]).applied_migrations()
    migration = applied.get(REJECTION_LINK_MIGRATION)
    return migration.applied if migration else None


def ambiguous_history(material, link_date):
    """Raison pour laquelle le stock ne peut pas être recalculé, ou None."""
    old_defects = LigneSortie.objects.filter(
        id_materiel_id=material.pk,
        id_sortie__motif_sortie=Sortie.MotifSortieChoices.DEFECTUEUX,
        id_sortie__source_delivery__isnull=True,
    )
    if link_date is not None:
        old_defects = old_defects.filter(id_sortie__date_sortie__lt=link_date)
    if old_defects.exists():
        return "ancienne sortie « Défectueux »"
    if closed_inventory_lines(material).filter(stock_at_count__isnull=True).exists():
        return "ancien inventaire clôturé"
    return None


def closed_inventory_lines(material):
    return LigneArchiveInventaire.objects.filter(
        id_materiel_id=material.pk,
        id_archive__statut=ArchiveInventaire.StatutChoices.CLOTURE,
        quantite_nouveau_stock__isnull=False,
    )


class Command(BaseCommand):
    help = "Recalcule le stock des matériels (conforme reçu − sorties + corrections d'inventaire)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Affiche les changements sans les appliquer.")
        parser.add_argument("--code", type=str, default=None,
                            help="Ne traiter qu'un seul matériel (code_materiel).")

    def handle(self, *args, **options):
        # Hors requête HTTP, aucun établissement n'est fixé : le routeur refuserait tout accès
        # (AH-13, AH-26). Sans établissement, il route vers la base par défaut, qui est
        # celle de l'hôpital principal : les données de démonstration y vont.
        jeton = set_tenant_context(None)
        try:
            return self._executer(*args, **options)
        finally:
            reset_tenant_context(jeton)

    def _executer(self, *args, **options):
        dry_run = options["dry_run"]
        code = options["code"]

        materiels = Materiel.objects.all()
        if code:
            materiels = materiels.filter(code_materiel=code)

        changes = 0
        link_date = rejection_link_date()
        with transaction.atomic():
            for materiel in materiels.select_for_update().order_by('pk'):
                conforme = LigneLivraison.objects.filter(
                    materiel_id=materiel.pk
                ).aggregate(s=Sum("quantite_conforme"))["s"] or 0

                sorties = LigneSortie.objects.filter(
                    id_materiel_id=materiel.pk
                ).filter(
                    id_sortie__source_delivery__isnull=True
                ).aggregate(s=Sum("quantite"))["s"] or 0

                # Un matériel jamais livré (ex. stock initial de démo saisi
                # directement) et sans sortie garde sa valeur actuelle.
                if conforme == 0 and not LigneLivraison.objects.filter(materiel_id=materiel.pk).exists():
                    continue

                reason = ambiguous_history(materiel, link_date)
                if reason:
                    self.stdout.write(self.style.WARNING(
                        f"  {materiel.code_materiel} ({materiel.nom_Materiel}): non recalculé, {reason}."))
                    continue

                corrections = sum(line.correction for line in closed_inventory_lines(materiel))
                nouveau = conforme - sorties + corrections
                if nouveau < 0:
                    nouveau = 0

                if nouveau != materiel.quantite_stock:
                    self.stdout.write(
                        f"  {materiel.code_materiel} ({materiel.nom_Materiel}): "
                        f"{materiel.quantite_stock} → {nouveau} "
                        f"[conforme={conforme}, sorties={sorties}, inventaires={corrections:+d}]"
                    )
                    changes += 1
                    if not dry_run:
                        materiel.quantite_stock = nouveau
                        materiel.save(update_fields=["quantite_stock"])

            if dry_run:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING(f"Dry-run : {changes} matériel(s) à corriger."))
            else:
                self.stdout.write(self.style.SUCCESS(f"Terminé : {changes} matériel(s) corrigé(s)."))
