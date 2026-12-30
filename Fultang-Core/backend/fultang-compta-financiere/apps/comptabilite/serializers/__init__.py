"""
Serializers de l'app Comptabilité — Passo.
"""
from rest_framework import serializers
from apps.comptabilite.models import (
    CompteComptable, Journal, EcritureComptable, LigneEcriture,
    ExerciceComptable, BudgetPrevisionnel, PrestationDeService,
    AuditLog,
)


# ===================== COMPTE COMPTABLE =====================

class CompteComptableSerializer(serializers.ModelSerializer):
    """Serializer complet pour CompteComptable."""
    niveau = serializers.ReadOnlyField()
    nombre_sous_comptes = serializers.SerializerMethodField()

    class Meta:
        model = CompteComptable
        fields = [
            'id', 'numero_compte', 'libelle', 'classe', 'type_compte',
            'compte_parent', 'description', 'actif', 'date_creation',
            'niveau', 'nombre_sous_comptes',
        ]
        read_only_fields = ['id', 'date_creation']

    def get_nombre_sous_comptes(self, obj):
        return obj.sous_comptes.count()


class CompteComptableArborescenceSerializer(serializers.ModelSerializer):
    """Serializer récursif pour l'arborescence du plan comptable."""
    sous_comptes = serializers.SerializerMethodField()
    niveau = serializers.ReadOnlyField()

    class Meta:
        model = CompteComptable
        fields = [
            'id', 'numero_compte', 'libelle', 'classe', 'type_compte',
            'actif', 'niveau', 'sous_comptes',
        ]

    def get_sous_comptes(self, obj):
        enfants = obj.sous_comptes.filter(actif=True).order_by('numero_compte')
        return CompteComptableArborescenceSerializer(enfants, many=True).data


class CompteComptableListSerializer(serializers.ModelSerializer):
    """Serializer léger pour les listes déroulantes."""
    class Meta:
        model = CompteComptable
        fields = ['id', 'numero_compte', 'libelle', 'classe', 'type_compte']


# ===================== JOURNAL =====================

class JournalSerializer(serializers.ModelSerializer):
    """Serializer complet pour Journal."""
    compte_contrepartie_detail = CompteComptableListSerializer(
        source='compte_contrepartie', read_only=True
    )
    nombre_ecritures = serializers.SerializerMethodField()

    class Meta:
        model = Journal
        fields = [
            'id', 'code', 'libelle', 'description',
            'compte_contrepartie', 'compte_contrepartie_detail',
            'actif', 'date_creation', 'nombre_ecritures',
        ]
        read_only_fields = ['id', 'date_creation']

    def get_nombre_ecritures(self, obj):
        return obj.ecritures.count()


class JournalListSerializer(serializers.ModelSerializer):
    """Serializer léger pour les listes."""
    class Meta:
        model = Journal
        fields = ['id', 'code', 'libelle']


# ===================== ÉCRITURE COMPTABLE =====================

class LigneEcritureSerializer(serializers.ModelSerializer):
    """Serializer pour LigneEcriture."""
    compte_detail = CompteComptableListSerializer(source='compte', read_only=True)
    compte_numero = serializers.CharField(source='compte.numero_compte', read_only=True)
    compte_libelle = serializers.CharField(source='compte.libelle', read_only=True)

    class Meta:
        model = LigneEcriture
        fields = [
            'id', 'compte', 'compte_detail', 'compte_numero', 'compte_libelle',
            'libelle', 'montant_debit', 'montant_credit',
        ]


class _ReferenceEcritureMixin:
    """Champs communs : numéro de pièce, statut de contre-passation, liens."""

    def get_contre_passation_de_reference(self, obj):
        origine = obj.contre_passation_de
        return origine.reference if origine else None

    def get_contre_passation(self, obj):
        try:
            inverse = obj.contre_passation
        except EcritureComptable.DoesNotExist:
            return None
        return {
            'id': inverse.id,
            'reference': inverse.reference,
            'motif': inverse.motif_contre_passation,
            'date_validation': inverse.date_validation,
            'valide_par_nom': inverse.valide_par_nom,
        }


