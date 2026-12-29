from rest_framework import serializers

from config.personnel_client import noms_des_services, verifier_service
from .lits import ajuster_nombre_de_lits, atomique
from .models import (
    Batiment, Etage, EtatLit, Lit, Salle, StatutBatiment, TypeBatiment, TypeSalle, libelle_etage,
)


class TypeBatimentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeBatiment
        fields = '__all__'


class TypeSalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeSalle
        fields = '__all__'


def avec_transaction(methode):
    """Méthode exécutée dans une transaction de la base de l'établissement (voir lits.atomique)."""
    def enveloppe(*args, **kwargs):
        with atomique():
            return methode(*args, **kwargs)
    enveloppe.__name__ = methode.__name__
    return enveloppe


def prochain_code_batiment():
    pris = set(Batiment.objects.values_list('code', flat=True))
    alphabet = [chr(c) for c in range(ord('A'), ord('Z') + 1)]
    for code in alphabet + [a + b for a in alphabet for b in alphabet]:
        if code not in pris:
            return code
    return ''


class BatimentSerializer(serializers.ModelSerializer):
    """Demande de bâtiment (administrateur) ; le directeur la valide ou la rejette (actions dédiées)."""
    type_nom = serializers.CharField(source='type.nom', read_only=True)
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)
    nb_etages_crees = serializers.SerializerMethodField()
    code = serializers.CharField(required=False, allow_blank=True, max_length=10)

    class Meta:
        model = Batiment
        fields = ['id', 'nom', 'code', 'type', 'type_nom', 'nb_etages', 'nb_etages_crees', 'date_construction',
                  'responsable_id', 'statut', 'statut_libelle', 'demande_par_id', 'date_demande',
                  'decide_par_id', 'date_decision', 'motif_rejet']
        read_only_fields = ['statut', 'demande_par_id', 'date_demande', 'decide_par_id', 'date_decision',
                            'motif_rejet']

    def get_nb_etages_crees(self, obj):
        return obj.etages.count()

    def validate_code(self, valeur):
        valeur = (valeur or '').strip().upper()
        if valeur and Batiment.objects.filter(code=valeur).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError(f"Le code « {valeur} » est déjà pris par un autre bâtiment.")
        return valeur

    def validate_nb_etages(self, valeur):
        if valeur is None or valeur < 1:
            raise serializers.ValidationError("Un bâtiment a au moins un niveau (le rez-de-chaussée).")
        if valeur > 60:
            raise serializers.ValidationError("Nombre de niveaux invraisemblable.")
        return valeur

    def validate(self, attrs):
        instance = self.instance
        if instance is not None and instance.statut == StatutBatiment.VALIDE:
            if 'nb_etages' in attrs and attrs['nb_etages'] < instance.etages.count():
                raise serializers.ValidationError({'nb_etages': [
                    "Le bâtiment a déjà plus d'étages : supprimez d'abord les étages vides."]})
            if 'code' in attrs and attrs['code'] != instance.code and Salle.objects.filter(
                    etage__batiment=instance).exists():
                raise serializers.ValidationError({'code': [
                    "Le code d'un bâtiment validé qui a des salles ne change pas (il figure dans leur numéro)."]})
        if instance is not None and instance.statut == StatutBatiment.HORS_SERVICE:
            raise serializers.ValidationError("Un bâtiment hors service ne se modifie plus.")
        return attrs

    def create(self, validated_data):
        if not validated_data.get('code'):
            validated_data['code'] = prochain_code_batiment()
        return super().create(validated_data)

    @avec_transaction
    def update(self, instance, validated_data):
        rejete = instance.statut == StatutBatiment.REJETE
        batiment = super().update(instance, validated_data)
        if rejete:
            # Corriger une demande rejetée la renvoie au directeur.
            batiment.statut = StatutBatiment.DEMANDE
            batiment.motif_rejet = ''
            batiment.save(update_fields=['statut', 'motif_rejet'])
        if batiment.statut == StatutBatiment.VALIDE:
            creer_etages_manquants(batiment)
        return batiment


def creer_etages_manquants(batiment):
    """Un bâtiment de n niveaux a ses étages 0 (rez-de-chaussée) à n-1."""
    existants = set(batiment.etages.values_list('numero', flat=True))
    Etage.objects.bulk_create([
        Etage(batiment=batiment, numero=n, nom=libelle_etage(n))
        for n in range(batiment.nb_etages) if n not in existants
    ])


