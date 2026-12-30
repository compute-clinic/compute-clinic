import secrets
import uuid
from datetime import timedelta

from django.db import models
from django.utils import timezone

class GradeInfirmier(models.TextChoices):
    IDE = 'IDE', 'IDE'
    ISP = 'ISP', 'ISP'
    INFIRMIER_ASSISTANT_PRINCIPAL = 'INFIRMIER_ASSISTANT_PRINCIPAL', 'Infirmier Assistant Principal'
    INFIRMIER_ANESTHESISTE = 'INFIRMIER_ANESTHESISTE', 'Infirmier Anesthésiste'
    INFIRMIER_BREVETE = 'INFIRMIER_BREVETE', 'Infirmier Breveté'
    AUTRE = 'AUTRE', 'Autre'

class Langue(models.TextChoices):
    ANGLAIS = 'ANGLAIS', 'Anglais'
    FRANCAIS = 'FRANCAIS', 'Français'
    AUTRES = 'AUTRES', 'Autres'

class NiveauAccreditation(models.TextChoices):
    TECHNICIEN_ASSISTANT = 'TECHNICIEN_ASSISTANT', 'Technicien Assistant'
    CADRE_COMPTABLE = 'CADRE_COMPTABLE', 'Cadre Comptable'
    EXPERT_COMPTABLE = 'EXPERT_COMPTABLE', 'Expert Comptable'
    CERTIFICATIONS_PROFESSIONNELLES = 'CERTIFICATIONS_PROFESSIONNELLES', 'Certifications Professionnelles'
    AUTRE = 'AUTRE', 'Autre'

class SpecialiteLabo(models.TextChoices):
    PARASITOLOGIE_MYCOLOGIE = 'PARASITOLOGIE_MYCOLOGIE', 'Parasitologie Mycologie'
    HEMATOLOGIE = 'HEMATOLOGIE', 'Hématologie'
    BIOCHIMIE_CLINIQUE = 'BIOCHIMIE_CLINIQUE', 'Biochimie Clinique'
    BACTERIOLOGIE_VIROLOGIE = 'BACTERIOLOGIE_VIROLOGIE', 'Bactériologie Virologie'
    IMMUNOLOGIE_SERO_IMMUNOLOGIE = 'IMMUNOLOGIE_SERO_IMMUNOLOGIE', 'Immunologie Séro-Immunologie'
    AUTRE = 'AUTRE', 'Autre'

class Statut(models.TextChoices):
    ACTIF = 'Actif', 'Actif'
    CONGE = 'Congé', 'Congé'
    SUSPENDU = 'Suspendu', 'Suspendu'
    LICENCIE = 'Licencié', 'Licencié'
    RETRAITE = 'Retraité', 'Retraité'
    AUTRE = 'Autre', 'Autre'


def _sans_accent(texte):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', texte) if unicodedata.category(c) != 'Mn').lower()


def normaliser_statut(valeur):
    """Valeur exacte du modèle pour un statut écrit librement (« actif », « conge »,
    « LICENCIE »…), ou None s'il n'en désigne aucun (IP-S1-03)."""
    if valeur is None:
        return None
    cle = _sans_accent(str(valeur).strip())
    for choix in Statut.values:
        if _sans_accent(choix) == cle:
            return choix
    return None

class Service(models.Model):
    id_service = models.AutoField(primary_key=True)
    nom_service = models.CharField(max_length=100)
    code_analytique = models.CharField(max_length=100)
    desc_service = models.TextField(blank=True, default='')
    chef_service_id = models.UUIDField(null=True, blank=True)
    date_creation = models.DateField(auto_now_add=True)
    date_decret = models.DateField(null=True, blank=True)
    reference_decret = models.CharField(max_length=100, blank=True, default='')
    # Nomination du chef par le directeur (Sprint 2) : qui et quand.
    chef_nomme_par_id = models.UUIDField(null=True, blank=True)
    date_nomination_chef = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.nom_service


class Prime(models.Model):
    """Prime pouvant couvrir plusieurs services (CORR-A5-008)."""
    id_prime = models.AutoField(primary_key=True)
    personnel_id = models.UUIDField(db_index=True)
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name='primes')
    montant_fcfa = models.DecimalField(max_digits=12, decimal_places=2)
    motif = models.CharField(max_length=255, blank=True, default='')
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "Prime"
        verbose_name_plural = "Primes"

    def __str__(self):
        return f"Prime {self.montant_fcfa} FCFA — service {self.service_id}"

