from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth.models import User
from patient.models.patient import Patient
from patient_informations.models import DonneesCliniques
from medical_workflow.models import Visite, Consultation
import datetime
from unittest.mock import patch
from core.interne import routes
from core.interne.client import ReponseInterne
from medical_workflow.tests.contexte import ETABLISSEMENT_TEST, DansUnEtablissementMixin

class MedicalExportAPITest(DansUnEtablissementMixin, APITestCase):
    """
    Tests pour l'exportation anonymisée des données médicales.
    """

    def setUp(self):
        self.user = User.objects.create_user(username="data_analyst", password="password123")
        self.client.force_authenticate(user=self.user)
        
        # 1. Création d'un patient avec données médicales
        # Date naissance il y a exactement 30 ans pour tester l'âge
        today = datetime.date.today()
        birth_date = today.replace(year=today.year - 30)
        self.patient = Patient.objects.create(
            nom="Mbarga", prenom="Joseph", matricule="M111", 
            date_naissance=birth_date, sexe="M", statut_matrimonial="MARIE",
            nombre_enfants=3, profession="Ingénieur"
        )
        
        DonneesCliniques.objects.create(
            patient=self.patient, groupe_sanguin="A", facteur_rhesus="POSITIF",
            poids="80kg", taille="180cm", pouls="75", taux_oxygene="98%"
        )
        
        self.visite = Visite.objects.create(patient=self.patient, motif_visite="Checkup")
        Consultation.objects.create(
            patient=self.patient, visite=self.visite, motif="Consultation Test", medecin_charge="2"
        )
        
        self.export_url = reverse('patient-exporter-donnees-medicales')

    def test_sc_export_01_anonymized_download(self):
        """SC_EXPORT_01 : l'export vient de l'agent clinique (copie anonymisée), jamais du dossier lui-même.

        L'anonymisation est faite par l'agent ; ici on vérifie que seule sa réponse est
        remise, pour l'établissement de l'utilisateur.
        """
        cas = [{'age': 30, 'sexe': 'M', 'nombre_enfants': 3, 'consultations': [{'motif': 'Consultation Test'}]}]
        with patch('core.interne.client.appeler', return_value=ReponseInterne(True, 200, cas)) as appel:
            response = self.client.get(self.export_url, {'sexe': 'M'}, HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('export_medical_tampon.json', response['Content-Disposition'])
        self.assertEqual(response.data, cas)
        self.assertNotIn('Mbarga', response.content.decode())
        self.assertEqual(appel.call_args.args[0], routes.AGENT_CLINIQUE)
        self.assertEqual(appel.call_args.kwargs['params'], {'sexe': 'M'})
        self.assertEqual(appel.call_args.kwargs['request'].headers['X-Tenant-ID'], ETABLISSEMENT_TEST)

    def test_sc_export_02_agent_arrete(self):
        """SC_EXPORT_02 : agent arrêté = refus clair, sans repli sur les dossiers nominatifs."""
        response = self.client.get(self.export_url)
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertNotIn('Mbarga', response.content.decode())
