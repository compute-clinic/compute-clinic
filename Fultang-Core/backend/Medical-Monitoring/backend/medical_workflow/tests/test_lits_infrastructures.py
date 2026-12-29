"""Lien avec les lits réels des infrastructures (Sprint 2, HOS-3) : occupation à l'affectation, libération à la sortie."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from core.interne.client import ReponseInterne
from medical_workflow.models import Hospitalisation, Visite
from medical_workflow.models.choices import StatutHospitalisation
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST

ENTETES = dict(HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID='00000000-0000-0000-0000-0000000000aa',
               HTTP_X_USER_ROLES='Infirmiere')


@override_settings(LITS_INFRASTRUCTURES=True)
class LitsInfrastructuresTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        patient = Patient.objects.create(nom="Patient", sexe="F", date_naissance="1980-01-01",
                                         statut_matrimonial="MARIE", numero_securite_sociale="SSN-LIT-INFRA")
        visite = Visite.objects.create(patient=patient, motif_visite="Hospitalisation", paiement_requis=False)
        self.hosp = Hospitalisation.objects.create(patient=patient, visite=visite, motif="Surveillance",
                                                   statut=StatutHospitalisation.EN_ATTENTE_LIT)
        patcher = patch('medical_workflow.lits_infrastructures.appeler')
        self.appeler = patcher.start()
        self.addCleanup(patcher.stop)

    def assigner(self, salle="5", lit="2"):
        return self.client.post(f'/api/medical-monitoring/hospitalisations/{self.hosp.id}/assigner-chambre/',
                                {'room_id': salle, 'numero_lit': lit}, format='json', **ENTETES)

    def test_le_lit_est_occupe_dans_les_infrastructures(self):
        self.appeler.return_value = ReponseInterne(True, 200, {'id': 9})
        reponse = self.assigner()
        self.assertEqual(reponse.status_code, 200, reponse.content)
        _service, chemin = self.appeler.call_args.args
        self.assertEqual(chemin, '/api/lits/occuper/')
        self.assertEqual(self.appeler.call_args.kwargs['donnees'],
                         {'salle': 5, 'numero': 2, 'hospitalisation_id': str(self.hosp.id),
                          'patient_id': str(self.hosp.patient_id)})
        self.hosp.refresh_from_db()
        self.assertEqual((self.hosp.room_id, self.hosp.numero_lit, self.hosp.statut), ("5", "2", "EN_COURS"))

    def test_lit_pris_dans_les_infrastructures_refuse(self):
        self.appeler.return_value = ReponseInterne(False, 409, {'detail': "Le lit 2 n'est pas libre (occupé).",
                                                                'code': 'LIT_OCCUPE'})
        reponse = self.assigner()
        self.assertEqual(reponse.status_code, 409)
        self.assertIn("Le lit 2 n'est pas libre", reponse.data['error'])
        self.hosp.refresh_from_db()
        self.assertIsNone(self.hosp.room_id)

    def test_infrastructures_muettes_rien_n_est_enregistre(self):
        self.appeler.return_value = ReponseInterne(False, None, erreur="injoignable")
        reponse = self.assigner()
        self.assertEqual(reponse.status_code, 503)
        self.hosp.refresh_from_db()
        self.assertEqual(self.hosp.statut, StatutHospitalisation.EN_ATTENTE_LIT)

    def test_lit_obligatoire(self):
        reponse = self.assigner(lit="")
        self.assertEqual(reponse.status_code, 400)
        self.appeler.assert_not_called()

    def test_la_sortie_libere_le_lit(self):
        self.appeler.return_value = ReponseInterne(True, 200, {})
        self.assigner()
        Hospitalisation.objects.filter(pk=self.hosp.pk).update(statut=StatutHospitalisation.EN_SORTIE,
                                                               validation_medicale=True)
        reponse = self.client.post(
            f'/api/medical-monitoring/hospitalisations/{self.hosp.id}/valider-sortie-financiere/', {},
            format='json', **ENTETES)
        self.assertEqual(reponse.status_code, 200, reponse.content)
        _service, chemin = self.appeler.call_args.args
        self.assertEqual(chemin, '/api/lits/liberer/')
        self.assertNotIn('avertissement_lit', reponse.data)

    def test_liberation_echouee_signalee_sans_bloquer_la_sortie(self):
        self.appeler.return_value = ReponseInterne(True, 200, {})
        self.assigner()
        Hospitalisation.objects.filter(pk=self.hosp.pk).update(statut=StatutHospitalisation.EN_SORTIE,
                                                               validation_medicale=True)
        self.appeler.return_value = ReponseInterne(False, None, erreur="injoignable")
        reponse = self.client.post(
            f'/api/medical-monitoring/hospitalisations/{self.hosp.id}/valider-sortie-financiere/', {},
            format='json', **ENTETES)
        self.assertEqual(reponse.status_code, 200)
        self.assertIn('avertissement_lit', reponse.data)
        self.hosp.refresh_from_db()
        self.assertEqual(self.hosp.statut, StatutHospitalisation.TERMINE)
