from rest_framework import serializers, status
from rest_framework.exceptions import APIException
from .models import (
    Patient, Adresse, Contact, Nationalite, 
    PersonneAPrevenir, LienParente
)

class DossierProbable(APIException):
    """409 : même nom sans date de naissance pour trancher ; l'accueil confirme (« confirmer_doublon »)."""
    status_code = status.HTTP_409_CONFLICT


class AdresseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Adresse
        fields = ['id', 'pays', 'ville', 'quartier', 'rue', 'code_postal']

class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ['id', 'type', 'numero', 'patient', 'personne_a_prevenir']

class NationaliteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Nationalite
        fields = ['id', 'libelle']

class LienParenteSerializer(serializers.ModelSerializer):
    class Meta:
        model = LienParente
        fields = ['id', 'patient', 'personne_a_prevenir', 'relation', 'relation_autre']

class PersonneAPrevenirSerializer(serializers.ModelSerializer):
    adresse = serializers.PrimaryKeyRelatedField(
        queryset=Adresse.objects.all(), required=False, allow_null=True
    )
    contacts = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Contact.objects.all(), required=False
    )
    relation = serializers.SerializerMethodField()

    class Meta:
        model = PersonneAPrevenir
        fields = ['id', 'nom', 'prenom', 'adresse', 'contacts', 'relation']

    def get_relation(self, instance):
        """Retourne la relation (lien de parenté) depuis la table pivot LienParente."""
        lien = instance.lienparente_set.first()
        return lien.relation if lien else None

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['adresse'] = AdresseSerializer(instance.adresse).data if instance.adresse else None
        ret['contacts'] = ContactSerializer(instance.contacts.all(), many=True).data
        return ret

class PatientListSerializer(serializers.ModelSerializer):
    """
    Serializer allégé pour la liste — inclut contact et ville sans nested complet.
    """
    contact_principal = serializers.SerializerMethodField()
    ville = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = [
            'id', 'matricule', 'nom', 'prenom', 'sexe',
            'date_naissance', 'lieu_naissance', 'profession',
            'statut_matrimonial', 'courriel', 'numero_securite_sociale',
            'nombre_enfants', 'code_identifiant', 'est_anonyme', 'dossier_incomplet',
            'created_at', 'updated_at',
            'contact_principal', 'ville',
        ]
        read_only_fields = ('id', 'matricule', 'created_at', 'updated_at')

    def get_contact_principal(self, obj):
        contact = obj.contacts.first()
        return contact.numero if contact else None

    def get_ville(self, obj):
        if obj.adresse_id and obj.adresse:
            return obj.adresse.ville
        return None

