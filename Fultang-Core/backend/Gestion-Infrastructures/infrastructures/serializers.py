from rest_framework import serializers
from config.personnel_client import noms_des_services, verifier_service
from .models import TypeBatiment, TypeSalle, Batiment, Etage, Salle


class TypeBatimentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeBatiment
        fields = '__all__'


class TypeSalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeSalle
        fields = '__all__'


class BatimentSerializer(serializers.ModelSerializer):
    type_nom = serializers.CharField(source='type.nom', read_only=True)

    class Meta:
        model = Batiment
        fields = '__all__'


class EtageSerializer(serializers.ModelSerializer):
    batiment_nom = serializers.CharField(source='batiment.nom', read_only=True)

    class Meta:
        model = Etage
        fields = '__all__'


class SalleSerializer(serializers.ModelSerializer):
    nb_places_total = serializers.IntegerField(source='capacite', required=False)
    service = serializers.IntegerField(source='service_id', required=False, allow_null=True)
    service_nom = serializers.SerializerMethodField()
    type_nom = serializers.CharField(source='type.nom', read_only=True)
    batiment_nom = serializers.CharField(source='etage.batiment.nom', read_only=True)
    etage_numero = serializers.IntegerField(source='etage.numero', read_only=True)
    nom = serializers.CharField(required=False)

    type = serializers.PrimaryKeyRelatedField(queryset=TypeSalle.objects.all(), required=False)
    etage = serializers.PrimaryKeyRelatedField(queryset=Etage.objects.all(), required=False)

    class Meta:
        model = Salle
        fields = [
            'id', 'nom', 'type', 'type_nom', 'numero', 'statut', 'etage',
            'etage_numero', 'batiment_nom',
            'tarif_journalier', 'nb_places_disponibles', 'nb_lits',
            'nb_places_total', 'service', 'service_nom',
        ]

    def _noms_des_services(self):
        # Une seule lecture au personnel pour toute une liste de salles : le
        # contexte est partagé par les salles d'une même réponse.
        if '_noms_des_services' not in self.context:
            self.context['_noms_des_services'] = noms_des_services(self.context.get('request'))
        return self.context['_noms_des_services']

    def get_service_nom(self, obj):
        if not obj.service_id:
            return "Non affecté"
        # Nom réel lu au personnel (IP-S1-06) ; « Service #n » seulement s'il ne répond pas.
        return self._noms_des_services().get(int(obj.service_id)) or f"Service #{obj.service_id}"

    def validate(self, attrs):
        if self.instance is None and attrs.get('capacite') is None:
            # Sans capacité, la base refusait la salle : erreur serveur (500) au lieu d'un message.
            raise serializers.ValidationError({"nb_places_total": ["La capacité (nombre de places) est obligatoire."]})
        if 'service_id' in attrs:
            verifier_service(self.context.get('request'), attrs['service_id'])
        capacite = attrs.get('capacite')
        if capacite is None and self.instance:
            capacite = self.instance.capacite
        nb_lits = attrs.get('nb_lits')
        if nb_lits is None and self.instance:
            nb_lits = self.instance.nb_lits
        dispo = attrs.get('nb_places_disponibles')
        if dispo is None and self.instance:
            dispo = self.instance.nb_places_disponibles

        if capacite is not None and nb_lits is not None and nb_lits > capacite:
            raise serializers.ValidationError(
                {"nb_lits": "Le nombre de lits ne peut pas dépasser la capacité totale."}
            )
        if capacite is not None and dispo is not None and dispo > capacite:
            raise serializers.ValidationError(
                {"nb_places_disponibles": "Les places disponibles ne peuvent pas dépasser la capacité."}
            )
        return attrs

    def create(self, validated_data):
        if 'type' not in validated_data:
            type_salle, _ = TypeSalle.objects.get_or_create(
                nom="Chambre d'hospitalisation",
                defaults={"description": "Chambre pour hospitalisation"},
            )
            validated_data['type'] = type_salle
        if 'etage' not in validated_data:
            type_bat, _ = TypeBatiment.objects.get_or_create(
                nom="Batiment Principal",
                defaults={"description": "Bâtiment principal de la clinique"},
            )
            batiment, _ = Batiment.objects.get_or_create(
                nom="Hôpital Central",
                defaults={"type": type_bat, "nb_etages": 5, "date_construction": "2020-01-01"},
            )
            etage, _ = Etage.objects.get_or_create(numero=1, batiment=batiment)
            validated_data['etage'] = etage
        if 'nom' not in validated_data:
            validated_data['nom'] = f"Chambre {validated_data.get('numero', '')}"

        if 'nb_places_disponibles' not in validated_data or validated_data['nb_places_disponibles'] is None:
            validated_data['nb_places_disponibles'] = validated_data.get('capacite', 1)

        if validated_data.get('nb_lits') is None:
            validated_data['nb_lits'] = validated_data.get('capacite', 1)

        return super().create(validated_data)

    def update(self, instance, validated_data):
        if validated_data.get('nb_lits') is None and 'capacite' in validated_data:
            validated_data.setdefault('nb_lits', validated_data['capacite'])
        return super().update(instance, validated_data)
