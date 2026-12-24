"""Enregistrement d'une sortie et de toutes ses lignes en une seule fois (CM-S1-02, RG-CM-006).

Avant, l'interface créait l'en-tête de la sortie, puis une ligne par article,
puis réécrivait elle-même le stock de chaque article : une requête par étape,
sans transaction. Si un article échouait, la sortie restait à moitié
enregistrée, et le stock était décrémenté deux fois (une fois par
LigneSortie.save, une fois par l'écran).

Ici, tout passe dans une seule transaction, sur la base de l'établissement :
- les articles sont verrouillés (select_for_update) le temps de l'opération ;
- le stock est contrôlé pour le total demandé par article (deux lignes du même
  article comptent ensemble) ; s'il manque, rien n'est enregistré ;
- code, nom, type et prix sont lus dans le catalogue, pas recopiés de l'écran ;
- le stock ne baisse qu'à un seul endroit : LigneSortie.save.
"""
from collections import defaultdict

from rest_framework import serializers

from apps.comptabilite_matiere.catalogue import inactive_message
from apps.comptabilite_matiere.models import LigneSortie, Materiel, Sortie
from apps.comptabilite_matiere.non_conformity import report_defective_output
from core.tenant_routing.transactions import atomic_etablissement

from .livraison_sortie import SortieCreateSerializer


class LigneSortieSaisieSerializer(serializers.Serializer):
    id_materiel = serializers.PrimaryKeyRelatedField(queryset=Materiel.objects.all())
    quantite = serializers.IntegerField(min_value=1)


def type_et_prix(materiel):
    """Type de l'article et prix de la ligne : prix de vente pour un médicament, aucun pour un durable."""
    medical = getattr(materiel, 'materielmedical', None)
    if medical is not None:
        return LigneSortie.TypeMaterielChoices.MEDICAL, medical.prix_vente_unitaire
    return LigneSortie.TypeMaterielChoices.DURABLE, None


class SortieCompleteSerializer(SortieCreateSerializer):
    """En-tête de la sortie + liste des lignes ; création tout ou rien."""

    lignes = LigneSortieSaisieSerializer(many=True, write_only=True)

    class Meta(SortieCreateSerializer.Meta):
        fields = SortieCreateSerializer.Meta.fields + ['lignes']

    def validate_lignes(self, lignes):
        if not lignes:
            raise serializers.ValidationError("Une sortie doit contenir au moins un article.")
        return lignes

    def create(self, validated_data):
        lignes = validated_data.pop('lignes')
        demandes = defaultdict(int)
        for ligne in lignes:
            demandes[ligne['id_materiel'].pk] += ligne['quantite']

        with atomic_etablissement():
            # Ordre fixe des verrous : deux sorties simultanées ne se bloquent pas l'une l'autre.
            verrouilles = {
                m.pk: m for m in
                Materiel.objects.select_for_update().filter(pk__in=demandes).order_by('pk')
            }
            inactive_materials = [m for m in verrouilles.values() if not m.is_active]
            if inactive_materials:
                raise serializers.ValidationError({
                    'lignes': [inactive_message(m) for m in inactive_materials], 'code': 'ARTICLE_DESACTIVE',
                })
            manquants = [
                f"Stock insuffisant pour « {verrouilles[pk].nom_Materiel} » : "
                f"disponible {verrouilles[pk].quantite_stock}, demandé {quantite}."
                for pk, quantite in demandes.items()
                if verrouilles[pk].quantite_stock < quantite
            ]
            if manquants:
                raise serializers.ValidationError({'lignes': manquants, 'code': 'STOCK_INSUFFISANT'})

            sortie = Sortie.objects.create(**validated_data)
            for ligne in lignes:
                materiel = verrouilles[ligne['id_materiel'].pk]
                type_materiel, prix = type_et_prix(materiel)
                try:
                    LigneSortie.objects.create(
                        id_sortie=sortie,
                        id_materiel=materiel,  # même objet pour deux lignes du même article : le stock suit
                        code_materiel=materiel.code_materiel,
                        nom_materiel=materiel.nom_Materiel,
                        type_materiel=type_materiel,
                        quantite=ligne['quantite'],
                        prix_unitaire=prix,
                    )
                except ValueError as exc:  # garde-fou : LigneSortie.save refuse un stock insuffisant
                    raise serializers.ValidationError({'lignes': [str(exc)], 'code': 'STOCK_INSUFFISANT'})
            if sortie.motif_sortie == Sortie.MotifSortieChoices.DEFECTUEUX:
                report_defective_output(sortie)  # CM-S3-04, SOR-3
        return sortie
