"""Table d'envoi : messages à transmettre à un autre service.

Le message est écrit dans la MÊME transaction que l'opération qui le
produit (une quittance validée, par exemple) : soit les deux existent, soit
aucun. Un relais l'envoie ensuite, et le réessaie tant qu'il n'est pas passé.
"""
from django.db import models


class MessageSortant(models.Model):
    EN_ATTENTE, ENVOYE, ABANDONNE = 'en_attente', 'envoye', 'abandonne'
    STATUTS = [(EN_ATTENTE, 'En attente'), (ENVOYE, 'Envoyé'), (ABANDONNE, 'Abandonné')]

    type = models.CharField(max_length=60, verbose_name="Type de message")
    cle_idempotence = models.CharField(
        max_length=150, unique=True,
        help_text="Une même opération ne produit jamais deux messages.",
    )
    tenant_id = models.CharField(max_length=36, blank=True, default='')
    charge = models.JSONField(default=dict, verbose_name="Contenu")
    statut = models.CharField(max_length=12, choices=STATUTS, default=EN_ATTENTE, db_index=True)
    essais = models.PositiveIntegerField(default=0)
    derniere_erreur = models.CharField(max_length=500, blank=True, default='')
    cree_le = models.DateTimeField(auto_now_add=True)
    envoye_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Message à envoyer"
        verbose_name_plural = "Messages à envoyer"
        ordering = ['cree_le']

    def __str__(self):
        return f"{self.type} [{self.statut}] {self.cle_idempotence}"
