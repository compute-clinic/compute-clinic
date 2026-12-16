"""
Serializers pour le modèle LigneBesoin.

Sprint 2 (BES-4, DA-1) : une ligne peut désigner un article du catalogue
(`id_materiel`). Le nom et le prix d'achat viennent alors du catalogue, pas de
l'écran. Tant que le drapeau BESOIN_CATALOGUE_OBLIGATOIRE est éteint, l'ancien
formulaire (nom libre) continue de fonctionner.
"""
from django.conf import settings
from rest_framework import serializers
from apps.comptabilite_matiere.models import Besoin, LigneBesoin


class LigneBesoinSerializer(serializers.ModelSerializer):
    """Serializer pour le modèle LigneBesoin."""

    priorite_display = serializers.CharField(
        source='get_priorite_display',
        read_only=True
    )
    code_materiel = serializers.CharField(source='id_materiel.code_materiel', read_only=True, default=None)
    stock_actuel = serializers.IntegerField(source='id_materiel.quantite_stock', read_only=True, default=None)

    class Meta:
        model = LigneBesoin
        fields = [
            'id_ligne_besoin',
            'id_besoin',
            'id_materiel',
            'code_materiel',
            'stock_actuel',
            'materiel_nom',
            'quantite_demandee',
            'prix_unitaire_estime',
            'priorite',
            'priorite_display',
            'description_justification',
            'quantite_accordee',
        ]
        read_only_fields = ['id_ligne_besoin', 'prix_unitaire_estime']

    def validate(self, attrs):
        return _completer_depuis_catalogue(self, attrs)


class LigneBesoinCreateSerializer(serializers.ModelSerializer):
    """Serializer pour la création de LigneBesoin."""

    materiel_nom = serializers.CharField(max_length=150, required=False, allow_blank=True)

    class Meta:
        model = LigneBesoin
        fields = [
            'id_besoin',
            'id_materiel',
            'materiel_nom',
            'quantite_demandee',
            'priorite',
            'description_justification',
        ]

    def validate(self, attrs):
        return _completer_depuis_catalogue(self, attrs)


def _completer_depuis_catalogue(serializer, attrs):
    instance = serializer.instance
    besoin = attrs.get('id_besoin') or (instance.id_besoin if instance else None)
    if besoin is not None and besoin.statut != Besoin.StatutChoices.NON_TRAITE and (
        instance is None or 'quantite_demandee' in attrs or 'id_materiel' in attrs
    ):
        raise serializers.ValidationError(
            "Les articles d'un besoin ne se modifient plus une fois le besoin examiné."
        )

    materiel = attrs.get('id_materiel', instance.id_materiel if instance else None)
    if materiel is not None:
        attrs['materiel_nom'] = materiel.nom_Materiel[:150]
        attrs['prix_unitaire_estime'] = materiel.prix_achat_unitaire
    elif getattr(settings, 'BESOIN_CATALOGUE_OBLIGATOIRE', False):
        raise serializers.ValidationError(
            {'id_materiel': ["Choisissez un article du catalogue."]}
        )
    elif not (attrs.get('materiel_nom') or (instance.materiel_nom if instance else '')).strip():
        raise serializers.ValidationError({'materiel_nom': ["Le nom du matériel est requis."]})
    return attrs
