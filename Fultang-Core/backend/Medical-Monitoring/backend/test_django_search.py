"""Recherche d'un patient par l'accueil, telle que la passerelle la transmet (en-têtes X-User-*).

Ce fichier était un script lancé à la main, qui interrogeait la vraie base ; les mêmes
vérifications sont maintenant un test, sur la base de test.
"""
import uuid

from rest_framework.test import APITestCase

from medical_workflow.tests.contexte import ETABLISSEMENT_TEST, DansUnEtablissementMixin
from patient.models import Patient

URL = '/api/medical-monitoring/patients/'


class RechercheParLaPasserelleTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        for nom, prenom in (('Mballa', 'Jean'), ('Ateba', 'Marie')):
            Patient.objects.create(
                nom=nom, prenom=prenom, sexe='M', statut_matrimonial='CELIBATAIRE',
                numero_securite_sociale=f'SSN-{nom}')

    def test_sans_authentification(self):
        self.assertIn(self.client.get(URL, {'search': 'Mballa'}).status_code, (401, 403))

    def test_avec_les_en_tetes_de_la_passerelle(self):
        r = self.client.get(URL, {'search': 'Mballa'}, HTTP_X_USER_ID=str(uuid.uuid4()),
                            HTTP_X_USER_ROLES='Receptionniste', HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)
        self.assertEqual(r.status_code, 200)
        self.assertEqual([(p['nom'], p['prenom']) for p in r.data['results']], [('Mballa', 'Jean')])
