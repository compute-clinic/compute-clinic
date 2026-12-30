"""
Modèles EcritureComptable et LigneEcriture — Écritures en partie double.
App: comptabilite | Responsable: Passo

Intangibilité (feuille de route 1.1, écart API-1) : une écriture validée ne
peut plus être modifiée ni supprimée, et ses lignes non plus. La seule
correction possible est la contre-passation (voir apps/comptabilite/moteur.py).
"""
from django.db import models
from django.core.exceptions import ValidationError
from datetime import datetime


class EcritureIntangibleError(ValidationError):
    """Tentative de modifier ou de supprimer une écriture déjà validée."""


MESSAGE_INTANGIBLE = (
    "L'écriture {numero} est validée : elle ne peut plus être modifiée ni supprimée. "
    "Pour la corriger, utilisez la contre-passation."
)


def _statut_en_base(ecriture_id, using=None):
    """Statut enregistré en base (et non celui, peut-être modifié, de l'objet en mémoire)."""
    if not ecriture_id:
        return None
    manager = EcritureComptable._default_manager
    if using:
        manager = manager.using(using)
    return manager.filter(pk=ecriture_id).values_list('statut', flat=True).first()


class EcritureComptable(models.Model):
    """
    Écriture comptable en partie double.
    Chaque écriture contient au minimum 2 lignes (débit et crédit).
    Identifiant interne : EC-YYYY-NNNNN (à la création).
    Numéro de pièce : <JOURNAL>-<EXERCICE>-NNNNNN, attribué à la validation,
    continu par journal et par exercice (feuille de route 1.3).
    """

    STATUT_CHOICES = [
        ('brouillon', 'Brouillon'),
        ('validee', 'Validée'),
        ('annulee', 'Annulée'),
    ]

    numero_ecriture = models.CharField(
        max_length=20, unique=True, editable=False,
        verbose_name="Numéro d'écriture",
        help_text="Auto-généré : EC-YYYY-NNNNN"
    )
    date_ecriture = models.DateField(verbose_name="Date de l'écriture")
    libelle = models.CharField(max_length=300, verbose_name="Libellé de l'écriture")
    journal = models.ForeignKey(
        'comptabilite.Journal',
        on_delete=models.PROTECT,
        related_name='ecritures',
        verbose_name="Journal"
    )
    exercice = models.ForeignKey(
        'comptabilite.ExerciceComptable',
        on_delete=models.PROTECT,
        related_name='ecritures',
        verbose_name="Exercice comptable",
        null=True, blank=True
    )
    statut = models.CharField(
        max_length=20, choices=STATUT_CHOICES, default='brouillon',
        verbose_name="Statut"
    )
    piece_justificative = models.CharField(
        max_length=100, blank=True, null=True,
        verbose_name="Pièce justificative",
        help_text="Numéro de quittance, facture, bon de commande, etc."
    )
    # Lien optionnel vers la quittance ou le bon de commande source
    quittance_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Quittance source",
        help_text="# EXT — ID de la quittance dans l'app caisse"
    )
    bon_commande_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Bon de commande source",
        help_text="# EXT — ID du bon de commande dans l'app sorties"
    )
    ordre_paiement_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Ordre de paiement source",
        help_text="# EXT — ID de l'ordre de paiement dans l'app sorties"
    )
    depense_menue_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Dépense menue source",
        help_text="# EXT — ID de la dépense menue dans l'app caisse"
    )
    facture_patient_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Facture patient",
        help_text="# EXT — facture patient (app caisse) : la facture elle-même ou un de ses règlements (lettrage)"
    )
    avoir_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Avoir source",
        help_text="# EXT — ID de l'avoir dans l'app caisse"
    )
    caisse_id = models.IntegerField(
        null=True, blank=True,
        verbose_name="ID Caisse journalière",
        help_text="# EXT — caisse dont la clôture a constaté cet écart"
    )
    created_by = models.IntegerField(
        null=True, blank=True,
        verbose_name="Créé par",
        help_text="# EXT — ID numérique legacy (préférer created_by_nom)"
    )
    created_by_nom = models.CharField(
        max_length=200, blank=True, null=True,
        verbose_name="Créé par (nom)",
        help_text="Nom affiché du comptable / utilisateur ayant créé l'écriture"
    )
    date_creation = models.DateTimeField(auto_now_add=True, verbose_name="Date de création")
    date_validation = models.DateTimeField(
        null=True, blank=True,
        verbose_name="Date de validation"
    )
    # ── Numérotation continue (feuille de route 1.3) ──────────────────
    numero_piece = models.CharField(
        max_length=30, unique=True, null=True, blank=True, editable=False,
        verbose_name="Numéro de pièce",
        help_text="Attribué à la validation : <JOURNAL>-<EXERCICE>-NNNNNN, sans trou ni doublon"
    )
    # ── Traçabilité (principes de conception) ─────────────────────────
    valide_par_nom = models.CharField(
        max_length=200, blank=True, null=True,
        verbose_name="Validée par (nom)"
    )
    # ── Contre-passation (feuille de route 1.4) ───────────────────────
    # OneToOne : une écriture ne peut être contre-passée qu'une seule fois,
    # garanti par la base elle-même (contrainte d'unicité).
    # RESTRICT : l'écriture d'origine ne peut pas disparaître tant que sa
    # contre-passation existe (sauf si les deux sont supprimées ensemble).
    contre_passation_de = models.OneToOneField(
        'self',
        on_delete=models.RESTRICT,
        null=True, blank=True,
        related_name='contre_passation',
        verbose_name="Contre-passation de",
        help_text="Écriture d'origine que cette écriture annule"
    )
    motif_contre_passation = models.TextField(
        blank=True, null=True,
        verbose_name="Motif de la contre-passation"
    )

    class Meta:
        verbose_name = "Écriture Comptable"
        verbose_name_plural = "Écritures Comptables"
        ordering = ['-date_ecriture', '-numero_ecriture']

    def __str__(self):
        return f"{self.numero_ecriture} — {self.libelle} ({self.statut})"

    @property
    def reference(self):
        """Référence à afficher : le numéro de pièce s'il existe, sinon l'identifiant interne."""
        return self.numero_piece or self.numero_ecriture

    @property
    def est_contre_passee(self):
        """Vrai si une écriture de contre-passation annule celle-ci."""
        try:
            return self.contre_passation is not None
        except EcritureComptable.DoesNotExist:
            return False

    def save(self, *args, **kwargs):
        if self.pk and _statut_en_base(self.pk, kwargs.get('using')) == 'validee':
            raise EcritureIntangibleError(MESSAGE_INTANGIBLE.format(numero=self.reference))
        if not self.numero_ecriture:
            self.numero_ecriture = self._generer_numero()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if _statut_en_base(self.pk, kwargs.get('using')) == 'validee':
            raise EcritureIntangibleError(MESSAGE_INTANGIBLE.format(numero=self.reference))
        return super().delete(*args, **kwargs)

    def _generer_numero(self):
        """Génère le numéro d'écriture : EC-YYYY-NNNNN."""
        annee = datetime.now().year
        prefix = f"EC-{annee}-"
        dernier = EcritureComptable.objects.filter(
            numero_ecriture__startswith=prefix
        ).order_by('-numero_ecriture').first()
        if dernier:
            try:
                seq = int(dernier.numero_ecriture.split('-')[-1]) + 1
            except (ValueError, IndexError):
                seq = 1
        else:
            seq = 1
        return f"{prefix}{seq:05d}"

    @property
    def total_debit(self):
        """Total des débits de l'écriture."""
        return sum(l.montant_debit or 0 for l in self.lignes.all())

    @property
    def total_credit(self):
        """Total des crédits de l'écriture."""
        return sum(l.montant_credit or 0 for l in self.lignes.all())

    @property
    def est_equilibree(self):
        """Vérifie que total débits == total crédits (tolérance 0.01)."""
        return abs(self.total_debit - self.total_credit) < 0.01