class EcritureComptableSerializer(_ReferenceEcritureMixin, serializers.ModelSerializer):
    """
    Serializer complet pour EcritureComptable avec lignes imbriquées.

    La création passe par le moteur d'écritures (apps/comptabilite/moteur.py) :
    une écriture est toujours créée en brouillon, puis validée par l'action
    « valider ». Le statut et le numéro de pièce ne se saisissent jamais.
    """
    lignes = LigneEcritureSerializer(many=True)
    journal_detail = JournalListSerializer(source='journal', read_only=True)
    journal_code = serializers.CharField(source='journal.code', read_only=True)
    journal_libelle = serializers.CharField(source='journal.libelle', read_only=True)
    comptable_nom = serializers.CharField(source='created_by_nom', read_only=True)
    total_debit = serializers.ReadOnlyField()
    total_credit = serializers.ReadOnlyField()
    est_equilibree = serializers.ReadOnlyField()
    reference = serializers.ReadOnlyField()
    est_contre_passee = serializers.ReadOnlyField()
    contre_passation_de_reference = serializers.SerializerMethodField()
    contre_passation = serializers.SerializerMethodField()

    class Meta:
        model = EcritureComptable
        fields = [
            'id', 'numero_ecriture', 'numero_piece', 'reference', 'date_ecriture', 'libelle',
            'journal', 'journal_detail', 'journal_code', 'journal_libelle',
            'exercice', 'statut',
            'piece_justificative', 'quittance_id', 'bon_commande_id',
            'ordre_paiement_id', 'created_by', 'created_by_nom', 'comptable_nom',
            'date_creation', 'date_validation', 'valide_par_nom',
            'total_debit', 'total_credit', 'est_equilibree',
            'contre_passation_de', 'contre_passation_de_reference', 'motif_contre_passation',
            'est_contre_passee', 'contre_passation',
            'lignes',
        ]
        read_only_fields = [
            'id', 'numero_ecriture', 'numero_piece', 'statut', 'date_creation', 'date_validation',
            'valide_par_nom', 'comptable_nom', 'contre_passation_de', 'motif_contre_passation',
        ]

    @staticmethod
    def _lignes_prevues(lignes_data):
        from apps.comptabilite import moteur
        return [
            moteur.LignePrevue(
                compte=l.get('compte'),
                debit=l.get('montant_debit'),
                credit=l.get('montant_credit'),
                libelle=l.get('libelle') or '',
            )
            for l in lignes_data
        ]

    def validate_lignes(self, lignes):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from apps.comptabilite import moteur
        try:
            moteur.controler_lignes(self._lignes_prevues(lignes))
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        return lignes

    def create(self, validated_data):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from apps.comptabilite import moteur
        lignes_data = validated_data.pop('lignes')
        try:
            return moteur.enregistrer_ecriture(
                journal=validated_data.pop('journal'),
                date_ecriture=validated_data.pop('date_ecriture'),
                libelle=validated_data.pop('libelle'),
                exercice=validated_data.pop('exercice', None),
                piece_justificative=validated_data.pop('piece_justificative', None),
                created_by_nom=validated_data.pop('created_by_nom', None),
                lignes=self._lignes_prevues(lignes_data),
                valider=False,
                **{k: v for k, v in validated_data.items() if k in moteur.LIENS_AUTORISES},
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'error': exc.messages[0]})

    def update(self, instance, validated_data):
        """Seule une écriture en brouillon se modifie ; ses lignes sont alors remplacées."""
        from django.core.exceptions import ValidationError as DjangoValidationError
        from apps.comptabilite import moteur
        from config.tenant_routing.transactions import atomic_etablissement

        lignes_data = validated_data.pop('lignes', None)
        try:
            with atomic_etablissement():
                for champ, valeur in validated_data.items():
                    setattr(instance, champ, valeur)
                moteur.exercice_pour(instance.date_ecriture, instance.exercice)
                instance.save()
                if lignes_data is not None:
                    instance.lignes.all().delete()
                    for ligne in lignes_data:
                        LigneEcriture.objects.create(ecriture=instance, **ligne)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'error': exc.messages[0]})
        return instance


class EcritureComptableListSerializer(_ReferenceEcritureMixin, serializers.ModelSerializer):
    """Serializer léger pour la liste des écritures (avec les lignes, pour le détail)."""
    journal_code = serializers.CharField(source='journal.code', read_only=True)
    journal_libelle = serializers.CharField(source='journal.libelle', read_only=True)
    comptable_nom = serializers.CharField(source='created_by_nom', read_only=True)
    total_debit = serializers.ReadOnlyField()
    total_credit = serializers.ReadOnlyField()
    reference = serializers.ReadOnlyField()
    est_contre_passee = serializers.ReadOnlyField()
    contre_passation_de_reference = serializers.SerializerMethodField()
    contre_passation = serializers.SerializerMethodField()
    lignes = LigneEcritureSerializer(many=True, read_only=True)

    class Meta:
        model = EcritureComptable
        fields = [
            'id', 'numero_ecriture', 'numero_piece', 'reference', 'date_ecriture', 'libelle',
            'journal_code', 'journal_libelle', 'piece_justificative',
            'comptable_nom', 'statut', 'total_debit', 'total_credit',
            'date_validation', 'valide_par_nom',
            'contre_passation_de', 'contre_passation_de_reference', 'motif_contre_passation',
            'est_contre_passee', 'contre_passation',
            'lignes',
        ]


# ===================== EXERCICE COMPTABLE =====================

class ExerciceComptableSerializer(serializers.ModelSerializer):
    """Serializer pour ExerciceComptable."""
    est_ouvert = serializers.ReadOnlyField()
    nombre_ecritures = serializers.SerializerMethodField()
    code = serializers.SerializerMethodField()

    class Meta:
        model = ExerciceComptable
        fields = [
            'id', 'annee', 'code', 'date_debut', 'date_fin', 'statut',
            'resultat_net', 'date_cloture', 'cloture_par', 'cloture_par_nom', 'accord_par_nom', 'accord_date',
            'observations', 'date_creation',
            'est_ouvert', 'nombre_ecritures',
        ]
        # Année, dates et statut ne changent que par l'ouverture et la clôture (changement_exercice.py).
        read_only_fields = [
            'id', 'annee', 'date_debut', 'date_fin', 'statut', 'date_creation',
            'date_cloture', 'cloture_par', 'cloture_par_nom', 'resultat_net', 'accord_par_nom', 'accord_date',
        ]

    def get_code(self, obj):
        return f'EX-{obj.annee}'

    def get_nombre_ecritures(self, obj):
        return obj.ecritures.count()