class Personnel(models.Model):
    id_personnel = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Tenant (établissement) auquel appartient ce compte — Tenant Registry
    # (tenant-service), pas de ForeignKey : bases de données distinctes.
    # editable=False : DRF exclut automatiquement ce champ de l'écriture sur
    # tous les serializers `fields = '__all__'` existants, donc aucun client
    # ne peut jamais définir son propre tenant_id via l'API CRUD.
    # OBLIGATOIRE : tout agent appartient à un établissement (BF-33, RG-PI-01).
    # Les anciens comptes sans établissement ont été rattachés à l'hôpital
    # principal (migration 0012) ; la base refuse désormais un compte sans établissement.
    tenant_id = models.UUIDField(editable=False, db_index=True)

    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    date_naissance = models.DateField()
    adresse = models.TextField()
    email = models.EmailField()
    contact = models.CharField(max_length=50)
    matricule = models.CharField(max_length=50)
    date_embauche = models.DateField()
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.ACTIF)
    mot_de_passe = models.CharField(max_length=255)
    # Vrai quand le mot de passe a été fixé par quelqu'un d'autre (création,
    # réinitialisation) : l'agent doit le changer à sa prochaine connexion (IP-S1-03).
    doit_changer_mot_de_passe = models.BooleanField(default=False)

    # Le personnel n'est plus obligé d'appartenir à un service
    service = models.ForeignKey(Service, on_delete=models.SET_NULL, null=True, blank=True, related_name='%(class)s_personnels')

    class Meta:
        abstract = True
        # email/matricule ne sont plus uniques globalement mais par tenant :
        # une même personne dans deux établissements = deux comptes distincts
        # (pas de pool d'utilisateurs partagé entre tenants).
        constraints = [
            models.UniqueConstraint(fields=['tenant_id', 'email'], name='%(app_label)s_%(class)s_unique_email_per_tenant'),
            models.UniqueConstraint(fields=['tenant_id', 'matricule'], name='%(app_label)s_%(class)s_unique_matricule_per_tenant'),
        ]

    def modifierProfil(self):
        pass

    def seConnecter(self):
        return True


class Medecin(Personnel):
    specialite = models.CharField(max_length=100)
    numero_ordre = models.CharField(max_length=50)

class MedecinGeneraliste(Personnel):
    """
    Médecin généraliste : praticien de premier recours sans spécialité restreinte.
    Son rôle dans le système est 'MedecinGeneraliste'.
    """
    numero_ordre = models.CharField(
        max_length=50,
        verbose_name="Numéro d'ordre",
        help_text="Numéro d'inscription à l'Ordre National des Médecins du Cameroun"
    )
    zone_couverte = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name="Zone couverte",
        help_text="Secteur ou quartier de rattachement du médecin généraliste"
    )

    class Meta:
        verbose_name = "Médecin Généraliste"
        verbose_name_plural = "Médecins Généralistes"

class Infirmiere(Personnel):
    grade = models.CharField(max_length=50, choices=GradeInfirmier.choices)

class Receptionniste(Personnel):
    langues_parlees = models.JSONField(default=list)

class ComptableFinancier(Personnel):
    niveau_accreditation = models.CharField(max_length=100, choices=NiveauAccreditation.choices)

class ComptableMatiere(Personnel):
    pass

class Caissier(Personnel):
    """
    Modèle dédié au poste Caissier (service fonctionnel CAISSE) — avant ce
    correctif, aucun modèle propre n'existait pour ce poste : la création
    d'un « Caissier » via le formulaire Personnel créait en réalité un
    `ComptableFinancier` (bug de mapping, voir POSTE_MODEL_MAP dans
    views.py), routant la personne vers le dashboard Comptabilité
    Financière au lieu du dashboard Caisse.
    """
    pass

class Laborantin(Personnel):
    specialite_labo = models.CharField(max_length=100, choices=SpecialiteLabo.choices)

class Pharmacien(Personnel):
    numero_licence = models.CharField(max_length=100)

class Directeur(Personnel):
    pass

