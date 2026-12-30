from rest_framework import serializers

from config.personnel_client import noms_des_services, verifier_service
from .lits import ajuster_nombre_de_lits, atomique
from .models import (
    AccueilSalle, Batiment, Etage, EtatLit, Lit, Salle, StatutBatiment, StatutSalle, TypeBatiment, TypeSalle,
    libelle_etage,
)
from config.permissions import droits_infra_actifs, roles_de


def est_directeur(context):
    requete = context.get('request')
    return not droits_infra_actifs() or bool(roles_de(requete) & {'Directeur', 'PLATFORM_ADMIN'})


class TypeBatimentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeBatiment
        fields = '__all__'


class TypeSalleSerializer(serializers.ModelSerializer):
    accueil_libelle = serializers.CharField(source='get_accueil_display', read_only=True)

    class Meta:
        model = TypeSalle
        fields = ['id', 'nom', 'description', 'accueil', 'accueil_libelle']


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
        if instance is not None and instance.statut == StatutBatiment.VALIDE and 'nb_etages' in attrs \
                and attrs['nb_etages'] != instance.nb_etages:
            # Un bâtiment validé ne gagne ou ne perd des niveaux que sur décision du directeur.
            if not est_directeur(self.context):
                raise serializers.ValidationError({'nb_etages': [
                    "Le nombre de niveaux d'un bâtiment validé est fixé par le directeur."]})
            if instance.etages.filter(numero__gte=attrs['nb_etages'], salles__isnull=False).exists():
                raise serializers.ValidationError({'nb_etages': [
                    "Des étages au-dessus de ce niveau ont des salles : déplacez-les ou supprimez-les d'abord."]})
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
            batiment.etages.filter(numero__gte=batiment.nb_etages, salles__isnull=True).delete()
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
        if numero is not None and not 0 <= numero < batiment.nb_etages:
            raise serializers.ValidationError({'numero': [
                f"Le bâtiment « {batiment.nom} » a {batiment.nb_etages} niveau(x) : étages de 0 (rez-de-chaussée) à "
                f"{batiment.nb_etages - 1}. Pour un niveau de plus, le directeur modifie le bâtiment."]})
        doublon = Etage.objects.filter(batiment=batiment, numero=numero).exclude(pk=getattr(self.instance, 'pk', None))
        if doublon.exists():
            raise serializers.ValidationError({'numero': [
                f"Le bâtiment « {batiment.nom} » a déjà un {libelle_etage(numero).lower()}."]})
        if self.instance is not None and 'numero' in attrs and attrs['numero'] != self.instance.numero \
                and self.instance.salles.exists():
            raise serializers.ValidationError({'numero': [
                "Cet étage a des salles : son numéro (qui figure dans leur numéro) ne change pas."]})
        return attrs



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
            'nb_places_total', 'service', 'service_nom', 'accueil', 'unite_capacite',
        ]
        read_only_fields = ['nb_places_disponibles']

    accueil = serializers.CharField(source='type.accueil', read_only=True)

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

    # Statuts posés à la main par la direction ; « Occupée » d'une chambre suit ses lits (voir lits.py).
    STATUTS_FERMES = (StatutSalle.EN_MAINTENANCE, StatutSalle.HORS_SERVICE, StatutSalle.RESERVEE)

    @staticmethod
    def type_par_defaut():
        type_salle, _ = TypeSalle.objects.get_or_create(
            nom="Chambre d'hospitalisation", defaults={"description": "Chambre pour hospitalisation"})
        return type_salle

    def validate(self, attrs):
        instance = self.instance
        type_salle = attrs.get('type') or getattr(instance, 'type', None) or self.type_par_defaut()
        attrs['type'] = type_salle
        etage = attrs.get('etage', getattr(instance, 'etage', None))
        if etage is None:
            raise serializers.ValidationError({'etage': ["Choisissez le bâtiment et l'étage de la salle."]})
        if 'etage' in attrs and etage.batiment.statut != StatutBatiment.VALIDE:
            raise serializers.ValidationError({'etage': [
                f"Le bâtiment « {etage.batiment.nom} » n'est pas validé par le directeur."]})
        occupee = instance is not None and instance.lits.filter(etat=EtatLit.OCCUPE).exists()
        if occupee and 'etage' in attrs and attrs['etage'] != instance.etage:
            raise serializers.ValidationError({'etage': ["Une salle dont un lit est occupé ne change pas d'étage."]})
        if 'service_id' in attrs:
            verifier_service(self.context.get('request'), attrs['service_id'])

        # Ce que la salle accueille dépend de son type (recette du 29/12) :
        # chambre → des lits, capacité = nombre de lits ; attente, consultation… → des places, pas de lits ;
        # magasin, local technique → ni l'un ni l'autre, une capacité libre avec son unité.
        if type_salle.accueil == AccueilSalle.LITS:
            nombre = attrs.get('nb_lits')
            if nombre is None:
                nombre = attrs.get('capacite') if instance is None or 'capacite' in attrs else instance.nb_lits
            if nombre is None or nombre < 1:
                raise serializers.ValidationError({'nb_lits': [
                    "Une chambre d'hospitalisation a au moins un lit : indiquez son nombre de lits."]})
            attrs['nb_lits'] = attrs['capacite'] = nombre
        else:
            if occupee:
                raise serializers.ValidationError({'type': ["Un patient occupe un lit : cette salle reste une chambre."]})
            capacite = attrs.get('capacite', getattr(instance, 'capacite', None))
            if type_salle.accueil == AccueilSalle.PLACES and (capacite is None or capacite < 1):
                raise serializers.ValidationError({"nb_places_total": [
                    "Indiquez le nombre de places de la salle (au moins une)."]})
            if type_salle.accueil == AccueilSalle.AUCUN:
                attrs['capacite'] = capacite if capacite is not None and capacite >= 0 else 0
            attrs['nb_lits'] = 0

        statut_demande = attrs.get('statut')
        if statut_demande:
            if etage.batiment.statut == StatutBatiment.HORS_SERVICE and statut_demande != StatutSalle.HORS_SERVICE:
                raise serializers.ValidationError({'statut': ["Le bâtiment est hors service : ses salles aussi."]})
            if occupee and statut_demande in self.STATUTS_FERMES:
                raise serializers.ValidationError({'statut': [
                    "Un patient occupe un lit : libérez la salle avant de la fermer ou de la réserver."]})
            if type_salle.accueil == AccueilSalle.LITS and statut_demande == StatutSalle.OCCUPEE:
                raise serializers.ValidationError({'statut': [
                    "Une chambre devient « Occupée » d'elle-même quand tous ses lits sont pris."]})
        return attrs

    @avec_transaction
    def create(self, validated_data):
        etage = validated_data['etage']
        validated_data['numero'] = prochain_numero_de_salle(etage)
        if not validated_data.get('nom'):
            validated_data['nom'] = f"Salle {validated_data['numero']}"
        salle = super().create(validated_data)
        ajuster_nombre_de_lits(salle, salle.nb_lits)
        return salle

    @avec_transaction
    def update(self, instance, validated_data):
        ancien_etage = instance.etage_id
        if 'nom' in validated_data and not validated_data['nom']:
            validated_data['nom'] = f"Salle {instance.numero}"
        salle = super().update(instance, validated_data)
        if salle.etage_id != ancien_etage:
            salle.numero = prochain_numero_de_salle(salle.etage)
            salle.save(update_fields=['numero'])
        # Lits ajustés au type et au nombre demandé ; une chambre rouverte retrouve « Occupée » si elle est pleine.
        ajuster_nombre_de_lits(salle, salle.nb_lits)
        return salle
