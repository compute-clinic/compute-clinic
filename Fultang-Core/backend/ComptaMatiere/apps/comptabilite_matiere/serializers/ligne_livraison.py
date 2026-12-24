from rest_framework import serializers
from apps.comptabilite_matiere.catalogue import inactive_message
from apps.comptabilite_matiere.models import LigneLivraison

class LigneLivraisonSerializer(serializers.ModelSerializer):
    class Meta:
        model = LigneLivraison
        fields = "__all__"

    def validate_materiel(self, material):
        if not material.is_active:
            raise serializers.ValidationError(inactive_message(material))
        return material
