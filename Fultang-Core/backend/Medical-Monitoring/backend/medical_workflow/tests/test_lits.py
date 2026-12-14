"""Un lit n'accueille qu'un patient à la fois ; l'identifiant de salle est celui des infrastructures (entier)."""
from rest_framework.test import APITestCase

from medical_workflow.models import Hospitalisation, Visite
from medical_workflow.models.choices import StatutHospitalisation
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST


class LitsTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.hosps = []
        for i in range(2):
            p = Patient.objects.create(nom=f"Patient{i}", sexe="M", date_naissance="1970-01-01",
                                       statut_matrimonial="MARIE", numero_securite_sociale=f"SSN-LIT-{i}")
            v = Visite.objects.create(patient=p, motif_visite="Hospitalisation", paiement_requis=False)
            self.hosps.append(Hospitalisation.objects.create(
                patient=p, visite=v, motif="Surveillance", statut=StatutHospitalisation.EN_ATTENTE_LIT))

    def assigner(self, hosp, salle="101", lit="A"):
        return self.client.post(f'/api/medical-monitoring/hospitalisations/{hosp.id}/assigner-chambre/',
                                {'room_id': salle, 'numero_lit': lit}, format='json',
                                HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID='00000000-0000-0000-0000-0000000000aa',
                                HTTP_X_USER_ROLES='Infirmiere')

    def test_salle_des_infrastructures_acceptee(self):
        r = self.assigner(self.hosps[0])
        self.assertEqual(r.status_code, 200, r.content)
        self.hosps[0].refresh_from_db()
        self.assertEqual((self.hosps[0].room_id, self.hosps[0].numero_lit), ("101", "A"))

    def test_lit_deja_occupe_refuse(self):
        self.assertEqual(self.assigner(self.hosps[0]).status_code, 200)
        r = self.assigner(self.hosps[1])
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data['code'], 'LIT_OCCUPE')
        self.assertEqual(self.assigner(self.hosps[1], lit="B").status_code, 200)
