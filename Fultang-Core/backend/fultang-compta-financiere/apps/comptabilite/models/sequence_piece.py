"""
Modèle SequencePiece — compteur de la numérotation continue des pièces.
Feuille de route compta financière, 1.3 (numérotation continue).

Une ligne par couple (journal, exercice) : la série repart à 1 à chaque
exercice. Le compteur est lu avec un verrou de ligne (SELECT … FOR UPDATE)
pendant la validation : deux validations simultanées passent l'une après
l'autre et reçoivent deux numéros différents.
"""
from django.db import models


class SequencePiece(models.Model):
    journal = models.ForeignKey(
        'comptabilite.Journal',
        on_delete=models.PROTECT,
        related_name='sequences_pieces',
        verbose_name="Journal",
    )
    exercice = models.ForeignKey(
        'comptabilite.ExerciceComptable',
        on_delete=models.PROTECT,
        related_name='sequences_pieces',
        verbose_name="Exercice comptable",
    )
    dernier_numero = models.PositiveIntegerField(
        default=0,
        verbose_name="Dernier numéro attribué",
    )

    class Meta:
        verbose_name = "Séquence de pièces"
        verbose_name_plural = "Séquences de pièces"
        constraints = [
            models.UniqueConstraint(
                fields=['journal', 'exercice'],
                name='sequence_piece_unique_par_journal_exercice',
            ),
        ]

    def __str__(self):
        return f"{self.journal.code}-{self.exercice.annee} : {self.dernier_numero}"
