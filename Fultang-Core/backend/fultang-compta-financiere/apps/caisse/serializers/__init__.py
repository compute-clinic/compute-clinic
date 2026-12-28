"""Serializers de l'app Caisse."""
from rest_framework import serializers
from apps.caisse.models import (
    Quittance, Cheque, PaiementMobile, PaiementCarte, VirementBancaire,
    CaisseJournaliere, DepenseMenue, InventaireCaisse,
)


class ChequeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cheque
        fields = ['id', 'numero', 'banque', 'titulaire', 'est_encaisse', 'date_encaissement']


class PaiementMobileSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaiementMobile
        fields = ['id', 'operateur', 'numero_payant', 'reference_transaction']


class PaiementCarteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaiementCarte
        fields = ['id', 'quatre_derniers_chiffres', 'reference_transaction', 'id_terminal']


class VirementBancaireSerializer(serializers.ModelSerializer):
    class Meta:
        model = VirementBancaire
        fields = ['id', 'banque_emettrice', 'reference', 'date_virement']


class QuittanceSerializer(serializers.ModelSerializer):
    cheque = ChequeSerializer(read_only=True)
    paiement_mobile = PaiementMobileSerializer(read_only=True)
    paiement_carte = PaiementCarteSerializer(read_only=True)
    virement = VirementBancaireSerializer(read_only=True)

    class Meta:
        model = Quittance
        fields = [
            'id', 'numero', 'montant', 'motif', 'type_recette', 'mode_paiement',
            'est_validee', 'est_urgence', 'est_comptabilisee',
            'est_assure', 'taux_couverture', 'montant_assurance', 'montant_patient',
            'assurance_id', 'compte_tiers', 'journal', 'exercice',
            'caissier_id', 'caissier_uuid', 'patient_id', 'session_id', 'visite_id', 'couvre_consultation',
            'prestations',
            'numero_recu', 'facture', 'payeur', 'montant_excedent', 'date_validation', 'valide_par_nom',
            'est_annulee', 'motif_annulation', 'annulee_par', 'date_annulation',
            'date_creation', 'date_modification',
            'cheque', 'paiement_mobile', 'paiement_carte', 'virement',
        ]
        read_only_fields = ['id', 'numero', 'date_creation', 'date_modification',
                            'montant_assurance', 'montant_patient', 'caissier_uuid',
                            # Posés par le serveur : numéro de reçu, comptabilisation, rattachement à une
                            # facture (POST /factures-patient/{id}/encaisser/) et annulation.
                            'est_comptabilisee', 'numero_recu', 'facture', 'montant_excedent', 'date_validation',
                            'valide_par_nom', 'est_annulee', 'motif_annulation', 'annulee_par', 'date_annulation']

    def validate_montant(self, valeur):
        if valeur <= 0:
            raise serializers.ValidationError("Le montant doit être supérieur à zéro.")
        return valeur

    def validate_taux_couverture(self, valeur):
        if valeur is not None and not 0 <= valeur <= 100:
            raise serializers.ValidationError("Le taux de couverture doit être compris entre 0 et 100 %.")
        return valeur

    # carnet : vendu à l'inscription ; soin : acte infirmier payé à l'unité (réglages de l'Axe 1)
    GENRES_ACTES = ('visite', 'examen', 'medicament', 'hospitalisation', 'carnet', 'soin')

    def validate_prestations(self, valeur):
        import uuid
        if not isinstance(valeur, list):
            raise serializers.ValidationError("La liste des actes payés est attendue.")
        propres = []
        for ident in valeur:
            genre, _, pk = str(ident).partition('-')
            try:
                uuid.UUID(pk)
            except ValueError:
                raise serializers.ValidationError(f"Acte invalide : {ident}")
            if genre not in self.GENRES_ACTES:
                raise serializers.ValidationError(f"Type d'acte inconnu : {ident}")
            if ident not in propres:
                propres.append(str(ident))
        return propres

    def validate(self, attrs):
        # Le serveur déduit lui-même la visite et la consultation payées des actes :
        # l'écran n'a plus à le dire (avant, il le devinait d'après le type de recette).
        visites = [p.partition('-')[2] for p in attrs.get('prestations') or [] if p.startswith('visite-')]
        if visites:
            attrs.setdefault('visite_id', visites[0])
            if not attrs.get('visite_id'):
                attrs['visite_id'] = visites[0]
            attrs['couvre_consultation'] = True
        return attrs


class QuittanceListSerializer(serializers.ModelSerializer):
    patient_nom = serializers.SerializerMethodField()

    class Meta:
        model = Quittance
        fields = ['id', 'numero', 'numero_recu', 'facture', 'est_annulee', 'montant', 'motif', 'type_recette',
                  'mode_paiement', 'est_validee', 'est_comptabilisee', 'date_creation', 'patient_id', 'session_id',
                  'patient_nom']

    def get_patient_nom(self, obj):
        from apps.messaging.patient_cache import get_patient_display_name
        if obj.patient_id:
            return get_patient_display_name(str(obj.patient_id))
        return None



class ChequeDetailSerializer(serializers.ModelSerializer):
    quittance_numero = serializers.CharField(source='quittance.numero', read_only=True)
    montant = serializers.DecimalField(source='quittance.montant', max_digits=15, decimal_places=2, read_only=True)

    class Meta:
        model = Cheque
        fields = ['id', 'quittance', 'quittance_numero', 'montant',
                  'numero', 'banque', 'titulaire', 'est_encaisse', 'date_encaissement']


class CaisseJournaliereSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaisseJournaliere
        fields = [
            'id', 'date', 'solde_ouverture', 'solde_physique',
            'solde_theorique', 'ecart', 'motif_ecart', 'cloturee_par_nom', 'statut', 'caissier_id',
            'libelle_periode', 'periode_debut', 'periode_fin_prevue',
            'date_creation', 'date_fermeture',
        ]
        read_only_fields = fields  # une caisse ne change que par « ouvrir » et « fermer »

    def to_representation(self, instance):
        # Caisse ouverte : solde théorique calculé à la lecture (CAI-6), jamais une valeur en retard.
        data = super().to_representation(instance)
        if instance.statut == 'ouverte':
            data['solde_theorique'] = str(instance.recalculer_solde_theorique())
        return data


class DepenseMenueSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepenseMenue
        fields = ['id', 'caisse', 'montant', 'motif', 'categorie_sortie',
                  'caissier_id', 'date_creation']
        read_only_fields = ['id', 'date_creation']

    def validate_montant(self, valeur):
        if valeur <= 0:
            raise serializers.ValidationError("Le montant doit être supérieur à zéro.")
        return valeur


class InventaireCaisseSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventaireCaisse
        fields = [
            'id', 'mois', 'annee', 'recettes_enregistrees', 'recettes_attendues',
            'ecart', 'ecart_justifie', 'observations', 'caissier_id',
            'comptable_id', 'statut', 'date_creation',
        ]
        read_only_fields = ['id', 'ecart', 'date_creation']
