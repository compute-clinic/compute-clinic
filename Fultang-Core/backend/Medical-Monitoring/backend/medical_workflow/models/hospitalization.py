import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from patient.models.patient import Patient
from .choices import StatutHospitalisation, TypeSortie
from .visit import Visite

class Hospitalisation(models.Model):
    """Gère le séjour hospitalier d'un patient."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='hospitalisations')
    visite = models.ForeignKey(Visite, on_delete=models.CASCADE, related_name='hospitalisations', null=True, blank=True)
    
    # Liens externes obligatoires
    # Identifiant de la salle dans le module Infrastructures : un entier (101, 102…).
    # Il était déclaré UUID, si bien que toute affectation de lit échouait (HOS-3).
    room_id = models.CharField(max_length=64, verbose_name=_("ID de la Chambre"), null=True, blank=True)
    numero_lit = models.CharField(
        max_length=20, blank=True, default='', verbose_name=_("Numéro de lit"),
    )
    doctor_id = models.UUIDField(verbose_name=_("ID du Médecin en charge"), null=True, blank=True)
    
    motif = models.TextField(verbose_name=_("Motif d'hospitalisation"))
    service = models.CharField(max_length=100, null=True, blank=True, verbose_name=_("Service d'accueil"))
    service_id = models.IntegerField(
        null=True,
        blank=True,
        verbose_name=_("Service d'accueil (id personnel)"),
    )
    duree_prevue = models.CharField(max_length=100, blank=True, null=True, verbose_name=_("Durée prévue"))
    statut = models.CharField(
        max_length=20,
        choices=StatutHospitalisation.choices,
        default=StatutHospitalisation.EN_ATTENTE_LIT,
        verbose_name=_("Statut"),
    )
    # Validation infirmier de la demande médicale (réception → confirmation ou refus)
    date_demande = models.DateTimeField(auto_now_add=True, null=True, verbose_name=_("Date de la demande médicale"))
    infirmier_validation_id = models.UUIDField(
        null=True, blank=True, verbose_name=_("Infirmier ayant confirmé ou refusé"),
    )
    date_validation_infirmier = models.DateTimeField(null=True, blank=True)
    motif_refus = models.TextField(blank=True, default='', verbose_name=_("Motif de non-hospitalisation"))
    validation_medicale = models.BooleanField(default=False, verbose_name=_("Sortie médicale validée"))
    date_validation_medicale = models.DateTimeField(null=True, blank=True)
    validation_financiere = models.BooleanField(default=False, verbose_name=_("Sortie financière validée"))
    # Séjour payé à la caisse (quittance « hospitalisation-<id> », table d'envoi).
    paiement_valide = models.BooleanField(default=False, verbose_name=_("Séjour payé à la caisse"))
    date_paiement = models.DateTimeField(null=True, blank=True)
    quittance_id = models.CharField(max_length=64, null=True, blank=True)
    date_validation_financiere = models.DateTimeField(null=True, blank=True)
    type_sortie = models.CharField(
        max_length=20,
        choices=TypeSortie.choices,
        blank=True,
        null=True,
        verbose_name=_("Type de sortie"),
    )
    notes_sortie = models.TextField(blank=True, null=True, verbose_name=_("Notes de sortie"))

    class Meta:
        verbose_name = _("Hospitalisation")
        verbose_name_plural = _("Hospitalisations")

class SoinAdministre(models.Model):
    """Soins reçus par le patient (liés directement au patient)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='soins_recus')
    visite = models.ForeignKey(Visite, on_delete=models.CASCADE, related_name='soins', null=True, blank=True)
    
    # Personnel externe obligatoire
    responsible_person_id = models.UUIDField(verbose_name=_("ID du Personnel responsable"))
    
    motif = models.TextField(verbose_name=_("Motif du soin"))
    type_soin = models.CharField(max_length=100, verbose_name=_("Type de soin"))
    nom = models.CharField(max_length=255, verbose_name=_("Nom du soin"))
    description = models.TextField(blank=True, null=True, verbose_name=_("Description"))
    observation = models.TextField(blank=True, null=True, verbose_name=_("Observation"))
    # Date de l'acte, montrée dans le dossier (les soins enregistrés avant n'en ont pas).
    date_heure = models.DateTimeField(auto_now_add=True, null=True, verbose_name=_("Date et heure du soin"))
    # Réglage « soins.actes_factures » (copié dans la visite) : l'acte infirmier est payé à l'unité.
    facture = models.BooleanField(default=False, verbose_name=_("Facturé à l'unité"))
    paiement_valide = models.BooleanField(default=False, verbose_name=_("Payé à la caisse"))
    date_paiement = models.DateTimeField(null=True, blank=True)
    quittance_id = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        verbose_name = _("Soin Administré")
        verbose_name_plural = _("Soins Administrés")