class EtageSerializer(serializers.ModelSerializer):
    batiment_nom = serializers.CharField(source='batiment.nom', read_only=True)
    batiment_code = serializers.CharField(source='batiment.code', read_only=True)
    nom = serializers.CharField(required=False, allow_blank=True)
    nb_salles = serializers.SerializerMethodField()

    class Meta:
        model = Etage
        fields = ['id', 'numero', 'nom', 'batiment', 'batiment_nom', 'batiment_code', 'nb_salles']
        validators = []  # unicité expliquée dans validate()

    def get_nb_salles(self, obj):
        return obj.salles.count()

    def validate(self, attrs):
        batiment = attrs.get('batiment', getattr(self.instance, 'batiment', None))
        numero = attrs.get('numero', getattr(self.instance, 'numero', None))
        if batiment is None:
            raise serializers.ValidationError({'batiment': ["Choisissez le bâtiment."]})
        if batiment.statut != StatutBatiment.VALIDE:
            raise serializers.ValidationError({'batiment': [
                f"Le bâtiment « {batiment.nom} » n'est pas validé par le directeur "
                f"({batiment.get_statut_display().lower()})."]})
        doublon = Etage.objects.filter(batiment=batiment, numero=numero).exclude(pk=getattr(self.instance, 'pk', None))
        if doublon.exists():
            raise serializers.ValidationError({'numero': [
                f"Le bâtiment « {batiment.nom} » a déjà un {libelle_etage(numero).lower()}."]})
        if self.instance is not None and 'numero' in attrs and attrs['numero'] != self.instance.numero \
                and self.instance.salles.exists():
            raise serializers.ValidationError({'numero': [
                "Cet étage a des salles : son numéro (qui figure dans leur numéro) ne change pas."]})
        return attrs

    @avec_transaction
    def create(self, validated_data):
        etage = super().create(validated_data)
        batiment = etage.batiment
        if etage.numero >= batiment.nb_etages:
            batiment.nb_etages = etage.numero + 1
            batiment.save(update_fields=['nb_etages'])
        return etage


def prochain_numero_de_salle(etage):
    pris = set(etage.salles.values_list('numero', flat=True))
    rang = 1
    while f"{etage.numero}{rang:02d}" in pris:
        rang += 1
    return f"{etage.numero}{rang:02d}"


class LitSerializer(serializers.ModelSerializer):
    etat_libelle = serializers.CharField(source='get_etat_display', read_only=True)
    salle_code = serializers.CharField(source='salle.code', read_only=True)
    salle_nom = serializers.CharField(source='salle.nom', read_only=True)
    service = serializers.IntegerField(source='salle.service_id', read_only=True)
    libelle = serializers.SerializerMethodField()

    class Meta:
        model = Lit
        fields = ['id', 'salle', 'salle_code', 'salle_nom', 'service', 'numero', 'libelle', 'etat', 'etat_libelle',
                  'hospitalisation_id', 'patient_id', 'date_occupation']
        read_only_fields = ['salle', 'numero', 'hospitalisation_id', 'patient_id', 'date_occupation']

    def get_libelle(self, obj):
        return f"Lit {obj.numero}"

    def validate_etat(self, valeur):
        if valeur == EtatLit.OCCUPE:
            raise serializers.ValidationError("Un lit s'occupe par l'affectation d'une hospitalisation.")
        if self.instance is not None and self.instance.etat == EtatLit.OCCUPE:
            raise serializers.ValidationError("Ce lit est occupé : il se libère à la sortie du patient.")
        return valeur


