"""Une seule visite ouverte par patient ; pas de second dossier pour la même personne."""
from unittest.mock import patch

from rest_framework.test import APITestCase

from core.interne.parametres import DEFAUTS
from medical_workflow.models import Visite
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST

EN_VIGUEUR = {"version": 0, "valeurs": dict(DEFAUTS), "source": "etablissement"}
ACCUEIL = dict(HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID="r1", HTTP_X_USER_ROLES="Receptionniste")


@patch("core.interne.parametres.en_vigueur", return_value=EN_VIGUEUR)
class VisiteUniqueTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Ateba", prenom="Marie", sexe="F", date_naissance="1988-08-08",
            statut_matrimonial="MARIEE", numero_securite_sociale="SSN-UNI-1",
        )

    def ouvrir(self):
        return self.client.post("/api/medical-monitoring/visites/",
                                {"patient": str(self.patient.pk), "motif_visite": "Fièvre"}, format="json", **ACCUEIL)

    def test_seconde_visite_ouverte_refusee(self, _p):
        self.assertEqual(self.ouvrir().status_code, 201)
        r = self.ouvrir()
        self.assertEqual(r.status_code, 400)
        self.assertIn("déjà une visite ouverte", str(r.data["detail"]))
        self.assertEqual(Visite.objects.filter(patient=self.patient).count(), 1)

    def test_nouvelle_visite_apres_cloture(self, _p):
        self.assertEqual(self.ouvrir().status_code, 201)
        Visite.objects.filter(patient=self.patient).update(statut="TERMINE")
        self.assertEqual(self.ouvrir().status_code, 201)


class DossierUniqueTests(DansUnEtablissementMixin, APITestCase):
    def test_meme_personne_refusee(self):
        Patient.objects.create(nom="Fouda", prenom="Aimée", sexe="F", date_naissance="1991-01-15",
                               statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-UNI-2")
        from patient.serializers import PatientSerializer
        s = PatientSerializer(data={"nom": "FOUDA", "prenom": "aimée", "sexe": "F", "date_naissance": "1991-01-15",
                                    "statut_matrimonial": "CELIBATAIRE"})
        self.assertFalse(s.is_valid())
        self.assertIn("déjà un dossier", str(s.errors))
