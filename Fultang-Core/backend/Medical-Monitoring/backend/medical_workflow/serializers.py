from rest_framework import serializers
from .models import (
    Consultation, Symptome, Diagnostic, MedicamentPrescrit,
    Examen, ResultatExamen,
    Hospitalisation, SoinAdministre, Visite,
    AnomaliePrescription, DelivranceMedicament, ConciliationMedicamenteuse,
    Prelevement, ValeurCritique, OrientationSpecialiste,
    InterventionChirurgicale, MembreEquipeOperatoire,
)

# --- Serializers Enfants ---

class SymptomeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Symptome
        fields = [
            'id', 'consultation', 'nom', 'localisation', 'date_debut', 
            'frequence', 'duree', 'evolution', 'activite_declencheuse'
        ]

class DiagnosticSerializer(serializers.ModelSerializer):
    class Meta:
        model = Diagnostic
        fields = [
            'id', 'consultation', 'libelle', 'description', 'conclusion',
            'niveau_certitude', 'type_diagnostic',
        ]

class PrelevementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Prelevement
        fields = '__all__'

class ValeurCritiqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = ValeurCritique
        fields = '__all__'

class AnomaliePrescriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnomaliePrescription
        fields = '__all__'

class DelivranceMedicamentSerializer(serializers.ModelSerializer):
    class Meta:
        model = DelivranceMedicament
        fields = '__all__'

class ConciliationMedicamenteuseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConciliationMedicamenteuse
        fields = '__all__'

class MedicamentPrescritSerializer(serializers.ModelSerializer):
    anomalies = AnomaliePrescriptionSerializer(many=True, read_only=True)
    delivrances = DelivranceMedicamentSerializer(many=True, read_only=True)
    patient_info = serializers.SerializerMethodField()
    medecin = serializers.SerializerMethodField()
    date_heure = serializers.SerializerMethodField()
    # Le médecin prescrit malgré une allergie connue (réponse 409 ALLERGIE_CONNUE sans cette confirmation).
    confirmer_allergie = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = MedicamentPrescrit
        fields = [
            'id', 'consultation', 'nom', 'quantite', 'type_medicament', 
            'posologie', 'statut', 'anomalies', 'delivrances',
            'patient_info', 'medecin', 'date_heure',
            'paiement_valide', 'date_paiement', 'quittance_id', 'fourni_par_famille', 'urgence', 'confirmer_allergie',
        ]
        # Le paiement est enregistré par la caisse (table d'envoi), jamais par l'interface.
        read_only_fields = ('paiement_valide', 'date_paiement', 'quittance_id', 'fourni_par_famille')

    urgence = serializers.SerializerMethodField()

    def validate(self, attrs):
        from .allergies import exiger_confirmation_allergie
        confirme = attrs.pop('confirmer_allergie', False)
        avant = self.instance.statut if self.instance is not None else None
        apres = attrs.get('statut', avant)
        # « Délivrée » suppose un paiement et une sortie de stock : seule l'action « delivrer » l'écrit.
        if apres != avant and 'DELIVREE' in (avant, apres):
            raise serializers.ValidationError({'statut': "L'état « délivrée » ne change que par la délivrance."})
        consultation = attrs.get('consultation') or getattr(self.instance, 'consultation', None)
        nom = attrs.get('nom')
        if nom and consultation is not None and not confirme and nom != getattr(self.instance, 'nom', None):
            exiger_confirmation_allergie(nom, consultation.patient)
        return attrs

    def get_urgence(self, obj):
        visite = getattr(obj.consultation, 'visite', None)
        return bool(visite and visite.mode_urgence)

    def get_patient_info(self, obj):
        try:
            patient = obj.consultation.patient
            first_name = patient.prenom or ""
            last_name = patient.nom or ""
            fullName = f"{last_name} {first_name}".strip()
            initials = (last_name[0] if last_name else "?") + (first_name[0] if first_name else "")
            return {
                "id": str(patient.id),
                "mat": patient.matricule,
                "fullName": fullName,
                "initials": initials.upper()
            }
        except Exception:
            return None

    def get_date_heure(self, obj):
        try:
            return obj.consultation.date_heure.isoformat()
        except Exception:
            return None

    def get_medecin(self, obj):
        from .personnel_names import nom_personnel
        try:
            doc_id = obj.consultation.medecin_charge
            request_obj = self.context.get('request') if hasattr(self, 'context') else None
            return nom_personnel(doc_id, request_obj) or ''
        except Exception:
            return ''