class Admin(Personnel):
    # Onboarding sécurisé de l'administrateur (Cycle de vie du tenant) :
    # `True` par défaut pour ne rien changer au comportement des comptes
    # Admin existants/créés par tout autre chemin — seul le compte créé via
    # `CreateFirstAdminView` (le tout premier admin d'un établissement) est
    # explicitement mis à `False` tant qu'il n'a pas défini son propre mot
    # de passe via `AdminActivationToken`. N'affecte AUCUN autre type de
    # Personnel (champ propre à `Admin`, pas à la base abstraite).
    compte_active = models.BooleanField(default=True)

    # Défini par l'administrateur lui-même pendant l'activation
    # (AdminActivationCompleteView) — ne remplace PAS `email` comme
    # identifiant de connexion (AuthVerifyView continue de matcher par
    # email, inchangé) : uniquement une donnée de profil supplémentaire,
    # affichée/utilisable par l'administrateur. `null=True` : aucun compte
    # Admin existant (créé avant ce champ, ou par un autre chemin que
    # l'onboarding) n'est affecté — la contrainte d'unicité ci-dessous
    # n'empêche jamais deux `NULL` de coexister (comportement standard
    # Postgres, déjà exploité ailleurs dans ce modèle pour `tenant_id`).
    username = models.CharField(max_length=150, blank=True, null=True)

    class Meta(Personnel.Meta):
        # Étend (jamais ne remplace) les contraintes de la base abstraite
        # (email/matricule uniques par tenant) — ajoute la même règle pour
        # `username`, propre à Admin.
        constraints = Personnel.Meta.constraints + [
            models.UniqueConstraint(fields=['tenant_id', 'username'], name='api_admin_unique_username_per_tenant'),
        ]

    def creerCompteUtilisateur(self):
        pass

    def reinitialiserMotDePasse(self):
        pass


def _generate_activation_token():
    return secrets.token_urlsafe(32)


def _default_activation_expiry():
    return timezone.now() + timedelta(hours=72)


class AdminActivationToken(models.Model):
    """
    Token d'activation à usage unique du tout premier compte Admin d'un
    établissement (Cycle de vie du tenant — onboarding admin sécurisé).

    Remplace l'envoi du mot de passe temporaire en clair par email :
    l'Admin définit lui-même son mot de passe en ouvrant ce lien. Ne crée
    JAMAIS de compte — l'Admin existe déjà (`compte_active=False`) au
    moment où ce token est émis ; ce modèle ne fait que permettre de le
    finaliser une seule fois.

    Vit dans la MÊME base tenant que l'`Admin` qu'il protège (app `api`,
    donc routée par `TenantDatabaseRouter` exactement comme `Admin`) —
    la ForeignKey directe est donc sûre (jamais une relation inter-service).
    `tenant_id` est dénormalisé depuis `admin.tenant_id` volontairement :
    l'activation vérifie explicitement la cohérence token/admin/tenant
    (§4.12 de la mission) plutôt que de faire confiance implicitement à la
    relation — défense en profondeur, pas une redondance inutile.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin = models.ForeignKey(Admin, on_delete=models.CASCADE, related_name='activation_tokens')
    tenant_id = models.UUIDField(db_index=True)
    token = models.CharField(max_length=64, unique=True, default=_generate_activation_token, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_default_activation_expiry)
    used_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    @property
    def is_used(self) -> bool:
        return self.used_at is not None

class ResponsableRH(Personnel):
    """Ressources humaines — recrutement et affectation (sans création de service)."""


class TypeDocumentPersonnel(models.TextChoices):
    CNI = 'CNI', "Pièce d'identité"
    CV = 'CV', 'Curriculum vitae'
    DIPLOME = 'DIPLOME', 'Diplôme'
    CONTRAT = 'CONTRAT', 'Contrat de travail'
    ATTESTATION = 'ATTESTATION', 'Attestation'
    PHOTO = 'PHOTO', "Photo d'identité"
    CERTIFICAT = 'CERTIFICAT', 'Certificat médical'
    AUTRE = 'AUTRE', 'Autre'


def _chemin_papier_personnel(instance, filename):
    return f"papiers/{instance.personnel_id}/{filename}"


class DocumentPersonnel(models.Model):
    """Pièce du dossier RH d'un agent (recrutement et suivi)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant_id = models.UUIDField(editable=False, db_index=True)
    personnel_id = models.UUIDField(db_index=True)
    type_document = models.CharField(
        max_length=20,
        choices=TypeDocumentPersonnel.choices,
        default=TypeDocumentPersonnel.AUTRE,
    )
    libelle = models.CharField(max_length=255, blank=True, default='')
    fichier = models.FileField(upload_to=_chemin_papier_personnel)
    date_depot = models.DateTimeField(auto_now_add=True)
    depose_par_id = models.UUIDField(null=True, blank=True)

    class Meta:
        verbose_name = 'Document personnel'
        verbose_name_plural = 'Documents personnel'
        ordering = ['-date_depot']

    def __str__(self):
        return f"{self.get_type_document_display()} — {self.personnel_id}"


