"""
Facture patient, avoirs et séries de numéros des pièces de caisse.
Feuille de route compta financière, package 2 (caisse et règlements).

- FacturePatient : ce que le patient doit pour des actes. Ses règlements sont les
  quittances qui la désignent (Quittance.facture) : c'est le lettrage.
- AvoirPatient : réduction ou annulation d'une facture, avec motif.
- SequencePieceCaisse : série continue par type de pièce et par exercice
  (REC-2027-000045 pour un reçu, FAC-… pour une facture, AV-… pour un avoir).

Les règles (montants, écritures, numéros) sont dans apps/caisse/facturation.py.
"""
from decimal import Decimal

from django.db import models
from django.db.models import Sum


class SequencePieceCaisse(models.Model):
    """Dernier numéro attribué d'une série (type de pièce, exercice)."""
    TYPE_CHOICES = [('REC', 'Reçu'), ('FAC', 'Facture patient'), ('AV', 'Avoir')]

    type_piece = models.CharField(max_length=5, choices=TYPE_CHOICES, verbose_name="Type de pièce")
    exercice = models.ForeignKey('comptabilite.ExerciceComptable', on_delete=models.PROTECT,
                                 related_name='sequences_caisse', verbose_name="Exercice")
    dernier_numero = models.PositiveIntegerField(default=0, verbose_name="Dernier numéro attribué")

    class Meta:
        verbose_name = "Série de pièces de caisse"
        verbose_name_plural = "Séries de pièces de caisse"
        constraints = [
            models.UniqueConstraint(fields=['type_piece', 'exercice'], name='serie_caisse_unique'),
        ]

    def __str__(self):
        return f"{self.type_piece} {self.exercice.annee} : {self.dernier_numero}"


class FacturePatient(models.Model):
    STATUT_CHOICES = [
        ('non_reglee', 'Non réglée'),
        ('partiellement_reglee', 'Partiellement réglée'),
        ('soldee', 'Soldée'),
    ]

    numero = models.CharField(max_length=20, unique=True, editable=False, verbose_name="Numéro de facture")
    exercice = models.ForeignKey('comptabilite.ExerciceComptable', on_delete=models.PROTECT,
                                 related_name='factures_patient', verbose_name="Exercice")
    date_facture = models.DateField(verbose_name="Date de facture")
    patient_id = models.CharField(max_length=36, db_index=True, verbose_name="ID Patient", help_text="# EXT")
    patient_nom = models.CharField(max_length=200, blank=True, default='', verbose_name="Patient")
    visite_id = models.CharField(max_length=36, blank=True, default='', verbose_name="ID Visite", help_text="# EXT")
    motif = models.CharField(max_length=300, verbose_name="Motif")
    service = models.CharField(max_length=100, blank=True, default='', verbose_name="Service")
    prescripteur = models.CharField(max_length=200, blank=True, default='', verbose_name="Prescripteur")
    payeur = models.CharField(max_length=200, blank=True, default='', verbose_name="Payeur",
                              help_text="Vide : le patient")
    payeur_telephone = models.CharField(max_length=30, blank=True, default='', verbose_name="Téléphone du payeur")
    assureur = models.CharField(max_length=200, blank=True, default='', verbose_name="Assureur ou société")
    numero_police = models.CharField(max_length=100, blank=True, default='',
                                     verbose_name="N° de police ou de prise en charge")
    date_echeance = models.DateField(null=True, blank=True, verbose_name="Échéance")
    observations = models.TextField(blank=True, default='', verbose_name="Observations")
    lignes = models.JSONField(
        default=list, verbose_name="Actes facturés",
        help_text="[{prestation, libelle, type_recette, quantite, prix_unitaire, montant}] ; prestation : « examen-<uuid> » ou vide",
    )
    montant_total = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Montant total")
    ventilation = models.JSONField(
        default=dict, verbose_name="Produits crédités",
        help_text="{id du compte de produit: montant} : l'avoir reprend exactement ces comptes",
    )
    # Recalculés à chaque règlement, annulation ou avoir (voir recalculer).
    total_regle = models.DecimalField(max_digits=15, decimal_places=2, default=0, verbose_name="Total réglé")
    total_avoirs = models.DecimalField(max_digits=15, decimal_places=2, default=0, verbose_name="Total des avoirs")
    solde = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Solde",
                                help_text="Facture − règlements − avoirs ; négatif : trop-perçu")
    statut = models.CharField(max_length=25, choices=STATUT_CHOICES, default='non_reglee', verbose_name="Statut")
    cree_par_nom = models.CharField(max_length=200, blank=True, default='', verbose_name="Créée par")
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Facture patient"
        verbose_name_plural = "Factures patient"
        ordering = ['-date_creation', '-id']

    def __str__(self):
        return f"{self.numero} — {self.montant_total} FCFA ({self.statut})"

    @property
    def prestations(self):
        """Identifiants des actes facturés."""
        return [l['prestation'] for l in self.lignes if l.get('prestation')]

    @property
    def reste_du(self):
        return max(self.solde, Decimal('0'))

    @property
    def trop_percu(self):
        return max(-self.solde, Decimal('0'))

    @property
    def est_annulee(self):
        """Annulée par un ou plusieurs avoirs qui couvrent toute la facture."""
        return self.total_avoirs >= self.montant_total

    def reglements_valides(self):
        return self.reglements.filter(est_validee=True, est_annulee=False)

    def recalculer(self):
        """Solde = facture − règlements − avoirs ; le statut suit le solde (2.2)."""
        self.total_regle = self.reglements_valides().aggregate(t=Sum('montant'))['t'] or Decimal('0')
        self.total_avoirs = self.avoirs.aggregate(t=Sum('montant'))['t'] or Decimal('0')
        self.solde = self.montant_total - self.total_regle - self.total_avoirs
        if self.solde <= 0:
            self.statut = 'soldee'
        elif self.total_regle > 0:
            self.statut = 'partiellement_reglee'
        else:
            self.statut = 'non_reglee'
        self.save(update_fields=['total_regle', 'total_avoirs', 'solde', 'statut', 'date_modification'])


class AvoirPatient(models.Model):
    numero = models.CharField(max_length=20, unique=True, editable=False, verbose_name="Numéro d'avoir")
    facture = models.ForeignKey(FacturePatient, on_delete=models.PROTECT, related_name='avoirs', verbose_name="Facture")
    exercice = models.ForeignKey('comptabilite.ExerciceComptable', on_delete=models.PROTECT,
                                 related_name='avoirs_patient', verbose_name="Exercice")
    date_avoir = models.DateField(verbose_name="Date de l'avoir")
    montant = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Montant")
    motif = models.CharField(max_length=300, verbose_name="Motif")
    ventilation = models.JSONField(default=dict, verbose_name="Produits repris")
    cree_par_nom = models.CharField(max_length=200, blank=True, default='', verbose_name="Créé par")
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Avoir patient"
        verbose_name_plural = "Avoirs patient"
        ordering = ['-date_creation', '-id']

    def __str__(self):
        return f"{self.numero} — {self.montant} FCFA sur {self.facture.numero}"