class ResultatExamenSerializer(serializers.ModelSerializer):
    valeurs_critiques = ValeurCritiqueSerializer(many=True, read_only=True)

    class Meta:
        model = ResultatExamen
        fields = ['id', 'examen', 'doctor_id', 'observations', 'resultats', 'interpretation', 'valeurs_critiques']
        extra_kwargs = {'doctor_id': {'required': False}}

class VisiteSerializer(serializers.ModelSerializer):
    paiement_actif = serializers.SerializerMethodField()
    paiement_expire_le = serializers.SerializerMethodField()
    acces_soins_autorise = serializers.SerializerMethodField()
    etape_parcours = serializers.SerializerMethodField()
    patient_info = serializers.SerializerMethodField()
    soins_factures = serializers.SerializerMethodField()

    def get_patient_info(self, obj):
        p = obj.patient
        return {'nom': p.nom, 'prenom': p.prenom or '', 'matricule': p.matricule}

    def get_soins_factures(self, obj):
        """Actes infirmiers payés à l'unité (réglage « soins.actes_factures ») : lus par la caisse."""
        return [{'id': str(s.id), 'nom': s.nom, 'type_soin': s.type_soin, 'paiement_valide': s.paiement_valide}
                for s in obj.soins.all() if s.facture]

    class Meta:
        model = Visite
        fields = '__all__'
        # Les réglages sont copiés par le serveur à l'ouverture : jamais fixés par l'interface.
        read_only_fields = ('id', 'date_heure', 'paiement_valide', 'date_paiement',
                            'reglages', 'reglages_version', 'quittance_id', 'soins_termines',
                            'reglages_surcharges', 'parametres_dispenses', 'consultation_reprise_de',
                            'carnet_montant', 'carnet_paye', 'ticket_jour', 'ticket_numero')

    def validate(self, attrs):
        """Un patient n'a qu'une seule visite ouverte à la fois (RG-PP-02, VIS-3).

        Une seconde visite ouverte faisait compter le patient deux fois chez
        l'infirmière, facturer deux consultations et porter le paiement sur la
        mauvaise visite. Reprise de notre correction du 28/11.
        """
        from .models.choices import StatutVisite
        if self.instance is None and attrs.get('patient') is not None:
            ouverte = Visite.objects.filter(
                patient=attrs['patient'], statut=StatutVisite.EN_COURS,
            ).order_by('-date_heure').first()
            if ouverte:
                raise serializers.ValidationError({'detail': (
                    f"Ce patient a déjà une visite ouverte depuis le {ouverte.date_heure:%d/%m/%Y} "
                    f"(motif : {ouverte.motif_visite}). "
                    "Poursuivez cette visite, ou clôturez-la avant d'en ouvrir une autre."
                ), 'code': 'VISITE_DEJA_OUVERTE', 'visite_id': str(ouverte.id)})
        return attrs

    def get_paiement_actif(self, obj):
        return obj.paiement_est_actif()

    def get_acces_soins_autorise(self, obj):
        return obj.acces_soins_autorise()

    def get_etape_parcours(self, obj):
        return obj.etape_parcours

    def get_paiement_expire_le(self, obj):
        exp = obj.paiement_expire_le
        return exp.isoformat() if exp else None


class OrientationSpecialisteSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrientationSpecialiste
        fields = ['id', 'consultation', 'specialite', 'motif', 'date_heure', 'visite_creee', 'patient_info',
                  'prescripteur']
        read_only_fields = ('id', 'date_heure', 'visite_creee')

    patient_info = serializers.SerializerMethodField()
    prescripteur = serializers.SerializerMethodField()

    def get_patient_info(self, obj):
        p = obj.consultation.patient
        return {'id': str(p.id), 'nom': p.nom, 'prenom': p.prenom or '', 'matricule': p.matricule}

    def get_prescripteur(self, obj):
        from .personnel_names import nom_personnel
        return nom_personnel(obj.consultation.medecin_charge, self.context.get('request')) or ''



# --- Serializers Principaux ---

class ExamenSerializer(serializers.ModelSerializer):
    resultat = ResultatExamenSerializer(read_only=True)
    prelevements = PrelevementSerializer(many=True, read_only=True)
    medecin_prescripteur_id = serializers.SerializerMethodField()
    medecin = serializers.SerializerMethodField()
    date_prescription = serializers.SerializerMethodField()
    patient = serializers.SerializerMethodField()
    patient_info = serializers.SerializerMethodField()

    class Meta:
        model = Examen
        fields = [
            'id', 'consultation', 'nom', 'categorie', 'motif', 'anatomie', 'statut',
            'resultat', 'prelevements', 'medecin_prescripteur_id', 'medecin_prescripteur_nom',
            'medecin', 'date_prescription', 'patient', 'patient_info',
            'paiement_valide', 'date_paiement', 'quittance_id', 'urgence',
            'remis_au_patient_le', 'remis_par',
        ]
        # Le paiement est enregistré par la caisse (table d'envoi), jamais par l'interface.
        read_only_fields = ('id', 'medecin_prescripteur_nom', 'paiement_valide', 'date_paiement', 'quittance_id',
                            'remis_au_patient_le', 'remis_par')
        extra_kwargs = {'categorie': {'required': True}}

    urgence = serializers.SerializerMethodField()

    def get_urgence(self, obj):
        visite = getattr(obj.consultation, 'visite', None)
        return bool(visite and visite.mode_urgence)

    def _prescripteur_id(self, obj):
        try:
            return obj.consultation.medecin_charge
        except Exception:
            return None

    def get_medecin_prescripteur_id(self, obj):
        return self._prescripteur_id(obj)

    def get_medecin(self, obj):
        stored = (obj.medecin_prescripteur_nom or '').strip()
        if stored:
            return stored
        from .personnel_names import nom_personnel
        request = self.context.get('request') if hasattr(self, 'context') else None
        # Lecture seule : le nom n'est enregistré qu'à la prescription (vue
        # prescrire_examen), jamais pendant un affichage.
        return nom_personnel(self._prescripteur_id(obj), request)

    def get_date_prescription(self, obj):
        try:
            return obj.consultation.date_heure.isoformat()
        except Exception:
            return None

    def get_patient(self, obj):
        try:
            return str(obj.consultation.patient_id)
        except Exception:
            return None

    def get_patient_info(self, obj):
        try:
            p = obj.consultation.patient
            return {
                'id': str(p.id),
                'nom': p.nom,
                'prenom': p.prenom,
                'matricule': getattr(p, 'matricule', '') or '',
            }
        except Exception:
            return None

class ConsultationSerializer(serializers.ModelSerializer):
    symptomes = SymptomeSerializer(many=True, read_only=True)
    diagnostics = DiagnosticSerializer(many=True, read_only=True)
    prescriptions = MedicamentPrescritSerializer(many=True, read_only=True)
    examens = ExamenSerializer(many=True, read_only=True)
    orientations = OrientationSpecialisteSerializer(many=True, read_only=True)
    # Nom du médecin : le dossier affichait son identifiant (« A6272138-D596-… »).
    medecin_nom = serializers.SerializerMethodField()

    class Meta:
        model = Consultation
        fields = [
            'id', 'patient', 'visite', 'medecin_charge', 'medecin_nom', 'date_heure', 'motif',
            'examen_physique', 'champs_specialite',
            'symptomes', 'diagnostics', 'prescriptions', 'examens', 'orientations',
        ]
        read_only_fields = ('id', 'date_heure')

    def get_medecin_nom(self, obj):
        from .personnel_names import nom_personnel
        try:
            return nom_personnel(obj.medecin_charge, self.context.get('request')) or ''
        except Exception:
            return ''


