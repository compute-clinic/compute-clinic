"""
ViewSets pour les modèles ArchiveInventaire et LigneArchiveInventaire.
"""
from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from core.permissions import HasFunctionalServiceEnabled
from core.tenant_routing.transactions import atomic_etablissement
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from apps.comptabilite_matiere.inventory import (
    InventoryConflict,
    IsInventoryApprover,
    IsInventoryPilotOrReadOnly,
    approve_inventory,
    cancel_inventory,
    lock_open_inventory,
    reject_inventory,
    save_counts,
    start_inventory,
    submit_inventory,
)
from apps.comptabilite_matiere.models import (
    ArchiveInventaire,
    LigneArchiveInventaire,
    Materiel,
)
from apps.comptabilite_matiere.serializers import (
    ArchiveInventaireSerializer,
    ArchiveInventaireCreateSerializer,
    InventoryApprovalSerializer,
    InventoryCountsSerializer,
    InventoryLineSerializer,
    InventoryRejectionSerializer,
    InventoryStartSerializer,
    LigneArchiveInventaireSerializer,
    LigneArchiveInventaireUpdateSerializer,
)


APPROVAL_PERMISSIONS = [
    IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_MATIERE'), IsInventoryApprover,
]


class ArchiveInventaireViewSet(viewsets.ModelViewSet):
    """
    ViewSet pour les opérations CRUD sur ArchiveInventaire.
    """
    permission_classes = [
        IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_MATIERE'), IsInventoryPilotOrReadOnly,
    ]
    queryset = ArchiveInventaire.objects.all()
    serializer_class = ArchiveInventaireSerializer
    pagination_class = None  # Désactiver la pagination
    
    def get_serializer_class(self):
        if self.action == 'create':
            return ArchiveInventaireCreateSerializer
        return ArchiveInventaireSerializer
    
    def get_queryset(self):
        """Filtre les archives par statut si spécifié."""
        queryset = ArchiveInventaire.objects.select_related(
            'rapport_associe'
        ).prefetch_related('lignes')
        
        statut = self.request.query_params.get('statut', None)
        if statut:
            queryset = queryset.filter(statut=statut)
        return queryset
    
    @action(detail=False, methods=['post'], url_path='demarrer')
    def start(self, request):
        """Endpoint : POST /api/compta_matiere/archives-inventaire/demarrer/"""
        serializer = InventoryStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        archive = start_inventory(request.user, serializer.validated_data['observations'])
        return Response(ArchiveInventaireSerializer(archive).data, status=status.HTTP_201_CREATED)
    
    @action(detail=True, methods=['post'], url_path='annuler')
    def cancel(self, request, pk=None):
        """Endpoint : POST /api/compta_matiere/archives-inventaire/{id}/annuler/"""
        return Response(ArchiveInventaireSerializer(cancel_inventory(self.get_object())).data)
    
    def perform_destroy(self, instance):
        """Un inventaire soumis ou clôturé est conservé avec son rapport d'écart."""
        with atomic_etablissement():
            archive = ArchiveInventaire.objects.select_for_update().get(pk=instance.pk)
            if archive.statut in (ArchiveInventaire.StatutChoices.A_VALIDER, ArchiveInventaire.StatutChoices.CLOTURE):
                raise InventoryConflict(
                    f"L'inventaire {archive.code_archive} est archivé : il ne peut pas être supprimé.",
                    'INVENTAIRE_ARCHIVE',
                )
            instance.delete()
    
    @action(detail=True, methods=['post'], url_path='soumettre')
    def submit(self, request, pk=None):
        """Endpoint : POST /api/compta_matiere/archives-inventaire/{id}/soumettre/"""
        return Response(ArchiveInventaireSerializer(submit_inventory(self.get_object().pk, request.user)).data)
    
    @action(detail=True, methods=['post'], url_path='approuver', permission_classes=APPROVAL_PERMISSIONS)
    def approve(self, request, pk=None):
        """Endpoint : POST /api/compta_matiere/archives-inventaire/{id}/approuver/"""
        serializer = InventoryApprovalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        archive = approve_inventory(self.get_object().pk, request.user, serializer.validated_data['comment'])
        return Response(ArchiveInventaireSerializer(archive).data)
    
    @action(detail=True, methods=['post'], url_path='rejeter', permission_classes=APPROVAL_PERMISSIONS)
    def reject(self, request, pk=None):
        """Endpoint : POST /api/compta_matiere/archives-inventaire/{id}/rejeter/"""
        serializer = InventoryRejectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        archive = reject_inventory(self.get_object().pk, request.user, serializer.validated_data['comment'])
        return Response(ArchiveInventaireSerializer(archive).data)
    
    @action(detail=True, methods=['post'])
    def terminer(self, request, pk=None):
        """Termine un inventaire de la pharmacie (les autres passent par la Direction)."""
        archive = self.get_object()
        if archive.requires_approval:
            raise InventoryConflict(
                "Cet inventaire doit être soumis au Directeur : le stock change après son accord.",
                'VALIDATION_REQUISE',
            )
        if archive.statut != ArchiveInventaire.StatutChoices.OUVERT:
            return Response(
                {'error': 'L\'inventaire n\'est pas ouvert.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        archive.terminer()
        return Response(ArchiveInventaireSerializer(archive).data)
    
    @action(detail=True, methods=['get'])
    def ancien_stock(self, request, pk=None):
        """Retourne l'ancien stock de l'archive."""
        archive = self.get_object()
        lignes = archive.lignes.all()
        data = [
            {
                'code_materiel': l.code_materiel,
                'nom_materiel': l.nom_materiel,
                'quantite': l.quantite_ancien_stock,
            }
            for l in lignes
        ]
        return Response(data)
    
    @action(detail=True, methods=['get'])
    def nouveau_stock(self, request, pk=None):
        """Retourne le nouveau stock de l'archive."""
        archive = self.get_object()
        lignes = archive.lignes.filter(quantite_nouveau_stock__isnull=False)
        data = [
            {
                'code_materiel': l.code_materiel,
                'nom_materiel': l.nom_materiel,
                'quantite': l.quantite_nouveau_stock,
            }
            for l in lignes
        ]
        return Response(data)
    
    @action(detail=True, methods=['get'])
    def differences(self, request, pk=None):
        """Retourne les différences de l'archive."""
        archive = self.get_object()
        lignes = archive.lignes.filter(difference__isnull=False)
        data = [
            {
                'code_materiel': l.code_materiel,
                'nom_materiel': l.nom_materiel,
                'ancien_stock': l.quantite_ancien_stock,
                'nouveau_stock': l.quantite_nouveau_stock,
                'difference': l.difference,
                'statut': l.get_statut_difference_display(),
            }
            for l in lignes
        ]
        return Response(data)
    
    @action(detail=False, methods=['get'])
    def recent(self, request):
        """Retourne les archives récentes."""
        archives = ArchiveInventaire.objects.order_by('-date_creation')[:10]
        return Response(ArchiveInventaireSerializer(archives, many=True).data)


class LigneArchiveInventaireViewSet(viewsets.ModelViewSet):
    """
    ViewSet pour les opérations CRUD sur LigneArchiveInventaire.
    """
    permission_classes = [
        IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_MATIERE'), IsInventoryPilotOrReadOnly,
    ]
    queryset = LigneArchiveInventaire.objects.all()
    serializer_class = InventoryLineSerializer
    pagination_class = None  # Désactiver la pagination
    
    def get_serializer_class(self):
        if self.action in ('update', 'partial_update'):
            return LigneArchiveInventaireUpdateSerializer
        return InventoryLineSerializer
    
    def perform_create(self, serializer):
        """Le stock théorique est celui de l'article, pas celui envoyé par l'écran."""
        with atomic_etablissement():
            lock_open_inventory(serializer.validated_data['id_archive'].pk)
            material = Materiel.objects.get(pk=serializer.validated_data['id_materiel'].pk)
            serializer.save(
                quantite_ancien_stock=material.quantite_stock, purchase_price=material.prix_achat_unitaire)
    
    def perform_update(self, serializer):
        with atomic_etablissement():
            lock_open_inventory(serializer.instance.id_archive_id)
            material = Materiel.objects.get(pk=serializer.instance.id_materiel_id)
            counted = serializer.validated_data.get('quantite_nouveau_stock') is not None
            serializer.save(stock_at_count=material.quantite_stock if counted else None)
    
    def perform_destroy(self, instance):
        with atomic_etablissement():
            lock_open_inventory(instance.id_archive_id)
            instance.delete()
    
    def get_queryset(self):
        """Filtre les lignes par archive si spécifié."""
        queryset = LigneArchiveInventaire.objects.select_related(
            'id_archive', 'id_materiel__materieldurable'
        )
        archive_id = self.request.query_params.get('archive', None)
        if archive_id:
            queryset = queryset.filter(id_archive=archive_id)
        return queryset
    
    @action(detail=False, methods=['put'])
    def batch_update(self, request):
        """Saisie en lot des quantités comptées : toutes ou aucune."""
        serializer = InventoryCountsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated_lines = save_counts({
            update['id_ligne_archive']: update['quantite_nouveau_stock']
            for update in serializer.validated_data['updates']
        })
        return Response({
            'message': f'{len(updated_lines)} lignes mises à jour.',
            'updated_ids': updated_lines,
        })
