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
    # Carnet (« dossier malade ») vendu à l'inscription : réglage « patient.carnet », dû une
    # fois, à la première visite du patient.
    # Ticket numéroté avant la caisse (réglage « accueil.ticket_file ») : un numéro par jour.
    ticket_jour = models.DateField(null=True, blank=True)
    ticket_numero = models.PositiveIntegerField(null=True, blank=True)
    carnet_montant = models.PositiveIntegerField(default=0, help_text="Prix du carnet dû à cette visite (FCFA).")
    carnet_paye = models.BooleanField(default=False)
    parametres_dispenses = models.BooleanField(
        default=False,
        help_text="Paramètres non requis pour cette visite (réglage parametres.regle) : elle va du paiement au médecin.",
    )
    reglages_surcharges = models.JSONField(
        default=dict, blank=True,
        help_text="Valeurs propres à un service ou à un médecin en vigueur à l'ouverture (troisième niveau de réglage).",
    )
    consultation_reprise_de = models.UUIDField(
        null=True, blank=True,
        help_text="Visite dont la consultation payée, encore valable, couvre celle-ci (réglage consultation.validite).",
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
        constraints = [
            models.UniqueConstraint(fields=['ticket_jour', 'ticket_numero'], name='visite_ticket_unique_par_jour'),
        ]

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
    def delai_validite(self):
        """Durée de validité d'une consultation payée, ou None si elle vaut pour toute la visite.

        Réglage « consultation.validite » en jours (0 : chaque visite est payée, sans
        expiration pendant la visite) ; une copie ancienne porte encore des heures.
        """
        if self.reglages and 'consultation.validite' in self.reglages:
            jours = int(self.reglages['consultation.validite'])
            return timedelta(days=jours) if jours > 0 else None
        if self.reglages and 'consultation.validite_heures' in self.reglages:
            return timedelta(hours=int(self.reglages['consultation.validite_heures']))
        return timedelta(hours=int(self.regle('consultation.validite_heures')))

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
        if self.delai_validite is None:
            return True
        return timezone.now() <= self.date_paiement + self.delai_validite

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
        if not self.date_paiement or self.delai_validite is None:
            return None
        return self.date_paiement + self.delai_validite

    def renouveler_paiement_expire(self, quittance_id):
        """Une NOUVELLE quittance paie une visite dont le paiement a expiré : le délai repart.

        Avant, la visite restait « déjà payée » avec son ancienne date : le patient renvoyé à
        la caisse ne pouvait plus jamais être reçu. La même quittance, renvoyée par la table
        d'envoi, ne prolonge rien.
        """
        if (not self.paiement_valide or self.paiement_est_actif()
                or not quittance_id or quittance_id == self.quittance_id):
            return False
        self.date_paiement = timezone.now()
        self.quittance_id = quittance_id
        self.consultation_reprise_de = None
        self.save(update_fields=['date_paiement', 'quittance_id', 'consultation_reprise_de'])
        return True

    def reprendre_consultation_valable(self):
        """Document de l'Axe 1, socle n° 6 : une consultation payée reste valable un certain
        temps pour revoir le médecin sans repayer.

        À l'ouverture, si le patient a payé une consultation encore valable dans la
        portée réglée (même médecin, même service ou tout l'établissement), la visite
        est marquée payée par ce même paiement, qui garde sa date d'expiration.
        Rien en urgence ni pour une visite sans caisse. Renvoie la visite reprise, ou None.
        """
        if self.mode_urgence or not self.paiement_requis or self.paiement_valide:
            return None
        delai = self.delai_validite
        if delai is None:  # 0 jour : chaque visite est payée
            return None
        candidats = (Visite.objects.filter(patient_id=self.patient_id, paiement_valide=True,
                                           date_paiement__gte=timezone.now() - delai)
                     .exclude(pk=self.pk).order_by('-date_paiement'))
        portee = self.regle('consultation.portee')
        if portee == 'medecin':
            if not self.medecin_oriente_id:
                return None
            candidats = candidats.filter(medecin_oriente_id=self.medecin_oriente_id)
        elif portee == 'service':
            if self.service_id is None:
                return None
            candidats = candidats.filter(service_id=self.service_id)
        source = candidats.first()
        if source is None:
            return None
        self.paiement_valide = True
        self.date_paiement = source.date_paiement
        self.quittance_id = source.quittance_id
        self.consultation_reprise_de = source.pk
        return source
