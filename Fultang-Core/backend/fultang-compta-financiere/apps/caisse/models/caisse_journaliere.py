"""
Modèles CaisseJournaliere, DepenseMenue, InventaireCaisse.
App: caisse | Responsable: Charles-Henry
"""
from django.db import models
from django.core.exceptions import ValidationError


class CaisseJournaliere(models.Model):
    STATUT_CHOICES = [
        ('ouverte', 'Ouverte'),
        ('fermee', 'Fermée'),
    ]

    date = models.DateField(verbose_name="Date")
    solde_ouverture = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Solde d'ouverture")
    solde_physique = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, verbose_name="Solde physique (comptage réel)")
    solde_theorique = models.DecimalField(max_digits=15, decimal_places=2, default=0, verbose_name="Solde théorique (calculé)")
    ecart = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, verbose_name="Écart")
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='ouverte', verbose_name="Statut")
    libelle_periode = models.CharField(max_length=120, blank=True, default='', verbose_name="Libellé période")
    periode_debut = models.DateTimeField(null=True, blank=True, verbose_name="Début de période")
    periode_fin_prevue = models.DateTimeField(null=True, blank=True, verbose_name="Fin de période prévue")
    caissier_id = models.IntegerField(null=True, blank=True, verbose_name="ID Caissier", help_text="# EXT")
    date_creation = models.DateTimeField(auto_now_add=True)
    date_fermeture = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Caisse Journalière"
        verbose_name_plural = "Caisses Journalières"
        ordering = ['-date']

    def __str__(self):
        return f"Caisse {self.date} — {self.statut}"

    @classmethod
    def get_ouverte(cls):
        return cls.objects.filter(statut='ouverte').order_by('-periode_debut', '-date').first()

    def recalculer_solde_theorique(self):
        """Recalcule le solde théorique : ouverture + recettes - dépenses menues."""
        from django.db.models import Sum
        recettes = self.quittances_du_jour().aggregate(t=Sum('montant'))['t'] or 0
        depenses = self.depenses.aggregate(t=Sum('montant'))['t'] or 0
        return self.solde_ouverture + recettes - depenses

    def calculer_solde_theorique(self):
        """Alias rétrocompatibilité."""
        return self.recalculer_solde_theorique()

    def quittances_du_jour(self):
        """Quittances en espèces encaissées pendant la période de cette caisse.

        Avant : seules les quittances datées du jour d'ouverture comptaient, si bien
        qu'une caisse ouverte la veille gardait le même solde théorique (CAI-6).
        Reprise de notre correction du 28/11.
        """
        from apps.caisse.models.quittance import Quittance
        qs = Quittance.objects.filter(est_validee=True, mode_paiement='especes')
        # Une caisse ouverte avant le début nominal de sa période (journée 07h–19h ouverte à
        # 05h) compte depuis son ouverture réelle : une quittance de 05h n'était pas comptée.
        bornes = [d for d in (self.periode_debut, getattr(self, 'date_creation', None)) if d]
        debut = min(bornes) if bornes else None
        if debut:
            qs = qs.filter(date_creation__gte=debut)
        else:
            qs = qs.filter(date_creation__date__gte=self.date)
        if self.date_fermeture:
            qs = qs.filter(date_creation__lte=self.date_fermeture)
        return qs

    def est_perimee(self, maintenant=None):
        """CU-08 : la caisse s'ouvre le matin et se clôture le soir.

        Une caisse restée ouverte au-delà de sa période (ou d'un jour sur l'autre)
        doit être clôturée avant tout nouvel encaissement (CAI-1 : ouverte le 26/11,
        encore utilisée le 28/11). Jour par jour : un caissier qui finit un patient
        après l'heure prévue n'est pas bloqué ; une garde de nuit reste valable
        jusqu'à sa fin.
        """
        from django.utils import timezone
        maintenant = maintenant or timezone.now()
        dernier_jour = timezone.localdate(self.periode_fin_prevue) if self.periode_fin_prevue else self.date
        return timezone.localdate(maintenant) > dernier_jour


class DepenseMenue(models.Model):
    caisse = models.ForeignKey(
        CaisseJournaliere, on_delete=models.CASCADE,
        related_name='depenses', verbose_name="Caisse journalière"
    )
    montant = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Montant")
    motif = models.CharField(max_length=300, verbose_name="Motif")
    categorie_sortie = models.ForeignKey(
        'sorties.CategorieSortie',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='depenses_menues',
        verbose_name="Catégorie de sortie"
    )
    caissier_id = models.IntegerField(null=True, blank=True, verbose_name="ID Caissier", help_text="# EXT")
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Dépense Menue"
        verbose_name_plural = "Dépenses Menues"
        ordering = ['-date_creation']

    def __str__(self):
        return f"{self.motif} — {self.montant} FCFA"


class InventaireCaisse(models.Model):
    STATUT_CHOICES = [
        ('ouvert', 'Ouvert'),
        ('clos', 'Clos'),
    ]

    mois = models.IntegerField(verbose_name="Mois")
    annee = models.IntegerField(verbose_name="Année")
    recettes_enregistrees = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Recettes enregistrées")
    recettes_attendues = models.DecimalField(max_digits=15, decimal_places=2, verbose_name="Recettes attendues")
    ecart = models.DecimalField(max_digits=15, decimal_places=2, default=0, verbose_name="Écart")
    ecart_justifie = models.BooleanField(default=False, verbose_name="Écart justifié")
    observations = models.TextField(blank=True, verbose_name="Observations")
    caissier_id = models.IntegerField(null=True, blank=True, verbose_name="ID Caissier", help_text="# EXT")
    comptable_id = models.IntegerField(null=True, blank=True, verbose_name="ID Comptable", help_text="# EXT")
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='ouvert', verbose_name="Statut")
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Inventaire de Caisse"
        verbose_name_plural = "Inventaires de Caisse"
        unique_together = ['mois', 'annee']
        ordering = ['-annee', '-mois']

    def __str__(self):
        return f"Inventaire {self.mois:02d}/{self.annee} — {self.statut}"

    def save(self, *args, **kwargs):
        self.ecart = self.recettes_enregistrees - self.recettes_attendues
        super().save(*args, **kwargs)
