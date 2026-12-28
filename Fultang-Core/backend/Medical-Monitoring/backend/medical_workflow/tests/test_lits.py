"""Un lit réel, un seul patient à la fois (HOS-3), et pas de séjour sans lit (HOS-A1)."""
from unittest.mock import patch

from rest_framework.test import APITestCase

from core.interne.client import ReponseInterne
from medical_workflow.models import Hospitalisation, Visite
from medical_workflow.models.choices import StatutHospitalisation
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST


class LitsTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.salle = {'id': 101, 'statut': 'DISPONIBLE', 'nb_lits': 2, 'nb_places_total': 2}
        self.reponse = ReponseInterne(True, 200, self.salle)
        appel = patch('core.interne.client.appeler', side_effect=lambda *a, **k: self.reponse)
        self.appel = appel.start()
        self.addCleanup(appel.stop)
        self.hosps = []
        for i in range(2):
            p = Patient.objects.create(nom=f"Patient{i}", sexe="M", date_naissance="1970-01-01",
                                       statut_matrimonial="MARIE", numero_securite_sociale=f"SSN-LIT-{i}")
            v = Visite.objects.create(patient=p, motif_visite="Hospitalisation", paiement_requis=False)
            self.hosps.append(Hospitalisation.objects.create(
                patient=p, visite=v, motif="Surveillance", statut=StatutHospitalisation.EN_ATTENTE_LIT))

    def appeler(self, hosp, action, donnees, methode='post'):
        url = f'/api/medical-monitoring/hospitalisations/{hosp.id}/' + (f'{action}/' if action else '')
        return getattr(self.client, methode)(url, donnees, format='json', HTTP_X_TENANT_ID=ETABLISSEMENT_TEST,
                                             HTTP_X_USER_ID='00000000-0000-0000-0000-0000000000aa',
                                             HTTP_X_USER_ROLES='Infirmiere')

    def assigner(self, hosp, salle="101", lit="1"):
        return self.appeler(hosp, 'assigner-chambre', {'room_id': salle, 'numero_lit': lit})

    def verifier_refus(self, r, statut, code):
        self.assertEqual((r.status_code, r.data.get('code')), (statut, code))
        self.hosps[0].refresh_from_db()
        self.assertEqual((self.hosps[0].statut, self.hosps[0].room_id),
                         (StatutHospitalisation.EN_ATTENTE_LIT, None))

    def test_salle_des_infrastructures_acceptee(self):
        r = self.assigner(self.hosps[0])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('/api/salles/101/', self.appel.call_args.args)
        self.hosps[0].refresh_from_db()
        self.assertEqual((self.hosps[0].room_id, self.hosps[0].numero_lit, self.hosps[0].statut),
                         ("101", "1", StatutHospitalisation.EN_COURS))

    def test_lit_deja_occupe_refuse(self):
        self.assertEqual(self.assigner(self.hosps[0]).status_code, 200)
        for lit in ("1", "01"):
            r = self.assigner(self.hosps[1], lit=lit)
            self.assertEqual((r.status_code, r.data['code']), (409, 'LIT_OCCUPE'))
        self.assertEqual(self.assigner(self.hosps[1], lit="2").status_code, 200)

    def test_lit_garde_jusqu_a_la_sortie_medicale(self):
        self.assigner(self.hosps[0])
        self.assertEqual(self.appeler(self.hosps[0], 'demander-sortie', {}).status_code, 200)
        self.assertEqual(self.assigner(self.hosps[1]).data['code'], 'LIT_OCCUPE')
        self.assertEqual(self.appeler(self.hosps[0], 'valider-sortie-medicale', {}).status_code, 200)
        self.assertEqual(self.assigner(self.hosps[1]).status_code, 200)

    def test_salle_ou_lit_inexistant_refuse(self):
        self.verifier_refus(self.assigner(self.hosps[0], lit="3"), 400, 'LIT_INCONNU')
        self.verifier_refus(self.assigner(self.hosps[0], lit="0"), 400, 'LIT_INCONNU')
        self.verifier_refus(self.assigner(self.hosps[0], salle="1/../2"), 400, 'SALLE_INCONNUE')
        self.reponse = ReponseInterne(False, 404)
        self.verifier_refus(self.assigner(self.hosps[0], salle="99999"), 400, 'SALLE_INCONNUE')

    def test_salle_hors_service_ou_infrastructures_injoignables(self):
        self.salle['statut'] = 'HORS_SERVICE'
        self.verifier_refus(self.assigner(self.hosps[0]), 409, 'SALLE_INDISPONIBLE')
        self.reponse = ReponseInterne(False, None)
        self.verifier_refus(self.assigner(self.hosps[0]), 503, 'INFRASTRUCTURES_INJOIGNABLES')

    def test_pas_de_sejour_sans_lit(self):
        self.verifier_refus(self.appeler(self.hosps[0], 'confirmer', {}), 400, 'LIT_REQUIS')
        self.verifier_refus(self.assigner(self.hosps[0], lit=""), 400, 'LIT_REQUIS')
        for methode in ('patch', 'put'):
            r = self.appeler(self.hosps[0], '', {'statut': 'EN_COURS'}, methode)
            self.verifier_refus(r, 400, 'ASSIGNATION_CHAMBRE_DEDIEE')
        r = self.appeler(self.hosps[0], 'confirmer', {'room_id': '101', 'numero_lit': '1'})
        self.assertEqual((r.status_code, r.data['statut']), (200, 'EN_COURS'))
