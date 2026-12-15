"""Réglages métier par établissement : versions, validation, droits."""
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Tenant
from .parametres_catalogue import CATALOGUE

JETON = 'jeton-interne-test'


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
class ParametresTests(APITestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name='Hôpital de test', identifier='hopital-test')
        self.autre = Tenant.objects.create(name='Clinique voisine', identifier='clinique-voisine')

    def _connecter(self, roles='Admin', tenant=None):
        self.client.credentials(HTTP_X_USER_ID='u1', HTTP_X_USER_ROLES=roles,
                                HTTP_X_TENANT_ID=str((tenant or self.tenant).id))

    def test_sans_reglage_les_defauts_du_catalogue_s_appliquent(self):
        self._connecter('Medecin')
        r = self.client.get('/api/tenants/parametres/mine/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['version'], 0)
        self.assertEqual(r.data['valeurs']['consultation.validite_heures'], 24)
        self.assertEqual(r.data['valeurs']['parcours.ordre'], 'paiement_puis_parametres')
        self.assertEqual(len(r.data['catalogue']), len(CATALOGUE))

    def test_l_administrateur_cree_une_nouvelle_version(self):
        self._connecter('Admin')
        r = self.client.patch('/api/tenants/parametres/mine/',
                              {'valeurs': {'consultation.validite_heures': 336}, 'motif': 'terrain'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['version'], 1)
        r = self.client.patch('/api/tenants/parametres/mine/',
                              {'valeurs': {'sortie.solde_exige': True}}, format='json')
        self.assertEqual(r.data['version'], 2)
        self.assertEqual(r.data['valeurs']['consultation.validite_heures'], 336)
        self.assertTrue(r.data['valeurs']['sortie.solde_exige'])

    def test_un_soignant_ne_peut_pas_modifier(self):
        self._connecter('Medecin')
        r = self.client.patch('/api/tenants/parametres/mine/',
                              {'valeurs': {'sortie.solde_exige': True}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_valeurs_invalides_refusees(self):
        self._connecter('Directeur')
        for valeurs in ({'inconnu': 1}, {'consultation.validite_heures': -1},
                        {'urgences.paiement': 'au_hasard'}, {'sortie.solde_exige': 'oui'}):
            r = self.client.patch('/api/tenants/parametres/mine/', {'valeurs': valeurs}, format='json')
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, valeurs)

    def test_lecture_interne_en_vigueur_et_par_version(self):
        self._connecter('Admin')
        self.client.patch('/api/tenants/parametres/mine/', {'valeurs': {'consultation.validite_heures': 48}}, format='json')
        self.client.patch('/api/tenants/parametres/mine/', {'valeurs': {'consultation.validite_heures': 72}}, format='json')
        self.client.credentials(HTTP_X_INTERNAL_SERVICE_TOKEN=JETON)
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}')
        self.assertEqual((r.data['version'], r.data['valeurs']['consultation.validite_heures']), (2, 72))
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}&version=1')
        self.assertEqual(r.data['valeurs']['consultation.validite_heures'], 48)
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}&version=9')
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_lecture_interne_sans_jeton_refusee(self):
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}')
        self.assertIn(r.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_les_etablissements_sont_separes(self):
        self._connecter('Admin')
        self.client.patch('/api/tenants/parametres/mine/', {'valeurs': {'sortie.solde_exige': True}}, format='json')
        self._connecter('Admin', tenant=self.autre)
        r = self.client.get('/api/tenants/parametres/mine/')
        self.assertEqual(r.data['version'], 0)
        self.assertFalse(r.data['valeurs']['sortie.solde_exige'])

    def test_l_administrateur_de_la_plateforme_regle_un_etablissement(self):
        self.client.credentials(HTTP_X_USER_ID='p1', HTTP_X_USER_ROLES='PLATFORM_ADMIN')
        r = self.client.patch(f'/api/tenants/{self.tenant.id}/parametres/',
                              {'valeurs': {'urgences.paiement': 'selon_gravite'}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['valeurs']['urgences.paiement'], 'selon_gravite')

    def test_une_valeur_deja_en_vigueur_ne_cree_pas_de_version(self):
        self._connecter('Directeur')
        r = self.client.patch('/api/tenants/parametres/mine/',
                              {'valeurs': {'consultation.validite_heures': 24}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get('/api/tenants/parametres/mine/').data['version'], 0)

    def test_historique_des_versions(self):
        self._connecter('Directeur')
        self.client.patch('/api/tenants/parametres/mine/',
                          {'valeurs': {'consultation.validite_heures': 336}, 'motif': 'décision du conseil'},
                          format='json')
        self.client.patch('/api/tenants/parametres/mine/',
                          {'valeurs': {'sortie.solde_exige': True, 'consultation.validite_heures': 336}},
                          format='json')
        r = self.client.get('/api/tenants/parametres/mine/historique/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual([v['version'] for v in r.data], [2, 1])
        self.assertEqual(r.data[1]['motif'], 'décision du conseil')
        self.assertEqual(r.data[1]['changements'],
                         [{'cle': 'consultation.validite_heures', 'avant': 24, 'apres': 336}])
        self.assertEqual(r.data[0]['changements'],
                         [{'cle': 'sortie.solde_exige', 'avant': False, 'apres': True}])

    def test_historique_reserve_a_la_direction(self):
        self._connecter('Medecin')
        r = self.client.get('/api/tenants/parametres/mine/historique/')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_chaque_reglage_a_un_libelle_pour_l_ecran(self):
        self._connecter('Directeur')
        for entree in self.client.get('/api/tenants/parametres/mine/').data['catalogue']:
            self.assertTrue(entree['libelle'], entree['cle'])
            self.assertIn('applique', entree)
            if entree['type'] == 'choix':
                self.assertEqual(set(entree['libelles_choix']), set(entree['choix']), entree['cle'])

    def test_un_reglage_pas_encore_applique_ne_se_modifie_pas(self):
        self._connecter('Directeur')
        r = self.client.patch('/api/tenants/parametres/mine/',
                              {'valeurs': {'garant.obligatoire': True}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("pas encore pris en compte", r.data['detail'])