class StatutDemandeService(models.TextChoices):
    SOUMISE = 'SOUMISE', 'Soumise au directeur'
    SIGNEE_DIRECTEUR = 'SIGNEE_DIRECTEUR', 'Signée par le directeur'
    ENVOYEE_PLATEFORME = 'ENVOYEE_PLATEFORME', 'Envoyée à CompuClinic'
    APPROUVEE = 'APPROUVEE', 'Service créé'
    REJETEE = 'REJETEE', 'Rejetée'


class DemandeService(models.Model):
    """
    Demande d'ouverture d'un service hospitalier — le tenant ne crée pas
    le service lui-même : validation directeur puis plateforme CompuClinic.
    """
    id_demande = models.AutoField(primary_key=True)
    tenant_id = models.UUIDField(db_index=True)
    nom_service_propose = models.CharField(max_length=100)
    desc_service = models.TextField(blank=True, default='')
    code_analytique_propose = models.CharField(max_length=100, blank=True, default='')
    statut = models.CharField(
        max_length=32,
        choices=StatutDemandeService.choices,
        default=StatutDemandeService.SOUMISE,
    )
    demandeur_id = models.UUIDField(db_index=True)
    demandeur_email = models.EmailField(blank=True, default='')
    commentaire_admin = models.TextField(blank=True, default='')
    signature_directeur_id = models.UUIDField(null=True, blank=True)
    commentaire_directeur = models.TextField(blank=True, default='')
    date_signature_directeur = models.DateTimeField(null=True, blank=True)
    date_envoi_plateforme = models.DateTimeField(null=True, blank=True)
    date_traitement_plateforme = models.DateTimeField(null=True, blank=True)
    service_cree_id = models.IntegerField(null=True, blank=True)
    motif_rejet = models.TextField(blank=True, default='')
    date_creation = models.DateTimeField(auto_now_add=True)
    date_maj = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Demande de service'
        verbose_name_plural = 'Demandes de service'
        ordering = ['-date_creation']

    def __str__(self):
        return f"{self.nom_service_propose} ({self.statut})"


# ---------------------------------------------------------------------------
# Gestion des ressources humaines (RG-PI-02, BF-32, RH-3) : contrats, congés,
# planning et paie. Chaque établissement a sa propre base (routage par
# établissement) : pas de tenant_id ici, comme pour les primes.
# ---------------------------------------------------------------------------

class TypeContrat(models.TextChoices):
    CDI = 'CDI', 'Contrat à durée indéterminée'
    CDD = 'CDD', 'Contrat à durée déterminée'
    STAGE = 'STAGE', 'Stage'
    VACATION = 'VACATION', 'Vacation'
    PRESTATION = 'PRESTATION', 'Prestation de service'


class StatutContrat(models.TextChoices):
    EN_COURS = 'EN_COURS', 'En cours'
    TERMINE = 'TERMINE', 'Terminé'
    RESILIE = 'RESILIE', 'Résilié'