class OuvertureExerciceSerializer(serializers.Serializer):
    """Demande d'ouverture : tout est facultatif, l'exercice suivant se déduit du dernier."""
    annee = serializers.IntegerField(required=False, min_value=2000, max_value=2100)
    date_debut = serializers.DateField(required=False)
    date_fin = serializers.DateField(required=False)
    observations = serializers.CharField(required=False, allow_blank=True, allow_null=True)


# ===================== BUDGET PRÉVISIONNEL =====================

class BudgetPrevisionnelSerializer(serializers.ModelSerializer):
    """Serializer pour BudgetPrevisionnel."""
    montant_disponible = serializers.ReadOnlyField()
    taux_consommation = serializers.ReadOnlyField()
    exercice_annee = serializers.IntegerField(source='exercice.annee', read_only=True)
    categorie_libelle = serializers.CharField(source='categorie.libelle', read_only=True)

    class Meta:
        model = BudgetPrevisionnel
        fields = [
            'id', 'exercice', 'exercice_annee', 'categorie', 'categorie_libelle',
            'libelle', 'service_hospitalier', 'service_hospitalier_id',
            'montant_prevu', 'montant_consomme', 'priorite',
            'observations', 'date_creation', 'date_modification',
            'montant_disponible', 'taux_consommation',
        ]
        # Le montant consommé vient des dépenses réelles, il ne se saisit pas.
        read_only_fields = ['id', 'montant_consomme', 'date_creation', 'date_modification']
        validators = []  # l'unicité est vérifiée ci-dessous, avec un message clair et sans service aussi

    def validate_montant_prevu(self, montant):
        if montant <= 0:
            raise serializers.ValidationError("Le montant du budget doit être supérieur à zéro.")
        return montant

    def validate_service_hospitalier(self, service):
        return (service or '').strip() or None

    def validate(self, donnees):
        from apps.comptabilite.flux_operationnels import codes_equivalents

        def valeur(champ):
            return donnees.get(champ, getattr(self.instance, champ, None))
        exercice, categorie, service = valeur('exercice'), valeur('categorie'), valeur('service_hospitalier')
        if self.instance and exercice != self.instance.exercice:
            raise serializers.ValidationError({'exercice': "Un budget ne change pas d'année : définissez-en un autre."})
        if exercice.statut != 'ouvert':
            raise serializers.ValidationError({'exercice': f"L'exercice {exercice.annee} est clôturé : son budget ne change plus."})
        doublons = BudgetPrevisionnel.objects.filter(
            exercice=exercice, categorie__code__in=codes_equivalents(categorie.code), service_hospitalier=service,
        ).exclude(pk=getattr(self.instance, 'pk', None))
        if doublons.exists():
            raise serializers.ValidationError({'categorie': (
                f"Un budget « {categorie.libelle} » existe déjà pour ce service en {exercice.annee} : modifiez-le.")})
        if self.instance and self.instance.montant_consomme > 0 and categorie != self.instance.categorie:
            raise serializers.ValidationError({'categorie': "Ce budget est déjà entamé : sa catégorie ne change plus."})
        if self.instance and 'montant_prevu' in donnees and valeur('montant_prevu') < self.instance.montant_consomme:
            raise serializers.ValidationError({'montant_prevu': (
                f"{int(self.instance.montant_consomme)} FCFA sont déjà dépensés : le budget ne peut pas être inférieur.")})
        return donnees


# ===================== PRESTATION DE SERVICE =====================

class PrestationDeServiceSerializer(serializers.ModelSerializer):
    """Serializer pour PrestationDeService."""
    compte_comptable_detail = CompteComptableListSerializer(
        source='compte_comptable', read_only=True
    )

    class Meta:
        model = PrestationDeService
        fields = [
            'id', 'code', 'libelle', 'type_prestation',
            'service_hospitalier', 'service_hospitalier_id',
            'tarif', 'duree_min_jours', 'duree_max_jours',
            'compte_comptable', 'compte_comptable_detail',
            'description', 'actif', 'date_creation',
        ]
        read_only_fields = ['id', 'date_creation']


# ===================== AUDIT LOG =====================

class AuditLogSerializer(serializers.ModelSerializer):
    """Serializer pour AuditLog."""
    class Meta:
        model = AuditLog
        fields = [
            'id', 'date_action', 'utilisateur_id', 'utilisateur_nom', 'role_utilisateur',
            'action', 'module', 'objet_id', 'objet_reference',
            'description', 'donnees_avant', 'donnees_apres', 'adresse_ip',
        ]
        read_only_fields = ['id', 'date_action']
