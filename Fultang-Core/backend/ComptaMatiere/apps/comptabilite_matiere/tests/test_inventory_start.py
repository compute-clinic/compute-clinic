"""Tests du déclenchement de l'inventaire (CM-S4-02, BF-26, INV-1)."""
from threading import Barrier, Thread
from types import SimpleNamespace

from django.db import connection
from django.test import override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from ..models import ArchiveInventaire, LigneArchiveInventaire, MaterielMedical

URL = "/api/compta_matiere/archives-inventaire/"
LINES_URL = "/api/compta_matiere/lignes-archive/"


def make_user(role, user_id="u-1"):
    return SimpleNamespace(id=user_id, roles=[role], tenant_id=None, is_authenticated=True)


class InventoryStartTest(APITestCase):
    def setUp(self):
        self.login("ComptableMatiere")
        self.prefix = f"ARC-{timezone.localdate():%Y%m%d}-"

    def login(self, role):
        self.client.force_authenticate(user=make_user(role))

    def start(self, **data):
        return self.client.post(f"{URL}demarrer/", data, format='json')

    def assert_conflict(self, response, code):
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
        self.assertEqual(response.data['code'], code)

    def test_accountant_starts_an_inventory_in_their_own_name(self):
        response = self.start(observations="Mensuel", id_responsable="u-9", code_archive="X", statut="CLOTURE")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        archive = ArchiveInventaire.objects.get()
        self.assertEqual(
            (archive.code_archive, archive.id_responsable, archive.statut, archive.observations),
            (f"{self.prefix}01", "u-1", "OUVERT", "Mensuel"))

    def test_only_one_inventory_can_be_open(self):
        self.start()
        response = self.start()
        self.assert_conflict(response, 'INVENTAIRE_EN_COURS')
        self.assertIn(f"{self.prefix}01", response.data['detail'])
        self.assertEqual(ArchiveInventaire.objects.count(), 1)

    def test_code_follows_the_highest_code_of_the_day(self):
        for code in (f"{self.prefix}09", f"{self.prefix}99", f"{self.prefix}AB", "ARC-20200101-500"):
            ArchiveInventaire.objects.create(code_archive=code, id_responsable="u-2", statut="CLOTURE")
        self.assertEqual(self.start().data['code_archive'], f"{self.prefix}100")

    def test_cancelled_inventory_leaves_stock_unchanged_and_allows_a_new_one(self):
        material = MaterielMedical.objects.create(
            code_materiel="MED-1", nom_Materiel="A", prix_achat_unitaire=1, prix_vente_unitaire=2,
            quantite_stock=7, categorie="CONSOMMABLE", unite_mesure="BOITE")
        archive_id = self.start().data['id_archive']
        LigneArchiveInventaire.objects.create(
            id_archive_id=archive_id, id_materiel=material, code_materiel="MED-1", nom_materiel="A",
            quantite_ancien_stock=7, quantite_nouveau_stock=3)
        response = self.client.post(f"{URL}{archive_id}/annuler/")
        self.assertEqual((response.status_code, response.data['statut']), (status.HTTP_200_OK, "ANNULE"))
        material.refresh_from_db()
        self.assertEqual(material.quantite_stock, 7)
        self.assert_conflict(self.client.post(f"{URL}{archive_id}/annuler/"), 'INVENTAIRE_NON_OUVERT')
        self.assertEqual(self.start().data['code_archive'], f"{self.prefix}02")

    def test_closed_inventory_cannot_be_cancelled(self):
        archive = ArchiveInventaire.objects.create(code_archive="ARC-1", id_responsable="u-1", statut="CLOTURE")
        self.assert_conflict(self.client.post(f"{URL}{archive.pk}/annuler/"), 'INVENTAIRE_NON_OUVERT')

    def test_other_roles_can_only_read(self):
        archive_id = self.start().data['id_archive']
        for role in ("Infirmiere", "Directeur"):
            self.login(role)
            with self.subTest(role=role):
                for response in (
                    self.start(),
                    self.client.post(URL, {"code_archive": "Z", "id_responsable": "u"}, format='json'),
                    self.client.post(f"{URL}{archive_id}/annuler/"),
                    self.client.post(f"{URL}{archive_id}/terminer/"),
                    self.client.patch(f"{URL}{archive_id}/", {"statut": "CLOTURE"}, format='json'),
                    self.client.delete(f"{URL}{archive_id}/"),
                    self.client.put(f"{LINES_URL}batch_update/", {"updates": []}, format='json'),
                ):
                    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.client.get(URL).status_code, status.HTTP_200_OK)

    def test_pharmacist_keeps_the_existing_screen_by_default(self):
        self.login("Pharmacien")
        response = self.client.post(URL, {"code_archive": "ARC-P", "id_responsable": "u-3"}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(
            self.client.post(f"{URL}{response.data['id_archive']}/terminer/").status_code, status.HTTP_200_OK)

    @override_settings(INVENTORY_PILOT_ROLES=['ComptableMatiere'])
    def test_pilot_roles_are_configurable(self):
        self.login("Pharmacien")
        self.assertEqual(self.start().status_code, status.HTTP_403_FORBIDDEN)
        self.login("Admin")
        self.assertEqual(self.start().status_code, status.HTTP_201_CREATED)


@skipUnlessDBFeature('has_select_for_update')
class SimultaneousStartTest(APITransactionTestCase):
    def test_simultaneous_starts_open_a_single_inventory(self):
        barrier, codes = Barrier(6), []

        def start(number):
            client = APIClient()
            client.force_authenticate(user=make_user("ComptableMatiere", f"u-{number}"))
            try:
                barrier.wait(timeout=10)
                codes.append(client.post(f"{URL}demarrer/", {}, format='json').status_code)
            finally:
                connection.close()

        threads = [Thread(target=start, args=(number,)) for number in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(codes), [201] + [409] * 5)
        self.assertEqual(ArchiveInventaire.objects.filter(statut="OUVERT").count(), 1)