class Contrat(models.Model):
    """Contrat de travail d'un agent ; un seul contrat en cours à la fois."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    personnel_id = models.UUIDField(db_index=True)
    type_contrat = models.CharField(max_length=20, choices=TypeContrat.choices)
    poste_occupe = models.CharField(max_length=100, blank=True, default='')
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True, help_text="Vide pour un CDI")
    salaire_base = models.DecimalField(max_digits=12, decimal_places=2, help_text="Salaire mensuel de base, FCFA")
    statut = models.CharField(max_length=20, choices=StatutContrat.choices, default=StatutContrat.EN_COURS)
    observations = models.TextField(blank=True, default='')
    cree_par_id = models.UUIDField(null=True, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_maj = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_debut']

    def __str__(self):
        return f"{self.type_contrat} {self.personnel_id} depuis {self.date_debut}"


# Jours fériés fixes au Cameroun (jour, mois) ; les fêtes mobiles (Pâques, Ascension, fêtes musulmanes)
# ne sont pas comptées : à ajouter si le RH le demande.
JOURS_FERIES_FIXES = {(1, 1), (11, 2), (1, 5), (20, 5), (15, 8), (25, 12)}


def jours_ouvrables(debut, fin):
    """Jours ouvrables de debut à fin inclus : tous les jours sauf le dimanche et les jours fériés fixes."""
    import datetime as _dt
    total, jour = 0, debut
    while jour <= fin:
        if jour.weekday() != 6 and (jour.day, jour.month) not in JOURS_FERIES_FIXES:
            total += 1
        jour += _dt.timedelta(days=1)
    return total


class TypeConge(models.TextChoices):
    ANNUEL = 'ANNUEL', 'Congé annuel'
    MALADIE = 'MALADIE', 'Congé maladie'
    MATERNITE = 'MATERNITE', 'Congé de maternité'
    PATERNITE = 'PATERNITE', 'Congé de paternité'
    EXCEPTIONNEL = 'EXCEPTIONNEL', 'Permission exceptionnelle'
    SANS_SOLDE = 'SANS_SOLDE', 'Congé sans solde'


class StatutConge(models.TextChoices):
    DEMANDE = 'DEMANDE', 'Demandé'
    APPROUVE = 'APPROUVE', 'Approuvé'
    REFUSE = 'REFUSE', 'Refusé'
    ANNULE = 'ANNULE', 'Annulé'


class Conge(models.Model):
    """Demande de congé : l'agent (ou le RH pour lui) la dépose, le RH la décide."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    personnel_id = models.UUIDField(db_index=True)
    type_conge = models.CharField(max_length=20, choices=TypeConge.choices, default=TypeConge.ANNUEL)
    date_debut = models.DateField()
    date_fin = models.DateField()
    motif = models.TextField(blank=True, default='')
    statut = models.CharField(max_length=20, choices=StatutConge.choices, default=StatutConge.DEMANDE)
    demande_par_id = models.UUIDField(null=True, blank=True)
    decide_par_id = models.UUIDField(null=True, blank=True)
    date_decision = models.DateTimeField(null=True, blank=True)
    commentaire_decision = models.TextField(blank=True, default='')
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date_debut']

    @property
    def nb_jours(self):
        """Jours ouvrables du congé : ni les dimanches ni les jours fériés fixes ne comptent."""
        return jours_ouvrables(self.date_debut, self.date_fin)

    @property
    def nb_jours_calendaires(self):
        return (self.date_fin - self.date_debut).days + 1


class Creneau(models.TextChoices):
    MATIN = 'MATIN', 'Matin (7 h – 15 h)'
    SOIR = 'SOIR', 'Soir (15 h – 23 h)'
    NUIT = 'NUIT', 'Nuit (23 h – 7 h)'
    GARDE_24H = 'GARDE_24H', 'Garde de 24 h'


class CreneauPlanning(models.Model):
    """Une ligne du planning : tel agent, tel jour, tel créneau, dans tel service."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    personnel_id = models.UUIDField(db_index=True)
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name='creneaux')
    date = models.DateField(db_index=True)
    creneau = models.CharField(max_length=20, choices=Creneau.choices)
    notes = models.CharField(max_length=255, blank=True, default='')
    cree_par_id = models.UUIDField(null=True, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'creneau']
        constraints = [
            models.UniqueConstraint(fields=['personnel_id', 'date', 'creneau'], name='creneau_unique_par_agent'),
        ]


class StatutFichePaie(models.TextChoices):
    BROUILLON = 'BROUILLON', 'Brouillon'
    VALIDEE = 'VALIDEE', 'Validée'


class FichePaie(models.Model):
    """Fiche de paie mensuelle calculée depuis le contrat, les primes et les congés sans solde."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    personnel_id = models.UUIDField(db_index=True)
    contrat = models.ForeignKey(Contrat, on_delete=models.SET_NULL, null=True, blank=True, related_name='fiches')
    periode = models.CharField(max_length=7, help_text="AAAA-MM")
    salaire_base = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_primes = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    retenue_absences = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    salaire_brut = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cotisation_sociale = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_a_payer = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    lignes = models.JSONField(default=list, blank=True)
    statut = models.CharField(max_length=20, choices=StatutFichePaie.choices, default=StatutFichePaie.BROUILLON)
    calcule_le = models.DateTimeField(auto_now=True)
    valide_par_id = models.UUIDField(null=True, blank=True)
    date_validation = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-periode']
        constraints = [
            models.UniqueConstraint(fields=['personnel_id', 'periode'], name='fiche_paie_unique_par_mois'),
        ]