class PatientSerializer(serializers.ModelSerializer):
    """
    Serializer complet pour le Patient avec ses données satellites.
    Supporte l'écriture par ID (PK) et la lecture par objet imbriqué.
    """
    adresse = serializers.PrimaryKeyRelatedField(
        queryset=Adresse.objects.all(), required=False, allow_null=True
    )
    nationalites = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Nationalite.objects.all(), required=False
    )
    contacts = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Contact.objects.all(), required=False
    )
    personnes_a_prevenir = serializers.PrimaryKeyRelatedField(
        many=True, queryset=PersonneAPrevenir.objects.all(), required=False
    )
    
    # L'accueil a vérifié : c'est un homonyme (réponse 409 DOSSIER_PROBABLE sans cette confirmation).
    confirmer_doublon = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Patient
        fields = '__all__'
        read_only_fields = ('id', 'matricule', 'code_identifiant', 'created_at', 'updated_at')
        extra_kwargs = {
            # Généré dans validate() si absent (accueil réception sans N° SS).
            'numero_securite_sociale': {'required': False, 'allow_blank': True},
            'lieu_naissance': {'required': False, 'allow_blank': True},
            'profession': {'required': False, 'allow_blank': True},
            'code_identifiant': {'required': False, 'allow_blank': True},
        }

    def validate_profession(self, value):
        cleaned = (value or '').strip()
        minimal = self.initial_data.get('est_anonyme') or self.initial_data.get('dossier_incomplet')
        if minimal:
            return cleaned or 'Non renseigné'
        return cleaned

    def validate(self, attrs):
        confirme = attrs.pop('confirmer_doublon', False)
        if self.instance is not None:
            return self._garder_l_identite(attrs)
        est_anonyme = attrs.get('est_anonyme', self.initial_data.get('est_anonyme'))
        code = (attrs.get('code_identifiant') or self.initial_data.get('code_identifiant') or '').strip()
        if est_anonyme and code:
            attrs.setdefault('nom', code)
            attrs.setdefault('dossier_incomplet', True)
            attrs['code_identifiant'] = code
        elif not est_anonyme and not code:
            from .patient_code import generate_patient_code
            attrs['code_identifiant'] = generate_patient_code(
                attrs.get('nom') or self.initial_data.get('nom') or '',
                attrs.get('prenom') or self.initial_data.get('prenom') or '',
            )
        elif code:
            attrs['code_identifiant'] = code
        if not attrs.get('numero_securite_sociale'):
            import uuid
            attrs['numero_securite_sociale'] = f"TMP-{uuid.uuid4().hex[:12].upper()}"
        if self.instance is None and not est_anonyme:
            self._refuser_doublon(attrs, confirme)
        return attrs

    def _garder_l_identite(self, attrs):
        """Modification d'un dossier : le code et le n° de sécurité sociale déjà enregistrés
        restent, sauf si l'accueil en saisit d'autres. Avant, ils étaient régénérés."""
        code = (self.initial_data.get('code_identifiant') or '').strip()
        if code:
            attrs['code_identifiant'] = code
        if not attrs.get('numero_securite_sociale'):
            attrs.pop('numero_securite_sociale', None)
        return attrs

    @staticmethod
    def _refuser_doublon(attrs, confirme=False):
        """Un patient n'a qu'un seul dossier (rapport du parcours patient, § 4.4.2).

        Même nom, même prénom et même date de naissance = même personne : l'accueil
        doit rouvrir le dossier existant au lieu d'en créer un second.
        Reprise de notre correction du 28/11.

        Si la date de naissance manque d'un côté, rien ne permet de trancher : l'accueil
        voit les dossiers du même nom et confirme qu'il s'agit d'une autre personne (ACC-3).
        """
        from django.db.models import Q
        nom = (attrs.get('nom') or '').strip()
        prenom = (attrs.get('prenom') or '').strip()
        naissance = attrs.get('date_naissance')
        if not nom:
            return
        meme_prenom = Q(prenom__iexact=prenom) if prenom else (Q(prenom__isnull=True) | Q(prenom=''))
        homonymes = Patient.objects.filter(meme_prenom, nom__iexact=nom, est_anonyme=False)
        existant = homonymes.filter(date_naissance=naissance).first() if naissance else None
        if existant:
            identite = f"{existant.nom} {existant.prenom or ''}".strip()
            raise serializers.ValidationError({'detail': (
                f"Ce patient a déjà un dossier : {identite}, né(e) le "
                f"{existant.date_naissance:%d/%m/%Y}, matricule {existant.matricule}. "
                "Recherchez-le dans la liste des patients au lieu de créer un second dossier."
            ), 'code': 'DOSSIER_EXISTANT'})
        if confirme:
            return
        probables = list((homonymes.filter(date_naissance__isnull=True) if naissance else homonymes)[:5])
        if probables:
            dossiers = ', '.join(
                f"{p.nom} {p.prenom or ''}".strip() + f" (matricule {p.matricule}"
                + (f", né(e) le {p.date_naissance:%d/%m/%Y})" if p.date_naissance else ", date de naissance inconnue)")
                for p in probables)
            raise DossierProbable({
                'detail': f"Un dossier existe déjà à ce nom : {dossiers}. Vérifiez qu'il ne s'agit pas du même patient.",
                'code': 'DOSSIER_PROBABLE',
            })

    def to_representation(self, instance):
        """Surcharge pour retourner les objets complets en lecture."""
        ret = super().to_representation(instance)
        # Inclusion des données satellites détaillées
        ret['adresse'] = AdresseSerializer(instance.adresse).data if instance.adresse else None
        ret['nationalites'] = NationaliteSerializer(instance.nationalites.all(), many=True).data
        ret['contacts'] = ContactSerializer(instance.contacts.all(), many=True).data
        ret['personnes_a_prevenir'] = PersonneAPrevenirSerializer(instance.personnes_a_prevenir.all(), many=True).data
        return ret
