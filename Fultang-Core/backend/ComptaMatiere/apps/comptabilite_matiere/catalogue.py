"""Gestion du catalogue (CM-S4-01, CAT-1).

- Seuls le comptable matière et l'administrateur créent, modifient, désactivent ou
  suppriment un article.
- Le stock ne se change pas depuis la fiche (RG-CM-05) : un article est créé avec un stock
  de 0. Seule exception, conservée pour les écrans de la pharmacie (vente et inventaire) :
  une requête PATCH qui ne contient que « quantite_stock ».
- Un article qui a encore du stock ne peut pas être désactivé ; un article désactivé ne
  peut être ni reçu ni sorti.
- Un article qui a des mouvements (livraison, sortie, inventaire) ne peut pas être supprimé.
"""
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response

from core.tenant_routing.transactions import atomic_etablissement

from .models import LigneArchiveInventaire, LigneLivraison, LigneSortie

# « ComptableMatiere » est le rôle envoyé par la Gateway ; « compta_matiere » est celui des réglages.
CATALOGUE_ROLES = {'comptablematiere', 'compta_matiere', 'admin'}


class CatalogueConflict(APIException):
    """Action impossible dans l'état actuel de l'article."""

    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message, code):
        super().__init__({'detail': message, 'code': code})


def can_manage_catalogue(user):
    roles = {str(role).strip().lower() for role in getattr(user, 'roles', None) or []}
    return bool(roles & CATALOGUE_ROLES)


def inactive_message(material):
    return (f"« {material.nom_Materiel} » ({material.code_materiel}) est désactivé : "
            "réactivez-le dans le catalogue avant de l'utiliser.")


def has_movements(material):
    return (
        LigneLivraison.objects.filter(materiel_id=material.pk).exists()
        or LigneSortie.objects.filter(id_materiel_id=material.pk).exists()
        or LigneArchiveInventaire.objects.filter(id_materiel_id=material.pk).exists()
    )


class CatalogueManagementMixin:
    """Règles communes aux vues des articles (base, médicaux, durables)."""

    def _require_manager(self):
        if not can_manage_catalogue(self.request.user):
            raise PermissionDenied("Seuls le comptable matière et l'administrateur peuvent gérer le catalogue.")

    def _get_locked_material(self):
        """Article verrouillé : la fiche n'écrase pas un stock changé au même moment."""
        self.queryset = self.queryset.select_for_update()
        return self.get_object()

    def _read_response(self, material):
        return Response(type(self).read_serializer_class(material, context=self.get_serializer_context()).data)

    def create(self, request, *args, **kwargs):
        self._require_manager()
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(quantite_stock=0)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        stock_only = partial and set(request.data) == {'quantite_stock'}
        if not stock_only:
            self._require_manager()
        with atomic_etablissement():
            material = self._get_locked_material()
            serializer = self.get_serializer(material, data=request.data, partial=partial)
            serializer.is_valid(raise_exception=True)
            new_stock = serializer.validated_data.get('quantite_stock', material.quantite_stock)
            if new_stock != material.quantite_stock:
                if not stock_only:
                    raise ValidationError({'quantite_stock': [
                        "Le stock ne se modifie pas depuis la fiche : passez par une livraison, "
                        "une sortie ou un inventaire."
                    ]})
                if not material.is_active:
                    raise CatalogueConflict(inactive_message(material), 'ARTICLE_DESACTIVE')
            serializer.save()
        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):
        self._require_manager()
        with atomic_etablissement():
            material = self._get_locked_material()
            movements_error = CatalogueConflict(
                f"« {material.nom_Materiel} » a déjà des mouvements (livraison, sortie ou inventaire) : "
                "il ne peut pas être supprimé. Vous pouvez le désactiver.",
                'ARTICLE_AVEC_MOUVEMENTS',
            )
            if has_movements(material):
                raise movements_error
            if material.quantite_stock != 0:
                raise CatalogueConflict(
                    f"« {material.nom_Materiel} » a encore {material.quantite_stock} en stock : "
                    "il ne peut pas être supprimé.",
                    'ARTICLE_EN_STOCK',
                )
            try:
                material.delete()
            except ProtectedError:
                raise movements_error
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'], url_path='desactiver')
    def deactivate(self, request, pk=None):
        """Endpoint : POST /api/compta_matiere/<articles>/{id}/desactiver/"""
        self._require_manager()
        with atomic_etablissement():
            material = self._get_locked_material()
            if material.quantite_stock != 0:
                raise CatalogueConflict(
                    f"« {material.nom_Materiel} » a encore {material.quantite_stock} en stock : "
                    "sortez ce stock avant de désactiver l'article.",
                    'ARTICLE_EN_STOCK',
                )
            material.is_active = False
            material.save(update_fields=['is_active', 'date_derniere_modification'])
        return self._read_response(material)

    @action(detail=True, methods=['post'], url_path='reactiver')
    def reactivate(self, request, pk=None):
        """Endpoint : POST /api/compta_matiere/<articles>/{id}/reactiver/"""
        self._require_manager()
        with atomic_etablissement():
            material = self._get_locked_material()
            material.is_active = True
            material.save(update_fields=['is_active', 'date_derniere_modification'])
        return self._read_response(material)
