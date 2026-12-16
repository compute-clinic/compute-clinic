"""Historique des changements d'état d'un besoin (Sprint 2, BES-3).

Chaque passage d'un état à un autre est gardé : qui, quand, d'où vers où et
pourquoi. Le comptable matière suit ainsi l'évolution de chaque besoin et lit
le motif d'un rejet.
"""
from django.db import models
from django.utils import timezone


class HistoriqueStatutBesoin(models.Model):
    id_historique = models.AutoField(primary_key=True)

    id_besoin = models.ForeignKey(
        'Besoin',
        on_delete=models.CASCADE,
        related_name='historique',
        verbose_name="Besoin",
    )

    ancien_statut = models.CharField(max_length=20, verbose_name="Ancien statut")
    nouveau_statut = models.CharField(max_length=20, verbose_name="Nouveau statut")

    id_personnel = models.CharField(
        max_length=36,
        blank=True,
        default='',
        verbose_name="Auteur du changement",
        help_text="Identifiant de l'agent connecté (en-tête de la passerelle)",
    )

    commentaire = models.TextField(blank=True, default='', verbose_name="Commentaire")

    date_changement = models.DateTimeField(default=timezone.now, verbose_name="Date du changement")

    class Meta:
        verbose_name = "Changement d'état d'un besoin"
        verbose_name_plural = "Changements d'état des besoins"
        ordering = ['id_besoin', 'date_changement', 'id_historique']
        db_table = 'comptabilite_matiere_historique_statut_besoin'

    def __str__(self):
        return f"Besoin #{self.id_besoin_id} : {self.ancien_statut} -> {self.nouveau_statut}"
