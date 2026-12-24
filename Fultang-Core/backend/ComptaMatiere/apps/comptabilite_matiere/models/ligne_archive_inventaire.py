"""
Modèle LigneArchiveInventaire pour l'application comptabilite_matiere.

Author: DeDjomo
Organization: ENSPY
Date: 2025-12-24
"""
from django.db import models


class LigneArchiveInventaire(models.Model):
    """
    Modèle représentant une ligne d'archive d'inventaire.
    
    Contient les détails par produit avec les 3 colonnes principales:
    ancien stock, nouveau stock, et différence.
    """
    
    class StatutDifferenceChoices(models.TextChoices):
        EXCEDENT = 'EXCEDENT', 'Excédent'
        DEFICIT = 'DEFICIT', 'Déficit'
        CONFORME = 'CONFORME', 'Conforme'
    
    id_ligne_archive = models.AutoField(
        primary_key=True,
        verbose_name="Identifiant de la ligne"
    )
    
    id_archive = models.ForeignKey(
        'ArchiveInventaire',
        on_delete=models.CASCADE,
        related_name='lignes',
        verbose_name="Archive",
        help_text="Référence à l'archive parent"
    )
    
    id_materiel = models.ForeignKey(
        'Materiel',
        on_delete=models.PROTECT,
        related_name='lignes_archive',
        verbose_name="Matériel",
        help_text="Référence au matériel"
    )
    
    code_materiel = models.CharField(
        max_length=50,
        verbose_name="Code du matériel",
        help_text="Code d'identification du matériel"
    )
    
    nom_materiel = models.CharField(
        max_length=150,
        verbose_name="Nom du matériel",
        help_text="Nom du matériel"
    )
    
    prix_vente = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        verbose_name="Prix de vente",
        help_text="Prix de vente du matériel"
    )
    
    quantite_ancien_stock = models.PositiveIntegerField(
        verbose_name="Ancien stock",
        help_text="Quantité avant inventaire"
    )
    
    quantite_nouveau_stock = models.PositiveIntegerField(
        blank=True,
        null=True,
        verbose_name="Nouveau stock",
        help_text="Quantité après inventaire (renseigné lors du comptage)"
    )
    
    # Stock du système au moment du comptage : il tient compte des livraisons et des sorties
    # faites entre le démarrage de l'inventaire et le comptage de l'article (CM-S4-04).
    stock_at_count = models.PositiveIntegerField(
        blank=True,
        null=True,
        verbose_name="Stock au moment du comptage"
    )
    
    purchase_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        verbose_name="Prix d'achat",
        help_text="Prix d'achat au démarrage de l'inventaire, pour chiffrer l'écart"
    )
    
    difference = models.IntegerField(
        blank=True,
        null=True,
        verbose_name="Différence",
        help_text="Différence (nouveau - ancien)"
    )
    
    statut_difference = models.CharField(
        max_length=10,
        choices=StatutDifferenceChoices.choices,
        blank=True,
        null=True,
        verbose_name="Statut de la différence",
        help_text="Indique si excédent, déficit ou conforme"
    )
    
    class Meta:
        verbose_name = "Ligne d'archive d'inventaire"
        verbose_name_plural = "Lignes d'archive d'inventaire"
        ordering = ['id_archive', 'nom_materiel']
        db_table = 'comptabilite_matiere_ligne_archive_inventaire'
        unique_together = ['id_archive', 'id_materiel']
    
    def __str__(self):
        return f"{self.nom_materiel}: {self.quantite_ancien_stock} → {self.quantite_nouveau_stock or '?'}"
    
    @property
    def correction(self):
        """Quantité à ajouter au stock pour l'aligner sur le comptage ; None si non compté."""
        if self.quantite_nouveau_stock is None:
            return None
        base = self.quantite_ancien_stock if self.stock_at_count is None else self.stock_at_count
        return self.quantite_nouveau_stock - base
    
    @property
    def correction_value(self):
        """Valeur de la correction au prix d'achat ; None si l'un des deux manque."""
        if self.correction is None or self.purchase_price is None:
            return None
        return self.correction * self.purchase_price
    
    def calculer_difference(self):
        """Calcule la différence et le statut après mise à jour du nouveau stock."""
        if self.quantite_nouveau_stock is not None:
            self.difference = self.quantite_nouveau_stock - self.quantite_ancien_stock
            if self.difference > 0:
                self.statut_difference = self.StatutDifferenceChoices.EXCEDENT
            elif self.difference < 0:
                self.statut_difference = self.StatutDifferenceChoices.DEFICIT
            else:
                self.statut_difference = self.StatutDifferenceChoices.CONFORME
        else:
            self.difference = None
            self.statut_difference = None
    
    def save(self, *args, **kwargs):
        """Calcule automatiquement la différence avant sauvegarde."""
        self.calculer_difference()
        super().save(*args, **kwargs)
