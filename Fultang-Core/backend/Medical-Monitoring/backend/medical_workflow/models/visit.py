import uuid
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from patient.models.patient import Patient
from .choices import StatutVisite

class Visite(models.Model):
    """
    Dossier de visite (Container) regroupant toutes les prestations médicales 
    effectuées pour un patient lors d'un séjour ou d'un passage à l'hôpital.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(
        Patient, 
        on_delete=models.CASCADE, 
        related_name='visites', 
        verbose_name=_("Patient")
    )
    
    motif_visite = models.TextField(verbose_name=_("Motif global de la visite"))
    date_heure = models.DateTimeField(auto_now_add=True, verbose_name=_("Date et Heure d'ouverture"))
    statut = models.CharField(
        max_length=20, 
        choices=StatutVisite.choices, 
        default=StatutVisite.EN_COURS,
        verbose_name=_("Statut")
    )
    paiement_requis = models.BooleanField(
        default=True,
        verbose_name=_("Passage en caisse requis"),
        help_text=_(
            "Décision de la réception à l'arrivée : True = le patient est envoyé à la caisse "
            "(le médecin ne voit le dossier qu'après règlement et après les paramètres infirmier) ; "
            "False = le patient passe sans caisse. Dans les deux cas, le dossier apparaît d'abord "
            "chez l'infirmier du service."
        ),
    )
    paiement_valide = models.BooleanField(
        default=False,
        verbose_name=_("Paiement consultation validé"),
        help_text=_("RG-CF-001 : validé après encaissement à la caisse."),
    )
    date_paiement = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Date de validation du paiement"),
    )
    infirmier_en_charge_id = models.UUIDField(
        null=True,
        blank=True,
        verbose_name=_("Infirmier en charge (triage)"),
    )
    parametres_complets = models.BooleanField(
        default=False,
        verbose_name=_("Paramètres vitaux enregistrés"),
    )
    mode_urgence = models.BooleanField(
        default=False,
        verbose_name=_("Admission urgences / dossier provisoire"),
    )
    medecin_oriente_id = models.UUIDField(
        null=True,
        blank=True,
        verbose_name=_("Médecin orienté (réception)"),
    )
    service_id = models.IntegerField(
        null=True,
        blank=True,
        verbose_name=_("Service hospitalier (id personnel)"),
        help_text=_("Isolation : un soignant d'un autre service ne voit pas ce dossier."),
    )
    service_nom = models.CharField(
        max_length=120,
        blank=True,
        default='',
        verbose_name=_("Nom du service"),
    )
    urgence_grave = models.BooleanField(
        default=False,
        verbose_name=_("Urgence grave"),
        help_text=_("Avec le réglage « urgences.paiement = selon_gravite », seule une urgence grave "
                    "passe avant le paiement."),
    )
    soins_termines = models.BooleanField(
        default=False,
        verbose_name=_("Consultation terminée par le médecin"),
        help_text=_("Le médecin a fini ; la visite attend la sortie, enregistrée par l'accueil "
                    "(figure 3.9 du rapport du parcours patient)."),
    )
    quittance_id = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        verbose_name=_("Quittance qui a payé la consultation"),
    )
    reglages_version = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Version des réglages de l'établissement"),
    )
    reglages = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Réglages en vigueur à l'ouverture"),
        help_text=_("Copie des réglages de l'établissement au moment où la visite a été ouverte : "
                    "un changement de réglage ne modifie pas une visite en cours."),
    )

    class Meta:
        verbose_name = _("Visite")
        verbose_name_plural = _("Visites")
        ordering = ['-date_heure']

    def __str__(self):
        return f"Visite de {self.patient.nom} - {self.date_heure.strftime('%d/%m/%Y')}"

    def regle(self, cle):
        """Valeur d'un réglage pour CETTE visite (copie prise à son ouverture).

        Une visite ouverte avant les réglages n'a pas de copie : elle garde les
        règles du code de l'époque (REGLES_HISTORIQUES).
        """
        from core.interne.parametres import REGLES_HISTORIQUES
        if self.reglages and cle in self.reglages:
            return self.reglages[cle]
        return REGLES_HISTORIQUES[cle]

    @property
    def delai_validite_heures(self):
        return int(self.regle('consultation.validite_heures'))

    def urgence_passe_avant_paiement(self):
        """En urgence, les soins passent-ils avant le paiement ? (réglage « urgences.paiement »)."""
        if not self.mode_urgence:
            return False
        mode = self.regle('urgences.paiement')
        if mode == 'paiement_d_abord':
            return False
        if mode == 'selon_gravite':
            return self.urgence_grave
        return True

    def paiement_est_actif(self):
        """RG-CF-001 + CORR-A2-002 : paiement valide dans le délai imparti."""
        if not self.paiement_valide or not self.date_paiement:
            return False
        expiration = self.date_paiement + timedelta(hours=self.delai_validite_heures)
        return timezone.now() <= expiration

    def acces_soins_autorise(self):
        """
        Accès médecin / consultation : autorisé si
          - la réception a choisi « passer sans caisse » (paiement_requis=False), ou
          - l'admission est en mode urgence, ou
          - la caisse a validé le paiement et il est encore dans le délai.
        L'infirmier voit le dossier avant cette règle (prise de paramètres).
        """
        if not self.paiement_requis or self.urgence_passe_avant_paiement():
            return True
        return self.paiement_est_actif()

    @property
    def caisse_avant_infirmier(self):
        return self.regle('parcours.ordre') == 'paiement_puis_parametres'

    @property
    def etape_parcours(self):
        """Étape lisible du parcours, selon l'ordre réglé pour l'établissement.

        - « paiement_puis_parametres » (défaut) : caisse, infirmier, médecin ;
        - « parametres_puis_paiement » : infirmier, caisse, médecin.
        """
        if self.statut != StatutVisite.EN_COURS:
            return self.statut
        if self.soins_termines:
            return 'EN_ATTENTE_SORTIE'
        attente_caisse = None
        if not self.acces_soins_autorise():
            attente_caisse = 'EN_ATTENTE_CAISSE' if not self.paiement_valide else 'PAIEMENT_EXPIRE'
        if self.caisse_avant_infirmier:
            if attente_caisse:
                return attente_caisse
            if not self.parametres_complets:
                return 'EN_ATTENTE_INFIRMIER'
            return 'EN_ATTENTE_MEDECIN'
        if not self.parametres_complets:
            return 'EN_ATTENTE_INFIRMIER'
        return attente_caisse or 'EN_ATTENTE_MEDECIN'

    @property
    def paiement_expire_le(self):
        if not self.date_paiement:
            return None
        return self.date_paiement + timedelta(hours=self.delai_validite_heures)
