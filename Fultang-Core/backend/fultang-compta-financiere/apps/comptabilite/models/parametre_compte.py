"""
Modèle ParametreCompte — compte utilisé pour un rôle comptable, par établissement.
Feuille de route compta financière, 1.5 (« les numéros de compte ne sont jamais
codés en dur : ils proviennent du paramétrage »).

Chaque établissement a sa propre base : une ligne ici ne vaut que pour lui.
Sans ligne, le compte par défaut défini dans apps/comptabilite/parametrage.py
s'applique.
"""
from django.db import models


class ParametreCompte(models.Model):
    cle = models.CharField(
        max_length=50, unique=True,
        verbose_name="Rôle comptable",
        help_text="Clé définie dans apps/comptabilite/parametrage.py (ex. : caisse, banque, produits_prestations)",
    )
    compte = models.ForeignKey(
        'comptabilite.CompteComptable',
        on_delete=models.PROTECT,
        related_name='parametres',
        verbose_name="Compte comptable",
    )
    modifie_par_nom = models.CharField(max_length=200, blank=True, null=True, verbose_name="Modifié par")
    date_modification = models.DateTimeField(auto_now=True, verbose_name="Date de modification")

    class Meta:
        verbose_name = "Paramètre de compte"
        verbose_name_plural = "Paramètres de comptes"
        ordering = ['cle']

    def __str__(self):
        return f"{self.cle} → {self.compte.numero_compte}"
