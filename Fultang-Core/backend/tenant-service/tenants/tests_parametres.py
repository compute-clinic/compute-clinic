"""Réglages métier par établissement : catalogue de l'Axe 1, versions, niveaux, droits, cohérence."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import (
    AdminAction, AdminActionLog, ConfigurationParametres, FunctionalService, ModeleEtablissement, Tenant,
    TenantFunctionalService,
)
from .parametres_catalogue import CATALOGUE, CATEGORIES

JETON = 'jeton-interne-test'
MINE = '/api/tenants/parametres/mine/'


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
@patch('tenants.parametres.invalider_caches')
class ParametresTests(APITestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name='Hôpital de test', identifier='hopital-test')
        self.autre = Tenant.objects.create(name='Clinique voisine', identifier='clinique-voisine')

    def _connecter(self, roles='Admin', tenant=None):
        self.client.credentials(HTTP_X_USER_ID='u1', HTTP_X_USER_ROLES=roles, HTTP_X_USER_EMAIL='admin@test',
                                HTTP_X_TENANT_ID=str((tenant or self.tenant).id))

    def _patch(self, corps):
        return self.client.patch(MINE, corps, format='json')

    # ---------------------------------------------------------------- catalogue
    def test_sans_reglage_les_defauts_de_l_axe_1_s_appliquent(self, _inv):
        self._connecter('Medecin')
        r = self.client.get(MINE)
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['version'], 0)
        self.assertEqual(r.data['valeurs']['consultation.validite'], 14)
        self.assertEqual(r.data['valeurs']['urgences.paiement'], 'selon_gravite')
        self.assertEqual(r.data['valeurs']['produits.fournis_par'], 'famille')
        self.assertEqual(r.data['valeurs']['parcours.ordre'], 'paiement_puis_parametres')
        self.assertEqual(len(r.data['catalogue']), len(CATALOGUE))
        self.assertEqual([c['cle'] for c in r.data['categories']], [c['cle'] for c in CATEGORIES])
        self.assertFalse(r.data['peut_modifier'])

    def test_chaque_reglage_a_un_libelle_et_une_categorie(self, _inv):
        self._connecter('Admin')
        cles_categories = {c['cle'] for c in CATEGORIES}
        for entree in self.client.get(MINE).data['catalogue']:
            self.assertTrue(entree['libelle'], entree['cle'])
            self.assertIn(entree['categorie'], cles_categories)
            self.assertIn('etablissement', entree['niveaux'])
            if entree['type'] in ('choix', 'liste'):
                self.assertEqual(set(entree['libelles_choix']), set(entree['choix']), entree['cle'])

    # ---------------------------------------------------------------- droits (section 5.1)
    def test_l_administrateur_cree_une_nouvelle_version(self, inv):
        self._connecter('Admin')
        r = self._patch({'valeurs': {'consultation.validite': 7}, 'motif': 'terrain'})
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['version'], 1)
        r = self._patch({'valeurs': {'sortie.solde_exige': True}})
        self.assertEqual(r.data['version'], 2)
        self.assertEqual(r.data['valeurs']['consultation.validite'], 7)
        self.assertTrue(r.data['valeurs']['sortie.solde_exige'])
        inv.assert_called_with(self.tenant.id)

    def test_le_directeur_consulte_sans_modifier(self, _inv):
        self._connecter('Directeur')
        self.assertFalse(self.client.get(MINE).data['peut_modifier'])
        r = self._patch({'valeurs': {'sortie.solde_exige': True}})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(MINE + 'historique/').status_code, status.HTTP_200_OK)

    def test_un_soignant_ne_peut_ni_modifier_ni_voir_l_historique(self, _inv):
        self._connecter('Medecin')
        self.assertEqual(self._patch({'valeurs': {'sortie.solde_exige': True}}).status_code,
                         status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(MINE + 'historique/').status_code, status.HTTP_403_FORBIDDEN)

    def test_valeurs_invalides_refusees(self, _inv):
        self._connecter('Admin')
        for valeurs in ({'inconnu': 1}, {'consultation.validite': -1}, {'urgences.paiement': 'au_hasard'},
                        {'sortie.solde_exige': 'oui'}, {'parametres.mesures': ['poids', 'inconnue']},
                        {'remises.categories': [{'categorie': 'Personnel', 'taux': 150, 'beneficiaires': 'x'}]}):
            self.assertEqual(self._patch({'valeurs': valeurs}).status_code, status.HTTP_400_BAD_REQUEST, valeurs)

    def test_un_reglage_pas_encore_applique_s_enregistre(self, _inv):
        self.assertFalse(CATALOGUE['hospitalisation.caution']['applique'])
        self._connecter('Admin')
        r = self._patch({'valeurs': {'hospitalisation.caution': 300000, 'remises.categories': [
            {'categorie': 'Personnel', 'taux': 10, 'beneficiaires': 'Agents et leurs enfants'}]}})
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['valeurs']['hospitalisation.caution'], 300000)

    def test_une_valeur_deja_en_vigueur_ne_cree_pas_de_version(self, _inv):
        self._connecter('Admin')
        self.assertEqual(self._patch({'valeurs': {'consultation.validite': 14}}).status_code,
                         status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get(MINE).data['version'], 0)

    # ---------------------------------------------------------------- niveaux (section 5.1)
    def test_surcharge_par_praticien_et_resolution(self, _inv):
        self._connecter('Admin')
        r = self._patch({'surcharges': {'praticien': {'med-1': {
            'libelle': 'Dr Essomba', 'valeurs': {'parametres.regle': 'jamais', 'planning.rdv_obligatoire': True}}}},
            'motif': 'Dr Essomba prend lui-même les paramètres'})
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['surcharges']['praticien']['med-1']['valeurs']['parametres.regle'], 'jamais')
        from . import parametres
        config = parametres.en_vigueur(self.tenant)
        self.assertEqual(parametres.resoudre(config, praticien_id='med-1')['parametres.regle'], 'jamais')
        self.assertEqual(parametres.resoudre(config, praticien_id='med-2')['parametres.regle'], 'toujours')

    def test_surcharge_refusee_au_mauvais_niveau(self, _inv):
        self._connecter('Admin')
        r = self._patch({'surcharges': {'praticien': {'med-1': {'valeurs': {'consultation.validite': 3}}}}})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('ne se règle pas pour un praticien', r.data['detail'])

    # ---------------------------------------------------------------- cohérence (section 5.4)
    def test_pharmacie_exige_le_service_pharmacie(self, _inv):
        service, _ = FunctionalService.objects.get_or_create(code='PHARMACIE', defaults={'name': 'Pharmacie'})
        TenantFunctionalService.objects.create(tenant=self.tenant, service=service, enabled=False)
        self._connecter('Admin')
        r = self._patch({'valeurs': {'produits.fournis_par': 'pharmacie'}})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('service Pharmacie', r.data['detail'])

    def test_grille_assure_exige_l_assurance(self, _inv):
        self._connecter('Admin')
        ligne = {'payeur': 'assure', 'praticien': 'generaliste', 'acte': 'Consultation', 'prix': 15000}
        r = self._patch({'valeurs': {'tarifs.grilles': [ligne]}})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self._patch({'valeurs': {'tarifs.grilles': [ligne], 'assurance.active': True}})
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

    def test_etablissements_lies_exigent_un_lien_des_deux_cotes(self, _inv):
        self._connecter('Admin')
        corps = {'valeurs': {'consultation.portee': 'etablissements_lies',
                             'cooperation.etablissements_lies': ['clinique-voisine']}}
        self.assertEqual(self._patch(corps).status_code, status.HTTP_400_BAD_REQUEST)
        self._connecter('Admin', tenant=self.autre)
        self.assertEqual(self._patch({'valeurs': {'cooperation.etablissements_lies': ['hopital-test']}}).status_code,
                         status.HTTP_200_OK)
        self._connecter('Admin')
        self.assertEqual(self._patch(corps).status_code, status.HTTP_200_OK)

    # ---------------------------------------------------------------- versions et journal (5.5)
    def test_chaque_modification_est_journalisee(self, _inv):
        self._connecter('Admin')
        self._patch({'valeurs': {'consultation.validite': 7}, 'motif': 'conseil'})
        log = AdminActionLog.objects.get(action=AdminAction.TENANT_TECHNICAL_CONFIG_UPDATED,
                                         target_tenant_id=self.tenant.id)
        self.assertEqual(log.metadata['reglages_version'], 1)
        self.assertEqual(log.metadata['reglages_modifies'], ['consultation.validite'])

    def test_historique_des_versions(self, _inv):
        self._connecter('Admin')
        self._patch({'valeurs': {'consultation.validite': 7}, 'motif': 'décision du conseil'})
        self._patch({'valeurs': {'sortie.solde_exige': True}})
        r = self.client.get(MINE + 'historique/')
        self.assertEqual([v['version'] for v in r.data], [2, 1])
        self.assertEqual(r.data[1]['motif'], 'décision du conseil')
        self.assertEqual(r.data[1]['changements'], [{'cle': 'consultation.validite', 'avant': 14, 'apres': 7}])
        self.assertEqual(r.data[0]['changements'], [{'cle': 'sortie.solde_exige', 'avant': False, 'apres': True}])

    def test_les_anciennes_versions_sont_converties(self, _inv):
        ConfigurationParametres.objects.create(tenant=self.tenant, version=1, valeurs={
            'consultation.validite_heures': 48, 'garant.obligatoire': False, 'remises.actives': True})
        self._connecter('Admin')
        valeurs = self.client.get(MINE).data['valeurs']
        self.assertEqual(valeurs['consultation.validite'], 2)
        self.assertEqual(valeurs['garant.obligatoire'], 'jamais')
        self.assertNotIn('remises.actives', valeurs)

    def test_lecture_interne_en_vigueur_et_par_version(self, _inv):
        self._connecter('Admin')
        self._patch({'valeurs': {'consultation.validite': 2}})
        self._patch({'valeurs': {'consultation.validite': 3}})
        self.client.credentials(HTTP_X_INTERNAL_SERVICE_TOKEN=JETON)
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}')
        self.assertEqual((r.data['version'], r.data['valeurs']['consultation.validite']), (2, 3))
        self.assertIn('surcharges', r.data)
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}&version=1')
        self.assertEqual(r.data['valeurs']['consultation.validite'], 2)
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}&version=9')
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_lecture_interne_sans_jeton_refusee(self, _inv):
        r = self.client.get(f'/api/tenants/parametres/resolve/?tenant={self.tenant.id}')
        self.assertIn(r.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_les_etablissements_sont_separes(self, _inv):
        self._connecter('Admin')
        self._patch({'valeurs': {'sortie.solde_exige': True}})
        self._connecter('Admin', tenant=self.autre)
        r = self.client.get(MINE)
        self.assertEqual(r.data['version'], 0)
        self.assertFalse(r.data['valeurs']['sortie.solde_exige'])

    # ---------------------------------------------------------------- plateforme (5.2, 5.3)
    def _plateforme(self):
        self.client.credentials(HTTP_X_USER_ID='p1', HTTP_X_USER_ROLES='PLATFORM_ADMIN')

    def test_l_administrateur_de_la_plateforme_regle_un_etablissement(self, _inv):
        self._plateforme()
        r = self.client.patch(f'/api/tenants/{self.tenant.id}/parametres/',
                              {'valeurs': {'urgences.paiement': 'paiement_d_abord'}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['valeurs']['urgences.paiement'], 'paiement_d_abord')
        r = self.client.get(f'/api/tenants/{self.tenant.id}/parametres/historique/')
        self.assertEqual(len(r.data), 1)

    def test_les_quatre_modeles_de_l_axe_1_sont_charges(self, _inv):
        self._plateforme()
        r = self.client.get('/api/tenants/modeles-etablissement/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        donnees = r.data.get('results', r.data) if isinstance(r.data, dict) else r.data
        self.assertEqual([m['nom'] for m in donnees],
                         ['Hôpital public', 'Hôpital privé', 'Clinique', 'Petit hôpital ou centre de santé'])

    def test_creation_avec_un_modele(self, _inv):
        self._plateforme()
        public = ModeleEtablissement.objects.get(nom='Hôpital public')
        url = f'/api/tenants/{self.tenant.id}/parametres/initialiser/'
        creation = {'accueil.encaissement': 'caisse', 'parcours.ordre': 'paiement_puis_parametres',
                    'consultation.validite': 0, 'urgences.paiement': 'paiement_d_abord', 'assurance.active': False}
        r = self.client.post(url, {'modele': str(public.id), 'valeurs': creation}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)  # carnet et caution à demander
        self.assertIn('Caution', r.data['detail'])
        creation.update({'patient.carnet': 1000, 'hospitalisation.caution': 300000})
        r = self.client.post(url, {'modele': str(public.id), 'valeurs': creation}, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data['version'], 1)
        self.assertTrue(r.data['valeurs']['sortie.solde_exige'])  # préréglé par le modèle
        self.assertEqual(r.data['valeurs']['consultation.validite'], 0)
        r = self.client.post(url, {'modele': str(public.id), 'valeurs': creation}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)  # déjà initialisé

    def test_dupliquer_et_adapter_un_modele(self, _inv):
        self._plateforme()
        clinique = ModeleEtablissement.objects.get(nom='Clinique')
        r = self.client.post(f'/api/tenants/modeles-etablissement/{clinique.id}/dupliquer/',
                             {'nom': 'Clinique de quartier'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        r = self.client.patch(f"/api/tenants/modeles-etablissement/{r.data['id']}/",
                              {'valeurs': {'parametres.regle': 'toujours'}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        r = self.client.patch(f"/api/tenants/modeles-etablissement/{clinique.id}/",
                              {'valeurs': {'parametres.regle': 'parfois'}}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_les_modeles_sont_reserves_a_la_plateforme(self, _inv):
        self._connecter('Admin')
        self.assertEqual(self.client.get('/api/tenants/modeles-etablissement/').status_code,
                         status.HTTP_403_FORBIDDEN)

    def test_catalogue_pour_la_creation(self, _inv):
        self._plateforme()
        r = self.client.get('/api/tenants/modeles-etablissement/catalogue/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['creation'], ['accueil.encaissement', 'parcours.ordre', 'consultation.validite',
                                              'urgences.paiement', 'assurance.active'])
        self.assertEqual(len(r.data['catalogue']), len(CATALOGUE))


class RattachementHopitalPrincipalTests(APITestCase):
    """Base neuve : l'hôpital principal reçoit son fonctionnement en place en étant créé."""

    def test_reglages_poses_a_la_creation_et_pas_en_double(self):
        from io import StringIO
        from django.core.management import call_command
        from .hopital_principal import HOPITAL_PRINCIPAL_ID
        from .models import ConfigurationParametres, Tenant
        Tenant.objects.filter(id=HOPITAL_PRINCIPAL_ID).delete()
        call_command("rattacher_hopital_principal", stdout=StringIO())
        confs = ConfigurationParametres.objects.filter(tenant_id=HOPITAL_PRINCIPAL_ID)
        self.assertEqual(confs.count(), 1)
        v = confs.get().valeurs
        self.assertEqual(v["urgences.paiement"], "soins_d_abord")
        self.assertEqual(v["consultation.validite"], 1)
        self.assertIs(v["soins.actes_factures"], False)
        self.assertEqual(set(v), set(CATALOGUE))
        call_command("rattacher_hopital_principal", stdout=StringIO())
        self.assertEqual(ConfigurationParametres.objects.filter(tenant_id=HOPITAL_PRINCIPAL_ID).count(), 1)
