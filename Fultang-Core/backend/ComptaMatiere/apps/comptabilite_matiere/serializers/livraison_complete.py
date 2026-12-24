"""Enregistrement d'une livraison en une seule fois, « tout ou rien » (CM-S3-02, BF-22, LIV-5).

Avant, l'interface créait d'abord chaque nouvel article au catalogue, puis la
livraison, puis une ligne par article : une requête par étape, sans transaction.
Si une étape échouait, les articles déjà créés restaient au catalogue avec un
stock de 0, et le stock déjà augmenté par les premières lignes n'était pas repris.

Ici, tout passe dans une seule transaction, sur la base de l'établissement :
- les nouveaux articles sont validés avec les mêmes règles que le catalogue, et
  créés seulement si toute la livraison est acceptée ;
- les articles existants sont verrouillés (select_for_update) ;
- le code, le nom, le type et le prix d'un article existant viennent du catalogue ;
- le stock n'augmente qu'à un seul endroit : LigneLivraison.save ;
- les articles non conformes donnent une sortie de rejet et un rapport (CM-S3-04).
"""
from django.db import IntegrityError
from rest_framework import serializers

from apps.comptabilite_matiere.catalogue import inactive_message
from apps.comptabilite_matiere.models import LigneLivraison, Livraison, Materiel
from apps.comptabilite_matiere.non_conformity import record_delivery_rejection
from core.tenant_routing.transactions import atomic_etablissement

from .livraison_sortie import LivraisonCreateSerializer
from .materiel import MaterielDurableCreateSerializer, MaterielMedicalCreateSerializer

MEDICAL = "MEDICAL"
DURABLE = "DURABLE"

NEW_MATERIAL_SERIALIZERS = {
    MEDICAL: MaterielMedicalCreateSerializer,
    DURABLE: MaterielDurableCreateSerializer,
}


def get_material_type(material):
    """Type d'un article du catalogue (même règle que pour les sorties)."""
    return MEDICAL if getattr(material, 'materielmedical', None) is not None else DURABLE


class DeliveryLineInputSerializer(serializers.Serializer):
    """Une ligne reçue : soit un article du catalogue, soit un nouvel article."""

    material_id = serializers.PrimaryKeyRelatedField(queryset=Materiel.objects.all(), required=False)
    material_type = serializers.ChoiceField(choices=[MEDICAL, DURABLE], required=False)
    new_material = serializers.DictField(required=False)
    quantite_conforme = serializers.IntegerField(min_value=0)
    quantite_non_conforme = serializers.IntegerField(min_value=0, default=0)
    date_peremption = serializers.DateField(required=False, allow_null=True, default=None)

    def validate(self, attrs):
        has_existing = 'material_id' in attrs
        has_new = 'new_material' in attrs
        if has_existing == has_new:
            raise serializers.ValidationError(
                "Indiquez soit un article du catalogue, soit un nouvel article."
            )
        if attrs['quantite_conforme'] + attrs['quantite_non_conforme'] == 0:
            raise serializers.ValidationError(
                "Au moins une quantité (conforme ou non conforme) doit être supérieure à 0."
            )
        if has_new:
            attrs['new_material_serializer'] = self._validate_new_material(attrs)
        return attrs

    @staticmethod
    def _validate_new_material(attrs):
        material_type = attrs.get('material_type')
        if material_type is None:
            raise serializers.ValidationError(
                {'material_type': "Le type d'un nouvel article est obligatoire."}
            )
        # Le stock de départ est toujours 0 : seule la ligne de livraison l'augmente.
        material_data = {**attrs['new_material'], 'quantite_stock': 0}
        material_serializer = NEW_MATERIAL_SERIALIZERS[material_type](data=material_data)
        if not material_serializer.is_valid():
            raise serializers.ValidationError({'new_material': material_serializer.errors})
        return material_serializer


class CompleteDeliverySerializer(LivraisonCreateSerializer):
    """En-tête de la livraison + liste des lignes ; création tout ou rien."""

    lines = DeliveryLineInputSerializer(many=True, write_only=True)

    class Meta(LivraisonCreateSerializer.Meta):
        # Le montant total n'est pas demandé : LigneLivraison.save le calcule.
        fields = [
            field for field in LivraisonCreateSerializer.Meta.fields if field != 'montant_total'
        ] + ['lines']

    def validate_lines(self, lines):
        if not lines:
            raise serializers.ValidationError("Une livraison doit contenir au moins un article.")
        seen_codes = set()
        for line in lines:
            material_serializer = line.get('new_material_serializer')
            if material_serializer is None:
                continue
            code = material_serializer.validated_data['code_materiel']
            if code in seen_codes:
                raise serializers.ValidationError(
                    f"Le code {code} est utilisé par deux nouveaux articles de cette livraison."
                )
            seen_codes.add(code)
        return lines

    def create(self, validated_data):
        lines = validated_data.pop('lines')
        request = self.context.get('request')
        author_id = validated_data.get('id_personnel_receptionnaire') or (
            str(request.user.id) if request is not None else ""
        )
        try:
            with atomic_etablissement():
                delivery, delivery_lines = self._create_delivery(validated_data, lines)
                record_delivery_rejection(delivery, delivery_lines, author_id)
                return delivery
        except IntegrityError:
            # Deux enregistrements simultanés du même numéro de bon ou du même code :
            # la base refuse le second, déjà entièrement annulé ici.
            raise serializers.ValidationError({
                'non_field_errors': [
                    "Le numéro de bon de livraison ou le code d'un nouvel article vient d'être "
                    "utilisé par un autre enregistrement. Rien n'a été enregistré."
                ]
            })

    @staticmethod
    def _create_delivery(header, lines):
        existing_ids = {line['material_id'].pk for line in lines if 'material_id' in line}
        # Ordre fixe des verrous : deux livraisons simultanées ne se bloquent pas l'une l'autre.
        locked_materials = {
            material.pk: material for material in
            Materiel.objects.select_for_update().filter(pk__in=existing_ids).order_by('pk')
        }
        inactive_materials = [m for m in locked_materials.values() if not m.is_active]
        if inactive_materials:
            raise serializers.ValidationError({'lines': [inactive_message(m) for m in inactive_materials]})
        delivery = Livraison.objects.create(montant_total=0, **header)
        delivery_lines = []
        for line in lines:
            if 'material_id' in line:
                # Même objet pour deux lignes du même article : le stock suit.
                material = locked_materials[line['material_id'].pk]
                material_type = get_material_type(material)
            else:
                material = line['new_material_serializer'].save()
                material_type = line['material_type']
            delivery_lines.append(LigneLivraison.objects.create(
                id_livraison=delivery,
                materiel=material,
                type_materiel=material_type,
                code_materiel=material.code_materiel,
                nom_materiel=material.nom_Materiel,
                quantite_conforme=line['quantite_conforme'],
                quantite_non_conforme=line['quantite_non_conforme'],
                prix_unitaire_achat=material.prix_achat_unitaire,
                date_peremption=line['date_peremption'],
            ))
        return delivery, delivery_lines
