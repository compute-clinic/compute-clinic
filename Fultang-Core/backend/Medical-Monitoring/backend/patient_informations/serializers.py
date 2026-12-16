from datetime import date
from rest_framework import serializers
from .models import (
    DonneesCliniques, Allergie, Maladie, Traitement, Antecedent,
    ModeDeVie, Voyage, ActivitePhysique, Addiction, RendezVous
)
 
class AntecedentSerializer(serializers.ModelSerializer):
    """
    Serializer pour les antécédents médicaux et familiaux.
    """
    class Meta:
        model = Antecedent
        fields = '__all__'

class TraitementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Traitement
        fields = '__all__'

class MaladieSerializer(serializers.ModelSerializer):
    traitements = TraitementSerializer(many=True, read_only=True)
    class Meta:
        model = Maladie
        fields = '__all__'

class DonneesCliniquesSerializer(serializers.ModelSerializer):
    class Meta:
        model = DonneesCliniques
        fields = '__all__'

    def validate(self, attrs):
        from .vital_thresholds import normaliser_tension, validate_clinical_data
        if attrs.get('tension_arterielle'):
            attrs['tension_arterielle'] = normaliser_tension(attrs['tension_arterielle'])
        merged = {**getattr(self, 'initial_data', {}), **attrs}
        try:
            validate_clinical_data(merged)
        except ValueError as exc:
            raise serializers.ValidationError({'detail': str(exc)})
        return attrs

class AllergieSerializer(serializers.ModelSerializer):
    class Meta:
        model = Allergie
        fields = '__all__'

class ModeDeVieSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModeDeVie
        fields = '__all__'

class VoyageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Voyage
        fields = '__all__'

class ActivitePhysiqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivitePhysique
        fields = '__all__'

class AddictionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Addiction
        fields = '__all__'

class RendezVousSerializer(serializers.ModelSerializer):
    # Un rendez-vous doit pouvoir être affiché au médecin avant qu'une visite
    # soit ouverte. À ce stade, l'accès au dossier complet reste volontairement
    # bloqué par le périmètre de service ; seule l'identité minimale nécessaire
    # au planning est exposée ici.
    patient_details = serializers.SerializerMethodField(read_only=True)
    # Nom du médecin : l'accueil affichait « Dr. #A6272138 » quand l'écran ne le trouvait pas.
    medecin_details = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = RendezVous
        fields = '__all__'
        extra_kwargs = {
            'statut': {'required': False}
        }

    def get_medecin_details(self, obj):
        from medical_workflow.personnel_names import agent
        try:
            fiche = agent(obj.personnel_concerne, self.context.get('request'))
        except Exception:
            fiche = None
        if not fiche:
            return None
        return {'nom': fiche['nom'], 'prenom': fiche['prenom'], 'service_nom': fiche['service_nom']}

    def validate(self, attrs):
        """Médecin désigné par son identifiant, et créneau protégé contre les doublons."""
        import os
        import uuid as uuid_lib
        from datetime import timedelta
        from .choices import StatutRDV

        attrs = super().validate(attrs)
        concerne = attrs.get('personnel_concerne', getattr(self.instance, 'personnel_concerne', None))
        if not attrs.get('personnel_id') and concerne:
            try:
                attrs['personnel_id'] = uuid_lib.UUID(str(concerne).strip())
            except ValueError:
                pass  # ancien format « nom » : pas de contrôle possible sans identifiant
        personnel_id = attrs.get('personnel_id', getattr(self.instance, 'personnel_id', None))
        date_heure = attrs.get('date_heure', getattr(self.instance, 'date_heure', None))
        statut = attrs.get('statut', getattr(self.instance, 'statut', StatutRDV.PROGRAMME))
        if personnel_id and date_heure and statut == StatutRDV.PROGRAMME:
            self._controler_jour_du_medecin(personnel_id, date_heure)
        if os.getenv('RDV_CONTROLE_CRENEAU', '1') != '1':
            return attrs
        if personnel_id and date_heure and statut == StatutRDV.PROGRAMME:
            duree = timedelta(minutes=int(os.getenv('RDV_DUREE_MINUTES', '30')))
            conflits = RendezVous.objects.filter(
                personnel_id=personnel_id, statut=StatutRDV.PROGRAMME,
                date_heure__gt=date_heure - duree, date_heure__lt=date_heure + duree,
            )
            if self.instance is not None:
                conflits = conflits.exclude(pk=self.instance.pk)
            if conflits.exists():
                raise serializers.ValidationError({
                    'date_heure': ["Ce créneau est déjà pris pour ce médecin. Choisissez une autre heure."],
                    'code': 'CRENEAU_PRIS',
                })
        return attrs

    def _controler_jour_du_medecin(self, personnel_id, date_heure):
        """Réglage « planning.jours_medecin » (établissement, puis médecin) : pas de rendez-vous
        un jour où le médecin ne consulte pas."""
        from core.interne.parametres import en_vigueur
        from medical_workflow.personnel_names import agent
        from medical_workflow.regles_parcours import jour_refuse, resoudre
        requete = self.context.get('request')
        config = en_vigueur(requete)
        valeurs = resoudre(config['valeurs'], config.get('surcharges'), praticien_id=personnel_id)
        if not isinstance(valeurs.get('planning.jours_medecin'), list):
            return
        message = jour_refuse(valeurs, date_heure, None)
        if message:
            fiche = agent(personnel_id, requete)
            message = jour_refuse(valeurs, date_heure, fiche)
            raise serializers.ValidationError({'date_heure': [message], 'code': 'JOUR_SANS_CONSULTATION'})

    def get_patient_details(self, rendez_vous):
        patient = rendez_vous.patient
        return {
            'id': str(patient.id),
            'nom': patient.nom,
            'prenom': patient.prenom or '',
            'matricule': patient.matricule,
            'sexe': patient.sexe,
            'date_naissance': patient.date_naissance.isoformat() if patient.date_naissance else None,
        }

