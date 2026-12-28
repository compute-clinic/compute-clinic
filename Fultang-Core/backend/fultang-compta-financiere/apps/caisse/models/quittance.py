"""
Modèle Quittance — Reçu de paiement patient.
App: caisse | Responsable: Charles-Henry
"""
from django.db import models
from django.db import transaction
from config.tenant_routing.transactions import atomic_etablissement, on_commit_etablissement


class Quittance(models.Model):
    TYPE_RECETTE_CHOICES = [
        ('consultation', 'Consultation'),
        ('hospitalisation', 'Hospitalisation'),
        ('laboratoire', 'Laboratoire'),
        ('pharmacie', 'Pharmacie'),
        ('imagerie', 'Imagerie'),
        ('chirurgie', 'Chirurgie'),
        ('autre', 'Autre'),
    ]
    MODE_PAIEMENT_CHOICES = [
        ('especes', 'Espèces'),
        ('cheque', 'Chèque'),
        ('carte', 'Carte Bancaire'),
        ('mobile_money', 'Mobile Money'),
        ('virement', 'Virement Bancaire'),
        ('assurance', 'Assurance'),
    ]

    numero = models.CharField(
        max_length=20, unique=True, editable=False,
        verbose_name="Numéro de quittance",
        help_text="Auto-généré : QT-YYYY-NNNNN"
    )
    montant = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Montant total")
    motif = models.CharField(max_length=300, verbose_name="Motif")
    type_recette = models.CharField(max_length=20, choices=TYPE_RECETTE_CHOICES, verbose_name="Type de recette")
    mode_paiement = models.CharField(max_length=20, choices=MODE_PAIEMENT_CHOICES, verbose_name="Mode de paiement")

    # Statuts
    est_validee = models.BooleanField(default=False, verbose_name="Validée par le caissier")
    est_urgence = models.BooleanField(default=False, verbose_name="Urgence (paiement différé)")
    est_comptabilisee = models.BooleanField(default=False, verbose_name="Comptabilisée")

    # Assurance
    est_assure = models.BooleanField(default=False, verbose_name="Patient assuré")
    taux_couverture = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="Taux couverture (%)")
    montant_assurance = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, verbose_name="Part assurance")
    montant_patient = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, verbose_name="Part patient")
    assurance_id = models.IntegerField(null=True, blank=True, verbose_name="ID Assurance", help_text="# EXT")

    # Compte tiers (assureur ou 411 clients divers)
    compte_tiers = models.ForeignKey(
        'comptabilite.CompteComptable',
        on_delete=models.PROTECT,
        null=True, blank=True,
        related_name='quittances_tiers',
        verbose_name="Compte tiers"
    )

    # Journal déterminé par mode de paiement
    journal = models.ForeignKey(
        'comptabilite.Journal',
        on_delete=models.PROTECT,
        null=True, blank=True,
        related_name='quittances',
        verbose_name="Journal comptable"
    )
    exercice = models.ForeignKey(
        'comptabilite.ExerciceComptable',
        on_delete=models.PROTECT,
        null=True, blank=True,
        related_name='quittances',
        verbose_name="Exercice comptable"
    )

    # Champs externes (EXT)
    caissier_id = models.IntegerField(null=True, blank=True, verbose_name="ID Caissier", help_text="# EXT")
    caissier_uuid = models.CharField(
        max_length=36, null=True, blank=True, verbose_name="Identifiant du caissier",
        help_text="# EXT : identifiant (UUID) de l'agent au service du personnel ; caissier_id (entier) "
                  "ne pouvait pas le contenir et restait vide.",
    )
    patient_id = models.CharField(max_length=36, null=True, blank=True, verbose_name="ID Patient", help_text="# EXT UUID ou référence")
    session_id = models.IntegerField(null=True, blank=True, verbose_name="ID Session", help_text="# EXT")
    visite_id = models.CharField(
        max_length=36, null=True, blank=True, verbose_name="ID Visite",
        help_text="# EXT : visite du suivi médical payée par cette quittance",
    )
    # Actes réglés par cette quittance (« visite-<id> », « examen-<id> », « medicament-<id> »).
    # Avant, la caisse comparait seulement le total payé au total des actes : un acte
    # jamais encaissé pouvait passer « Payé » (CLO-4). Reprise de notre correction du 28/11.
    prestations = models.JSONField(
        default=list, blank=True, verbose_name="Actes payés",
        help_text="Identifiants des actes réglés par cette quittance (ex. « examen-<uuid> »).",
    )
    couvre_consultation = models.BooleanField(
        default=False, verbose_name="Couvre la consultation",
        help_text="La quittance règle la consultation de la visite : sa validation débloque la visite.",
    )

    # ── Reçu et règlement d'une facture (feuille de route 2.1 et 2.2) ─────
    numero_recu = models.CharField(
        max_length=20, unique=True, null=True, blank=True, editable=False, verbose_name="Numéro de reçu",
        help_text="REC-<exercice>-NNNNNN : attribué à la validation, sans trou, jamais réutilisé",
    )
    facture = models.ForeignKey(
        'caisse.FacturePatient', on_delete=models.PROTECT, null=True, blank=True, related_name='reglements',
        verbose_name="Facture réglée", help_text="Lettrage : la facture que ce règlement paie, en tout ou en partie",
    )
    payeur = models.CharField(max_length=200, blank=True, default='', verbose_name="Payeur")
    montant_excedent = models.DecimalField(
        max_digits=15, decimal_places=2, default=0, verbose_name="Trop-perçu",
        help_text="Part du montant reçu au-delà du solde dû, autorisée explicitement")
    excedent_autorise_par = models.CharField(max_length=200, blank=True, default='', verbose_name="Excédent autorisé par")
    date_validation = models.DateTimeField(null=True, blank=True, verbose_name="Date de validation")
    valide_par_nom = models.CharField(max_length=200, blank=True, default='', verbose_name="Validé par")
    caisse = models.ForeignKey(
        'caisse.CaisseJournaliere', on_delete=models.PROTECT, null=True, blank=True, related_name='quittances',
        verbose_name="Caisse qui a encaissé",
    )
    # Un reçu validé ne se modifie pas : il s'annule, garde son numéro, et un nouveau reçu est émis.
    est_annulee = models.BooleanField(default=False, verbose_name="Annulé")
    motif_annulation = models.CharField(max_length=300, blank=True, default='', verbose_name="Motif d'annulation")
    annulee_par = models.CharField(max_length=200, blank=True, default='', verbose_name="Annulé par")
    date_annulation = models.DateTimeField(null=True, blank=True, verbose_name="Date d'annulation")
    caisse_annulation = models.ForeignKey(
        'caisse.CaisseJournaliere', on_delete=models.PROTECT, null=True, blank=True,
        related_name='quittances_annulees', verbose_name="Caisse qui a rendu l'argent",
    )

    date_creation = models.DateTimeField(auto_now_add=True, verbose_name="Date de création")
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Quittance"
        verbose_name_plural = "Quittances"
        ordering = ['-date_creation']

    def __str__(self):
        return f"{self.reference} — {self.montant} FCFA ({self.mode_paiement})"

    @property
    def reference(self):
        """Numéro à afficher : celui du reçu dès la validation, sinon le numéro provisoire."""
        return self.numero_recu or self.numero

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = self._generer_numero()
        # Calcul automatique parts assurance/patient. Règlement d'une facture : le montant
        # est déjà la part de l'assureur (facturation.encaisser), rien à recalculer.
        if self.est_assure and self.taux_couverture and not self.facture_id:
            self.montant_assurance = round(self.montant * self.taux_couverture / 100, 2)
            self.montant_patient = self.montant - self.montant_assurance
        super().save(*args, **kwargs)

    def _generer_numero(self):
        from datetime import datetime
        annee = datetime.now().year
        prefix = f"QT-{annee}-"
        with atomic_etablissement():
            dernier = Quittance.objects.select_for_update().filter(
                numero__startswith=prefix
            ).order_by('-numero').first()
            seq = 1
            if dernier:
                try:
                    seq = int(dernier.numero.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    seq = 1
        return f"{prefix}{seq:05d}"