class SalleSerializer(serializers.ModelSerializer):
    nb_places_total = serializers.IntegerField(source='capacite', required=False)
    service = serializers.IntegerField(source='service_id', required=False, allow_null=True)
    service_nom = serializers.SerializerMethodField()
    type_nom = serializers.CharField(source='type.nom', read_only=True)
    batiment = serializers.IntegerField(source='etage.batiment_id', read_only=True)
    batiment_nom = serializers.CharField(source='etage.batiment.nom', read_only=True)
    etage_numero = serializers.IntegerField(source='etage.numero', read_only=True)
    etage_nom = serializers.CharField(source='etage.nom', read_only=True)
    code = serializers.CharField(read_only=True)
    nom = serializers.CharField(required=False, allow_blank=True)
    numero = serializers.CharField(read_only=True)
    nb_lits_libres = serializers.SerializerMethodField()
    lits = serializers.SerializerMethodField()

    type = serializers.PrimaryKeyRelatedField(queryset=TypeSalle.objects.all(), required=False)
    etage = serializers.PrimaryKeyRelatedField(queryset=Etage.objects.select_related('batiment'), required=False)

    class Meta:
        model = Salle
        fields = [
            'id', 'code', 'nom', 'type', 'type_nom', 'numero', 'statut', 'etage',
            'etage_numero', 'etage_nom', 'batiment', 'batiment_nom',
            'tarif_journalier', 'nb_places_disponibles', 'nb_lits', 'nb_lits_libres', 'lits',
            'nb_places_total', 'service', 'service_nom',
        ]
        read_only_fields = ['nb_places_disponibles']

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

    def get_nb_lits_libres(self, obj):
        return sum(1 for lit in obj.lits.all() if lit.etat == EtatLit.LIBRE)

    def get_lits(self, obj):
        return [{'id': lit.id, 'numero': lit.numero, 'etat': lit.etat, 'etat_libelle': lit.get_etat_display(),
                 'hospitalisation_id': lit.hospitalisation_id or None}
                for lit in obj.lits.all()]

    def validate(self, attrs):
        instance = self.instance
        if instance is None and attrs.get('capacite') is None:
            # Sans capacité, la base refusait la salle : erreur serveur (500) au lieu d'un message.
            raise serializers.ValidationError({"nb_places_total": ["La capacité (nombre de places) est obligatoire."]})
        etage = attrs.get('etage', getattr(instance, 'etage', None))
        if etage is None:
            raise serializers.ValidationError({'etage': ["Choisissez le bâtiment et l'étage de la salle."]})
        if 'etage' in attrs and etage.batiment.statut != StatutBatiment.VALIDE:
            raise serializers.ValidationError({'etage': [
                f"Le bâtiment « {etage.batiment.nom} » n'est pas validé par le directeur."]})
        if instance is not None and 'etage' in attrs and attrs['etage'] != instance.etage \
                and instance.lits.filter(etat=EtatLit.OCCUPE).exists():
            raise serializers.ValidationError({'etage': ["Une salle dont un lit est occupé ne change pas d'étage."]})
        if 'service_id' in attrs:
            verifier_service(self.context.get('request'), attrs['service_id'])
        capacite = attrs.get('capacite', getattr(instance, 'capacite', None))
        if capacite is not None and capacite < 1:
            raise serializers.ValidationError({"nb_places_total": ["La capacité est d'au moins une place."]})
        nb_lits = attrs.get('nb_lits', getattr(instance, 'nb_lits', None))
        if capacite is not None and nb_lits is not None and nb_lits > capacite:
            raise serializers.ValidationError(
                {"nb_lits": ["Le nombre de lits ne peut pas dépasser la capacité totale."]})
        if nb_lits is not None and nb_lits < 0:
            raise serializers.ValidationError({"nb_lits": ["Nombre de lits négatif."]})
        return attrs

    @avec_transaction
    def create(self, validated_data):
        if 'type' not in validated_data:
            type_salle, _ = TypeSalle.objects.get_or_create(
                nom="Chambre d'hospitalisation",
                defaults={"description": "Chambre pour hospitalisation"},
            )
            validated_data['type'] = type_salle
        etage = validated_data['etage']
        validated_data['numero'] = prochain_numero_de_salle(etage)
        if not validated_data.get('nom'):
            validated_data['nom'] = f"Salle {validated_data['numero']}"
        if validated_data.get('nb_lits') is None:
            validated_data['nb_lits'] = validated_data.get('capacite', 1)
        salle = super().create(validated_data)
        ajuster_nombre_de_lits(salle, salle.nb_lits)
        return salle

    @avec_transaction
    def update(self, instance, validated_data):
        ancien_etage = instance.etage_id
        if validated_data.get('nb_lits') is None and 'capacite' in validated_data and instance.nb_lits is None:
            validated_data['nb_lits'] = validated_data['capacite']
        if 'nom' in validated_data and not validated_data['nom']:
            validated_data['nom'] = f"Salle {instance.numero}"
        salle = super().update(instance, validated_data)
        if salle.etage_id != ancien_etage:
            salle.numero = prochain_numero_de_salle(salle.etage)
            salle.save(update_fields=['numero'])
        if 'nb_lits' in validated_data or 'capacite' in validated_data:
            ajuster_nombre_de_lits(salle, salle.nb_lits)
        return salle