class HospitalisationSerializer(serializers.ModelSerializer):
    patient_details = serializers.SerializerMethodField()
    medecin_details = serializers.SerializerMethodField()

    class Meta:
        model = Hospitalisation
        fields = [
            'id', 'patient', 'visite', 'room_id', 'numero_lit', 'doctor_id', 'motif',
            'service', 'service_id', 'duree_prevue', 'statut',
            'date_demande', 'infirmier_validation_id', 'date_validation_infirmier', 'motif_refus',
            'validation_medicale', 'date_validation_medicale',
            'validation_financiere', 'date_validation_financiere',
            'type_sortie', 'notes_sortie',
            'paiement_valide', 'date_paiement', 'quittance_id',
            'patient_details', 'medecin_details',
        ]
        read_only_fields = (
            'id', 'date_demande', 'infirmier_validation_id', 'date_validation_infirmier', 'motif_refus',
            'paiement_valide', 'date_paiement', 'quittance_id',
        )

    def validate(self, attrs):
        from .models.choices import StatutHospitalisation
        if self.instance is None:
            attrs.pop('room_id', None)
            attrs.pop('numero_lit', None)
            attrs['statut'] = StatutHospitalisation.EN_ATTENTE_LIT
        return attrs

    def get_patient_details(self, obj):
        try:
            return {
                "id": obj.patient.id,
                "nom": obj.patient.nom,
                "prenom": obj.patient.prenom
            }
        except Exception:
            return None

    def _fiche_medecin(self, obj):
        """Fiche du médecin (cache par sérialisation), ou None si le personnel ne répond pas."""
        if not obj.doctor_id:
            return None
        if not hasattr(self, '_medecin_cache'):
            self._medecin_cache = {}
        cle = str(obj.doctor_id)
        if cle not in self._medecin_cache:
            from .personnel_names import agent
            request_obj = self.context.get('request') if hasattr(self, 'context') else None
            self._medecin_cache[cle] = agent(cle, request_obj)
        return self._medecin_cache[cle]

    def get_medecin_details(self, obj):
        # Plus de nom inventé (« Médecin 3fa2b1c0 ») : si le personnel ne
        # répond pas, on renvoie None et l'interface affiche « — ».
        fiche = self._fiche_medecin(obj)
        if not fiche:
            return None
        return {"nom": fiche["nom"], "prenom": fiche["prenom"]}

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if not ret.get('service') and instance.doctor_id:
            # Le nom du service vient du personnel (plus de table de services
            # écrite en dur, ni de « Chirurgie » par défaut).
            fiche = self._fiche_medecin(instance)
            if fiche and fiche.get('service_nom'):
                ret['service'] = fiche['service_nom']
        ret['medecin_resolution'] = (
            'ok' if not instance.doctor_id or self._fiche_medecin(instance) else 'indisponible'
        )
        return ret

class SoinAdministreSerializer(serializers.ModelSerializer):
    class Meta:
        model = SoinAdministre
        fields = '__all__'
        # Facturation et paiement : fixés par le serveur et la caisse, jamais par l'interface.
        read_only_fields = ('id', 'date_heure', 'facture', 'paiement_valide', 'date_paiement', 'quittance_id')


class MembreEquipeOperatoireSerializer(serializers.ModelSerializer):
    class Meta:
        model = MembreEquipeOperatoire
        fields = ['id', 'intervention', 'personnel_id', 'role']
        read_only_fields = ('id',)


class InterventionChirurgicaleSerializer(serializers.ModelSerializer):
    equipe = MembreEquipeOperatoireSerializer(many=True, read_only=True)

    class Meta:
        model = InterventionChirurgicale
        fields = [
            'id', 'patient', 'visite', 'medecin_chirurgien_id', 'libelle', 'urgence',
            'statut', 'acompte_montant', 'dette_restante', 'date_intervention',
            'notes', 'date_creation', 'equipe',
        ]
        read_only_fields = ('id', 'date_creation')