class LigneEcriture(models.Model):
    """
    Ligne d'une écriture comptable.
    Une ligne ne peut avoir qu'un montant au débit OU au crédit, pas les deux.
    """

    ecriture = models.ForeignKey(
        EcritureComptable,
        on_delete=models.CASCADE,
        related_name='lignes',
        verbose_name="Écriture"
    )
    compte = models.ForeignKey(
        'comptabilite.CompteComptable',
        on_delete=models.PROTECT,
        related_name='lignes_ecriture',
        verbose_name="Compte comptable"
    )
    libelle = models.CharField(
        max_length=300, blank=True, null=True,
        verbose_name="Libellé de la ligne"
    )
    montant_debit = models.DecimalField(
        max_digits=15, decimal_places=2,
        null=True, blank=True, default=None,
        verbose_name="Montant débit"
    )
    montant_credit = models.DecimalField(
        max_digits=15, decimal_places=2,
        null=True, blank=True, default=None,
        verbose_name="Montant crédit"
    )

    class Meta:
        verbose_name = "Ligne d'Écriture"
        verbose_name_plural = "Lignes d'Écriture"
        ordering = ['id']

    def __str__(self):
        direction = "D" if self.montant_debit else "C"
        montant = self.montant_debit or self.montant_credit or 0
        return f"{self.compte} | {direction} {montant}"

    def _refuser_si_ecriture_validee(self, using=None):
        if _statut_en_base(self.ecriture_id, using) == 'validee':
            numero = (
                EcritureComptable._default_manager.filter(pk=self.ecriture_id)
                .values_list('numero_piece', 'numero_ecriture').first()
            )
            reference = (numero[0] or numero[1]) if numero else self.ecriture_id
            raise EcritureIntangibleError(MESSAGE_INTANGIBLE.format(numero=reference))

    def save(self, *args, **kwargs):
        self._refuser_si_ecriture_validee(kwargs.get('using'))
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        self._refuser_si_ecriture_validee(kwargs.get('using'))
        return super().delete(*args, **kwargs)

    def clean(self):
        """Valide qu'une ligne n'a pas simultanément un débit ET un crédit."""
        if self.montant_debit and self.montant_credit:
            raise ValidationError(
                "Une ligne ne peut pas avoir simultanément un montant au débit ET au crédit."
            )
        if not self.montant_debit and not self.montant_credit:
            raise ValidationError(
                "Une ligne doit avoir un montant au débit OU au crédit."
            )
