"""Paiement de la visite confirmé par le serveur (route interne) et ancienne voie réservée à la caisse."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from medical_workflow.models import Visite
from patient.models.patient import Patient

from .contexte import SansEtablissementMixin, contexte_sans_etablissement

JETON = 'jeton-interne-test'


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
@patch('medical_workflow.views_interne.set_tenant_context', side_effect=contexte_sans_etablissement)
class PaiementConfirmeParLeServeurTests(SansEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Kengne", sexe="M", date_naissance="1980-02-02",
            statut_matrimonial="MARIE", numero_securite_sociale="SSN-PAI-1",
        )
        self.visite = Visite.objects.create(patient=self.patient, motif_visite="Toux")
        self.url = f'/api/medical-monitoring/internal/visites/{self.visite.id}/paiement-confirme/'

    def poster(self, quittance='q-1', jeton=JETON, tenant='t-1'):
        h = {}
        if jeton:
            h['HTTP_X_INTERNAL_SERVICE_TOKEN'] = jeton
        if tenant:
            h['HTTP_X_TENANT_ID'] = tenant
        return self.client.post(self.url, {'quittance_id': quittance}, format='json', **h)

    def test_debloque_la_visite_et_garde_la_quittance(self, _ctx):
        r = self.poster()
        self.assertEqual(r.status_code, 200, r.content)
        self.visite.refresh_from_db()
        self.assertTrue(self.visite.paiement_valide)
        self.assertEqual(self.visite.quittance_id, 'q-1')

    def test_idempotent_et_premiere_quittance_conservee(self, _ctx):
        self.poster('q-1')
        r = self.poster('q-2')
        self.assertTrue(r.data['deja_confirme'])
        self.visite.refresh_from_db()
        self.assertEqual(self.visite.quittance_id, 'q-1')

    def test_sans_jeton_refuse(self, _ctx):
        self.assertIn(self.poster(jeton=None).status_code, (401, 403))
        self.visite.refresh_from_db()
        self.assertFalse(self.visite.paiement_valide)

    def test_sans_etablissement_refuse(self, _ctx):
        self.assertEqual(self.poster(tenant=None).status_code, 400)


class AncienneVoieReserveeALaCaisseTests(SansEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Owona", sexe="F", date_naissance="1992-07-07",
            statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-PAI-2",
        )
        self.visite = Visite.objects.create(patient=self.patient, motif_visite="Contrôle",
                                            paiement_requis=False)
        self.url = f'/api/medical-monitoring/visites/{self.visite.id}/confirmer-paiement/'

    def test_un_medecin_ne_peut_pas_debloquer_une_visite(self):
        r = self.client.post(self.url, {}, format='json', HTTP_X_USER_ID='m1', HTTP_X_USER_ROLES='Medecin')
        self.assertEqual(r.status_code, 403)
        self.visite.refresh_from_db()
        self.assertFalse(self.visite.paiement_valide)

    def test_la_caisse_peut_encore_confirmer(self):
        r = self.client.post(self.url, {'quittance_id': 'q-9'}, format='json',
                             HTTP_X_USER_ID='c1', HTTP_X_USER_ROLES='Caissier')
        self.assertEqual(r.status_code, 200, r.content)
        self.visite.refresh_from_db()
        self.assertEqual((self.visite.paiement_valide, self.visite.quittance_id), (True, 'q-9'))