from medical_workflow.serializers import ConsultationSerializer
from patient.models import Patient
from patient.models.emergency import LienParente
from patient.serializers import (
    AdresseSerializer, ContactSerializer, NationaliteSerializer,
    PersonneAPrevenirSerializer
)

class PatientDossierSerializer(serializers.ModelSerializer):
    """
    Consolidation de TOUT le dossier patient : Identité, Clinique, Lifestyle et Consultations.
    """
    donnees_cliniques = DonneesCliniquesSerializer(read_only=True)
    allergies = AllergieSerializer(many=True, read_only=True)
    maladies = MaladieSerializer(many=True, read_only=True)
    mode_de_vie = ModeDeVieSerializer(read_only=True)
    antecedents = AntecedentSerializer(many=True, read_only=True)
    voyages = VoyageSerializer(many=True, read_only=True)
    activites_physiques = ActivitePhysiqueSerializer(many=True, read_only=True)
    addictions = AddictionSerializer(many=True, read_only=True)
    rendez_vous = RendezVousSerializer(many=True, read_only=True)
    
    # Intégration des consultations (App medical_workflow)
    consultations = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    
    # Données identitaires (Phase 1)
    adresse = AdresseSerializer(read_only=True)
    contacts = ContactSerializer(many=True, read_only=True)
    nationalites = NationaliteSerializer(many=True, read_only=True)
    personnes_a_prevenir = serializers.SerializerMethodField()

    def get_personnes_a_prevenir(self, patient):
        """
        Retourne les personnes à prévenir avec leur lien de parenté
        spécifique à CE patient (via la table pivot LienParente).
        """
        liens = LienParente.objects.filter(patient=patient).select_related('personne_a_prevenir__adresse')
        result = []
        for lien in liens:
            pap = lien.personne_a_prevenir
            contacts = pap.contacts.all()
            result.append({
                'id': str(pap.id),
                'nom': pap.nom,
                'prenom': pap.prenom,
                'relation': lien.relation,
                'relation_autre': lien.relation_autre,
                'adresse': AdresseSerializer(pap.adresse).data if pap.adresse else None,
                'contacts': ContactSerializer(contacts, many=True).data,
            })
        return result

    class Meta:
        model = Patient
        fields = [
            'id', 'matricule', 'nom', 'prenom', 'sexe', 'date_naissance',
            'lieu_naissance', 'profession', 'statut_matrimonial', 'courriel',
            'numero_securite_sociale', 'nombre_enfants', 'photo',
            'adresse', 'contacts', 'nationalites', 'personnes_a_prevenir',
            'donnees_cliniques', 'allergies', 'maladies', 'antecedents',
            'mode_de_vie', 'voyages', 'activites_physiques',
            'addictions', 'rendez_vous', 'consultations',
        ]

# --- Serializers d'Exportation (Anonymisés) ---

class AnonymousConsultationSerializer(ConsultationSerializer):
    """Consultation sans identifiants personnels ni liés aux visites."""
    class Meta(ConsultationSerializer.Meta):
        fields = [
            'id', 'medecin_charge', 'date_heure', 'motif', 
            'symptomes', 'diagnostics', 'prescriptions', 'examens'
        ]

class PatientMedicalExportSerializer(serializers.ModelSerializer):
    """Exportation globale des données médicales d'un patient (Sans PII)."""
    age = serializers.SerializerMethodField()
    donnees_cliniques = DonneesCliniquesSerializer(read_only=True)
    consultations = AnonymousConsultationSerializer(many=True, read_only=True)

    class Meta:
        model = Patient
        fields = [
            'id', 'age', 'sexe', 'statut_matrimonial', 'nombre_enfants', 
            'profession', 'donnees_cliniques', 'consultations'
        ]

    def get_age(self, obj):
        if not obj.date_naissance:
            return None
        today = date.today()
        return today.year - obj.date_naissance.year - (
            (today.month, today.day) < (obj.date_naissance.month, obj.date_naissance.day)
        )
