from unittest.mock import patch

from django.test import RequestFactory, TestCase, override_settings
from rest_framework.test import APITestCase
from rest_framework import status
from config.authentication import GatewayHeaderAuthentication
from config.tenant_routing.context import set_tenant_context
from .models import Batiment, Etage, Salle, TypeBatiment, TypeSalle

# Établissement de test (commun/memoire/2026-12-14-tests-dans-un-etablissement.md) :
# chaque requête porte l'identité ajoutée par la passerelle ; seule la base est simulée.
ETABLISSEMENT_TEST = "11111111-1111-4111-8111-111111111111"
ADMIN_TEST = "9b914558-975f-4b3a-bdaa-d67e95740837"


class DansUnEtablissementMixin:
    """Place le test dans un établissement de test, comme le fait la passerelle (AH-15)."""

    roles_test = "Admin"

    def setUp(self):
        # La base de l'établissement de test est la base de test.
        patcher = patch("config.tenant_routing.router.ensure_connection_alias", return_value="default")
        patcher.start()
        self.addCleanup(patcher.stop)
        # Le service « Gestion des infrastructures » est activé pour cet établissement.
        patcher = patch("config.permissions.functional_service_cache.get", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Le personnel n'est jamais appelé pour de vrai : faux personnel avec ses services (IP-S1-06).
        from config import personnel_client
        personnel_client.vider_le_cache()
        self.addCleanup(personnel_client.vider_le_cache)
        self.services_du_personnel = {1: "Chirurgie", 6: "Maternité"}
        patcher = patch("config.personnel_client._lire_services", side_effect=lambda request: dict(self.services_du_personnel))
        self.lire_services = patcher.start()
        self.addCleanup(patcher.stop)
        set_tenant_context(ETABLISSEMENT_TEST)
        self.addCleanup(lambda: set_tenant_context(None))
        self.client.credentials(
            HTTP_X_USER_ID=ADMIN_TEST,
            HTTP_X_USER_ROLES=self.roles_test,
            HTTP_X_TENANT_ID=ETABLISSEMENT_TEST,
        )
        super().setUp()


class InfrastructuresAPITests(DansUnEtablissementMixin, APITestCase):

    def setUp(self):
        super().setUp()
        self.type_bat = TypeBatiment.objects.create(nom="HOPITAL_PRINCIPAL", description="Bâtiment principal")
        self.type_salle = TypeSalle.objects.create(nom="REPOS", description="Salle de repos")

        self.batiment = Batiment.objects.create(
            nom='Hôpital Central',
            type=self.type_bat,
            nb_etages=2,
            date_construction='1990-01-01',
            responsable_id=None,
            statut='VALIDE',
        )
        
        self.etage = Etage.objects.create(
            numero=1,
            batiment=self.batiment
        )

        self.salle = Salle.objects.create(
            nom='Salle de repos',
            type=self.type_salle,
            capacite=10,
            numero='101A',
            statut='DISPONIBLE',
            etage=self.etage
        )

    def test_create_type_batiment(self):
        response = self.client.post('/api/types-batiment/', {'nom': 'ANNEXE'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_list_batiments(self):
        response = self.client.get('/api/batiments/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_create_batiment(self):
        nouveau_type = TypeBatiment.objects.create(nom="PAVILLON")
        nouveau_batiment = {
            'nom': 'Annexe Nord',
            'type': nouveau_type.id,
            'nb_etages': 1,
            'date_construction': '2005-06-15'
        }
        response = self.client.post('/api/batiments/', nouveau_batiment, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Batiment.objects.count(), 2) 

    def test_update_batiment(self):
        donnees_modifiees = {
            'nom': 'Hôpital Central Rénové',
            'type': self.type_bat.id,
            'nb_etages': 5,
            'date_construction': '1990-01-01'
        }
        url = f'/api/batiments/{self.batiment.id}/'
        response = self.client.put(url, donnees_modifiees, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.batiment.refresh_from_db()
        self.assertEqual(self.batiment.nom, 'Hôpital Central Rénové')
        self.assertEqual(self.batiment.nb_etages, 5)

    def test_delete_batiment(self):
        # Un bâtiment validé ne se supprime pas (il se met hors service) ; une demande, si.
        url = f'/api/batiments/{self.batiment.id}/'
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        Batiment.objects.filter(pk=self.batiment.pk).update(statut='DEMANDE')
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Batiment.objects.count(), 0)

    def test_create_etage(self):
        # Le bâtiment a 2 niveaux (0 et 1) ; le 1er étage existe déjà : on ajoute le rez-de-chaussée.
        data = {
            'numero': 0,
            'batiment': self.batiment.id
        }
        response = self.client.post('/api/etages/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_salle(self):
        data = {
            'nom': 'Chambre 102',
            'type': self.type_salle.id,
            'nb_places_total': 2,  # nom du champ de l'API (source : capacite), celui qu'envoie l'écran
            'numero': '102B',
            'statut': 'OCCUPEE',
            'etage': self.etage.id
        }
        response = self.client.post('/api/salles/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class GatewayHeaderAuthenticationTenantTests(TestCase):
    """
    Phase 4 — Tenant Context Propagation.

    Le service reçoit, valide et expose le tenant_id transmis par la
    Gateway via X-Tenant-ID. Il ne réalise aucun filtrage métier par
    tenant à ce stade (hors périmètre de cette phase).
    """

    def setUp(self):
        self.factory = RequestFactory()
        self.auth = GatewayHeaderAuthentication()

    def test_authenticate_exposes_tenant_id_from_header(self):
        request = self.factory.get(
            "/api/batiments/",
            HTTP_X_USER_ID="9b914558-975f-4b3a-bdaa-d67e95740837",
            HTTP_X_USER_ROLES="Admin",
            HTTP_X_TENANT_ID="11111111-1111-1111-1111-111111111111",
        )

        user, auth = self.auth.authenticate(request)

        self.assertEqual(user.id, "9b914558-975f-4b3a-bdaa-d67e95740837")
        self.assertEqual(user.roles, ["Admin"])
        self.assertEqual(user.tenant_id, "11111111-1111-1111-1111-111111111111")
        self.assertIsNone(auth)

    def test_authenticate_without_tenant_header_leaves_tenant_id_none(self):
        """Pool non assigné (dev/legacy) : pas de X-Tenant-ID → tenant_id=None."""
        request = self.factory.get(
            "/api/batiments/",
            HTTP_X_USER_ID="9b914558-975f-4b3a-bdaa-d67e95740837",
            HTTP_X_USER_ROLES="Admin",
        )

        user, _ = self.auth.authenticate(request)

        self.assertIsNone(user.tenant_id)

    def test_authenticate_without_user_id_returns_none(self):
        """Comportement inchangé : sans X-User-ID, pas d'authentification."""
        request = self.factory.get("/api/batiments/")
        self.assertIsNone(self.auth.authenticate(request))


class DroitsParRoleTests(DansUnEtablissementMixin, APITestCase):
    """IP-S1-04 (AH-29) : qui peut écrire dans les infrastructures, drapeau INFRA_PERMISSIONS_ENFORCED."""

    roles_test = "Receptionniste"

    def setUp(self):
        super().setUp()
        self.type_bat = TypeBatiment.objects.create(nom="PRINCIPAL")
        self.batiment = Batiment.objects.create(nom="Bloc A", type=self.type_bat, nb_etages=1,
                                                date_construction="2000-01-01")

    def _en_tant_que(self, role):
        self.client.credentials(HTTP_X_USER_ID=ADMIN_TEST, HTTP_X_USER_ROLES=role,
                                HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)

    @override_settings(INFRA_PERMISSIONS_ENFORCED=False)
    def test_drapeau_eteint_la_reception_supprime_encore_un_batiment(self):
        reponse = self.client.delete(f'/api/batiments/{self.batiment.id}/')
        self.assertEqual(reponse.status_code, status.HTTP_204_NO_CONTENT)

    @override_settings(INFRA_PERMISSIONS_ENFORCED=True)
    def test_reception_lit_mais_ne_modifie_rien(self):
        self.assertEqual(self.client.get('/api/batiments/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/salles/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(f'/api/batiments/{self.batiment.id}/').status_code,
                         status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post('/api/types-salle/', {'nom': 'X'}, format='json').status_code,
                         status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.delete('/api/salles/999999/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Batiment.objects.filter(pk=self.batiment.pk).exists())

    @override_settings(INFRA_PERMISSIONS_ENFORCED=True)
    def test_infirmiere_et_rh_refusees_en_ecriture(self):
        for role in ('Infirmiere', 'ResponsableRH', 'ComptableMatiere'):
            self._en_tant_que(role)
            reponse = self.client.patch(f'/api/batiments/{self.batiment.id}/', {'nom': 'x'}, format='json')
            self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN, role)

    @override_settings(INFRA_PERMISSIONS_ENFORCED=True)
    def test_direction_ecrit(self):
        for role in ('Admin', 'Directeur'):
            self._en_tant_que(role)
            reponse = self.client.patch(f'/api/batiments/{self.batiment.id}/', {'nom': f'Bloc {role}'}, format='json')
            self.assertEqual(reponse.status_code, status.HTTP_200_OK, role)


class ServicesEtArborescenceTests(DansUnEtablissementMixin, APITestCase):
    """IP-S1-06 : nom réel du service, contrôle du service (VALIDATE_SERVICE_ID), capacité obligatoire, arbre."""

    def setUp(self):
        super().setUp()
        type_bat = TypeBatiment.objects.create(nom="PRINCIPAL")
        self.type_salle = TypeSalle.objects.create(nom="HOSPITALISATION")
        self.batiment = Batiment.objects.create(nom="Pavillon A", type=type_bat, nb_etages=2,
                                                date_construction="2020-01-01", statut="VALIDE", code="A")
        self.etage = Etage.objects.create(numero=1, batiment=self.batiment)
        self.salle = Salle.objects.create(nom="Chambre 101", type=self.type_salle, capacite=2, numero="101",
                                          etage=self.etage, service_id=6, nb_lits=2, nb_places_disponibles=1)

    def _nouvelle_salle(self, **extra):
        return {"numero": "102", "type": self.type_salle.id, "etage": self.etage.id, "nb_places_total": 2, **extra}

    def test_la_salle_porte_le_nom_reel_de_son_service(self):
        reponse = self.client.get(f"/api/salles/{self.salle.id}/")
        self.assertEqual(reponse.data["service_nom"], "Maternité")

    def test_une_liste_de_salles_lit_le_personnel_une_seule_fois(self):
        Salle.objects.create(nom="Chambre 102", type=self.type_salle, capacite=1, numero="102",
                             etage=self.etage, service_id=1)
        reponse = self.client.get("/api/salles/")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(self.lire_services.call_count, 1)

    def test_personnel_muet_la_liste_s_affiche_quand_meme(self):
        from config.personnel_client import PersonnelIndisponible
        self.lire_services.side_effect = PersonnelIndisponible()
        reponse = self.client.get(f"/api/salles/{self.salle.id}/")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.data["service_nom"], "Service #6")

    def test_salle_sans_capacite_refusee_avec_un_message(self):
        donnees = self._nouvelle_salle()
        donnees.pop("nb_places_total")
        reponse = self.client.post("/api/salles/", donnees, format="json")
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        # Une chambre d'hospitalisation se compte en lits (recette du 29/12).
        self.assertIn("nb_lits", reponse.data)

    @override_settings(VALIDATE_SERVICE_ID=True)
    def test_drapeau_allume_service_inexistant_refuse(self):
        reponse = self.client.post("/api/salles/", self._nouvelle_salle(service=99), format="json")
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("service", reponse.data)
        self.assertFalse(Salle.objects.filter(numero="102").exists())

    @override_settings(VALIDATE_SERVICE_ID=True)
    def test_drapeau_allume_service_existant_accepte(self):
        reponse = self.client.post("/api/salles/", self._nouvelle_salle(service=1), format="json")
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)
        self.assertEqual(reponse.data["service_nom"], "Chirurgie")

    @override_settings(VALIDATE_SERVICE_ID=True)
    def test_drapeau_allume_personnel_muet_503(self):
        from config.personnel_client import PersonnelIndisponible
        self.lire_services.side_effect = PersonnelIndisponible()
        reponse = self.client.patch(f"/api/salles/{self.salle.id}/", {"service": 1}, format="json")
        self.assertEqual(reponse.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.salle.refresh_from_db()
        self.assertEqual(self.salle.service_id, 6)

    @override_settings(VALIDATE_SERVICE_ID=True)
    def test_service_cree_entre_temps_relu_avant_de_refuser(self):
        self.client.get(f"/api/salles/{self.salle.id}/")  # remplit le cache sans le service 7
        self.services_du_personnel[7] = "Pédiatrie"
        reponse = self.client.patch(f"/api/salles/{self.salle.id}/", {"service": 7}, format="json")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)

    @override_settings(VALIDATE_SERVICE_ID=False)
    def test_drapeau_eteint_rien_ne_change(self):
        reponse = self.client.post("/api/salles/", self._nouvelle_salle(service=99), format="json")
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)

    def test_identite_de_la_requete_transmise_au_personnel(self):
        from config import personnel_client
        from django.test import RequestFactory
        requete = RequestFactory().get("/", HTTP_X_USER_ID="u1", HTTP_X_USER_ROLES="Admin",
                                       HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)
        entetes = personnel_client._entetes(requete)
        self.assertEqual((entetes["X-User-ID"], entetes["X-Tenant-ID"]), ("u1", ETABLISSEMENT_TEST))

    def test_arborescence(self):
        reponse = self.client.get("/api/arborescence/")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        [batiment] = reponse.data["batiments"]
        [etage] = batiment["etages"]
        [salle] = etage["salles"]
        self.assertEqual((batiment["nom"], etage["numero"], salle["numero"]), ("Pavillon A", 1, "101"))
        self.assertEqual(salle["service_nom"], "Maternité")
        # Chambre : elle se compte en lits, pas en places (recette du 29/12) ; créée ici sans lits.
        self.assertEqual(reponse.data["totaux"], {"batiments": 1, "etages": 1, "salles": 1, "places": 0,
                                                  "places_disponibles": 0, "lits": 0, "lits_occupes": 0,
                                                  "lits_libres": 0, "batiments_en_attente": 0})
        self.assertEqual(salle["code"], "A-101")
        self.assertTrue(reponse.data["noms_des_services_lus"])

    def test_arborescence_vide_sans_erreur(self):
        Batiment.objects.all().delete()
        reponse = self.client.get("/api/arborescence/")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.data["batiments"], [])
        self.assertEqual(reponse.data["totaux"]["salles"], 0)

    def test_responsable_du_batiment_est_un_uuid(self):
        reponse = self.client.patch(f"/api/batiments/{self.batiment.id}/",
                                    {"responsable_id": "74732c3f-e7a7-440b-9af9-e818bacb3ddb"}, format="json")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        reponse = self.client.patch(f"/api/batiments/{self.batiment.id}/", {"responsable_id": "pas-un-agent"}, format="json")
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)

