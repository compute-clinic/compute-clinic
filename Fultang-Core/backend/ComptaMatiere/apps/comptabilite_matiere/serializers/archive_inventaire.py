"""
Serializers pour le modèle ArchiveInventaire.
"""
from rest_framework import serializers
from apps.comptabilite_matiere.models import ArchiveInventaire, LigneArchiveInventaire


class LigneArchiveInventaireSerializer(serializers.ModelSerializer):
    """Serializer pour le modèle LigneArchiveInventaire."""
    
    statut_difference_display = serializers.CharField(
        source='get_statut_difference_display',
        read_only=True
    )
    
    class Meta:
        model = LigneArchiveInventaire
        fields = [
            'id_ligne_archive',
            'id_archive',
            'id_materiel',
            'code_materiel',
            'nom_materiel',
            'prix_vente',
            'quantite_ancien_stock',
            'quantite_nouveau_stock',
            'difference',
            'statut_difference',
            'statut_difference_display',
        ]
        read_only_fields = ['id_ligne_archive', 'difference', 'statut_difference']


class ArchiveInventaireSerializer(serializers.ModelSerializer):
    """Serializer pour le modèle ArchiveInventaire."""
    
    statut_display = serializers.CharField(
        source='get_statut_display',
        read_only=True
    )
    responsable_id = serializers.CharField(source='id_responsable', read_only=True)
    lignes = LigneArchiveInventaireSerializer(many=True, read_only=True)
    
    class Meta:
        model = ArchiveInventaire
        fields = [
            'id_archive',
            'code_archive',
            'date_creation',
            'date_termine',
            'id_responsable',
            'responsable_id',
            'statut',
            'statut_display',
            'observations',
            'rapport_associe',
            'created_at',
            'lignes',
        ]
        read_only_fields = ['id_archive', 'created_at']


class ArchiveInventaireCreateSerializer(serializers.ModelSerializer):
    """Serializer pour la création d'ArchiveInventaire."""
    
    class Meta:
        model = ArchiveInventaire
        fields = [
            'id_archive',
            'code_archive',
            'id_responsable',
            'observations',
        ]
        read_only_fields = ['id_archive']


class InventoryStartSerializer(serializers.Serializer):
    """Démarrage d'un inventaire : le code et le responsable sont fixés par le serveur."""

    observations = serializers.CharField(required=False, allow_blank=True, default='', max_length=1000)


MAX_QUANTITY = 2147483647  # Limite de la colonne dans PostgreSQL


class InventoryLineSerializer(LigneArchiveInventaireSerializer):
    """Ligne de la feuille de comptage, avec le type et l'emplacement de l'article."""

    material_type = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()

    class Meta(LigneArchiveInventaireSerializer.Meta):
        fields = LigneArchiveInventaireSerializer.Meta.fields + ['material_type', 'location']

    def get_material_type(self, line):
        return 'DURABLE' if hasattr(line.id_materiel, 'materieldurable') else 'MEDICAL'

    def get_location(self, line):
        durable = getattr(line.id_materiel, 'materieldurable', None)
        return durable.localisation if durable else ''


class LigneArchiveInventaireUpdateSerializer(InventoryLineSerializer):
    """Seule la quantité comptée se modifie : le stock théorique reste figé (CM-S4-03)."""

    quantite_nouveau_stock = serializers.IntegerField(min_value=0, max_value=MAX_QUANTITY, allow_null=True)

    class Meta(InventoryLineSerializer.Meta):
        read_only_fields = [
            field for field in InventoryLineSerializer.Meta.fields if field != 'quantite_nouveau_stock'
        ]


class InventoryCountSerializer(serializers.Serializer):
    id_ligne_archive = serializers.IntegerField()
    quantite_nouveau_stock = serializers.IntegerField(min_value=0, max_value=MAX_QUANTITY, allow_null=True)


class InventoryCountsSerializer(serializers.Serializer):
    """Saisie en lot des quantités comptées."""

    updates = InventoryCountSerializer(many=True)
