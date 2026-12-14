"""Rendez-vous : médecin désigné par son identifiant, créneau protégé contre les doublons."""
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from medical_workflow.tests.contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST
from patient.models.patient import Patient
from patient_informations.models import RendezVous

MEDECIN = "4b0c6d1e-1111-2222-3333-444455556666"
AUTRE_MEDECIN = "4b0c6d1e-1111-2222-3333-777788889999"


class CreneauProtegeTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Menga", sexe="F", date_naissance="1995-03-03",
            statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-RDV-1",
        )
        self.url = reverse('rendez-vous-list')
        self.heure = (timezone.now() + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)

    def prendre(self, medecin=MEDECIN, decalage_min=0):
        return self.client.post(self.url, {
            "patient": str(self.patient.id), "motif": "Contrôle", "personnel_concerne": medecin,
            "date_heure": (self.heure + timedelta(minutes=decalage_min)).isoformat(),
        }, format="json", HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID="r1", HTTP_X_USER_ROLES="Receptionniste")

    def test_identifiant_du_medecin_enregistre(self):
        r = self.prendre()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(str(RendezVous.objects.get().personnel_id), MEDECIN)

    def test_second_rendez_vous_sur_le_meme_creneau_refuse(self):
        self.assertEqual(self.prendre().status_code, 201)
        r = self.prendre(decalage_min=15)
        self.assertEqual(r.status_code, 400)
        self.assertIn("créneau est déjà pris", r.data["date_heure"][0])
        self.assertEqual(RendezVous.objects.count(), 1)

    def test_autre_heure_ou_autre_medecin_accepte(self):
        self.assertEqual(self.prendre().status_code, 201)
        self.assertEqual(self.prendre(decalage_min=30).status_code, 201)
        self.assertEqual(self.prendre(medecin=AUTRE_MEDECIN).status_code, 201)
