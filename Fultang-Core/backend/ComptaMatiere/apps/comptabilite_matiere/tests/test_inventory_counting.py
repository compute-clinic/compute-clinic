"""Tests du stock théorique figé et de la feuille de comptage (CM-S4-03, BF-26)."""
from decimal import Decimal
from types import SimpleNamespace

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import ArchiveInventaire, LigneArchiveInventaire, Materiel, MaterielDurable, MaterielMedical

BASE_URL = "/api/compta_matiere"
LINES_URL = f"{BASE_URL}/lignes-archive/"


class InventoryCountingTest(APITestCase):
    def setUp(self):
        self.login("ComptableMatiere")
        self.gloves = self.create_medical("MED-1", "Gants", 20)
        self.bed = MaterielDurable.objects.create(
            code_materiel="DUR-1", nom_Materiel="Lit", prix_achat_unitaire=1000, quantite_stock=4,
            Etat="BON_ETAT", localisation="Maternité")

    def login(self, role):
        self.client.force_authenticate(
            user=SimpleNamespace(id="u-1", roles=[role], tenant_id=None, is_authenticated=True))

    def create_medical(self, code, name, stock, **fields):
        return MaterielMedical.objects.create(
            code_materiel=code, nom_Materiel=name, prix_achat_unitaire=100, prix_vente_unitaire=150,
            quantite_stock=stock, categorie="CONSOMMABLE", unite_mesure="BOITE", **fields)

    def start(self):
        response = self.client.post(f"{BASE_URL}/archives-inventaire/demarrer/", {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data['id_archive']

    def sheet(self, archive_id):
        return {line['code_materiel']: line for line in self.client.get(LINES_URL, {"archive": archive_id}).data}

    def count(self, *updates):
        return self.client.put(f"{LINES_URL}batch_update/", {"updates": [
            {"id_ligne_archive": line_id, "quantite_nouveau_stock": quantity} for line_id, quantity in updates
        ]}, format='json')

    # --- Gel ---

    def test_sheet_lists_medical_and_durable_materials_with_their_stock(self):
        self.create_medical("MED-2", "Ancien article", 0, is_active=False)
        sheet = self.sheet(self.start())
        self.assertEqual(set(sheet), {"MED-1", "DUR-1"})
        gloves, bed = sheet["MED-1"], sheet["DUR-1"]
        self.assertEqual((gloves['quantite_ancien_stock'], gloves['material_type'], gloves['location'],
                          gloves['prix_vente']), (20, 'MEDICAL', '', '150.00'))
        self.assertEqual((bed['quantite_ancien_stock'], bed['material_type'], bed['location'],
                          bed['prix_vente']), (4, 'DURABLE', 'Maternité', None))
        self.assertIsNone(gloves['quantite_nouveau_stock'])
        self.assertIsNone(gloves['difference'])

    def test_frozen_stock_ignores_later_movements(self):
        archive_id = self.start()
        now = timezone.now().isoformat()
        delivery = self.client.post(f"{BASE_URL}/livraisons/enregistrer/", {
            "bon_livraison_numero": "BL-1", "nom_fournisseur": "F", "contact_fournisseur": "600000000",
            "date_reception": now, "id_personnel_receptionnaire": "u-1",
            "lines": [{"material_id": self.gloves.pk, "quantite_conforme": 10}]}, format='json')
        self.assertEqual(delivery.status_code, status.HTTP_201_CREATED, delivery.data)
        output = self.client.post(f"{BASE_URL}/sorties/enregistrer/", {
            "numero_sortie": "S-1", "date_sortie": now, "motif_sortie": "UTILISATION_SERVICE", "idPersonnel": "u-1",
            "lignes": [{"id_materiel": self.bed.pk, "quantite": 1}]}, format='json')
        self.assertEqual(output.status_code, status.HTTP_201_CREATED, output.data)
        self.gloves.refresh_from_db()
        self.assertEqual(self.gloves.quantite_stock, 30)
        sheet = self.sheet(archive_id)
        self.assertEqual(
            (sheet["MED-1"]['quantite_ancien_stock'], sheet["DUR-1"]['quantite_ancien_stock']), (20, 4))

    def test_frozen_stock_cannot_be_edited(self):
        line = self.sheet(self.start())["MED-1"]
        response = self.client.patch(f"{LINES_URL}{line['id_ligne_archive']}/", {
            "quantite_ancien_stock": 999, "quantite_nouveau_stock": 18, "difference": 5, "code_materiel": "X",
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        saved = LigneArchiveInventaire.objects.get(pk=line['id_ligne_archive'])
        self.assertEqual(
            (saved.quantite_ancien_stock, saved.quantite_nouveau_stock, saved.difference, saved.code_materiel),
            (20, 18, -2, "MED-1"))

    def test_long_material_name_does_not_block_the_inventory(self):
        self.create_medical("MED-3", "N" * 200, 1)
        self.assertEqual(self.sheet(self.start())["MED-3"]['nom_materiel'], "N" * 150)

    def test_sheet_needs_a_constant_number_of_queries(self):
        def queries_for(archive_id):
            with self.assertNumQueries(1):
                self.assertEqual(self.client.get(LINES_URL, {"archive": archive_id}).status_code, 200)
        for number in range(5):
            self.create_medical(f"MED-1{number}", "A", number)
        queries_for(self.start())

    def test_line_created_by_the_pharmacy_screen_takes_the_real_stock(self):
        self.login("Pharmacien")
        archive = ArchiveInventaire.objects.create(code_archive="ARC-P", id_responsable="u-1")
        response = self.client.post(LINES_URL, {
            "id_archive": archive.pk, "id_materiel": self.gloves.pk, "code_materiel": "MED-1",
            "nom_materiel": "Gants", "prix_vente": 150, "quantite_ancien_stock": 3}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['quantite_ancien_stock'], 20)

    # --- Saisie en lot ---

    def test_counts_are_saved_with_their_difference_and_stock_is_unchanged(self):
        archive_id = self.start()
        sheet = self.sheet(archive_id)
        response = self.count((sheet["MED-1"]['id_ligne_archive'], 25), (sheet["DUR-1"]['id_ligne_archive'], 0))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data['updated_ids']), 2)
        sheet = self.sheet(archive_id)
        self.assertEqual((sheet["MED-1"]['difference'], sheet["MED-1"]['statut_difference']), (5, "EXCEDENT"))
        self.assertEqual((sheet["DUR-1"]['difference'], sheet["DUR-1"]['statut_difference']), (-4, "DEFICIT"))
        self.assertEqual(
            dict(Materiel.objects.values_list('code_materiel', 'quantite_stock')), {"MED-1": 20, "DUR-1": 4})

    def test_a_count_can_be_cleared(self):
        archive_id = self.start()
        line_id = self.sheet(archive_id)["MED-1"]['id_ligne_archive']
        self.count((line_id, 5))
        self.count((line_id, None))
        line = self.sheet(archive_id)["MED-1"]
        self.assertEqual(
            (line['quantite_nouveau_stock'], line['difference'], line['statut_difference']), (None, None, None))

    def test_one_invalid_count_saves_nothing(self):
        archive_id = self.start()
        line_id = self.sheet(archive_id)["MED-1"]['id_ligne_archive']
        for wrong in ((line_id + 1, -1), (line_id + 1, "abc"), (line_id + 1, 2 ** 31), (999999, 3)):
            with self.subTest(wrong=wrong):
                self.assertEqual(self.count((line_id, 5), wrong).status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIsNone(self.sheet(archive_id)["MED-1"]['quantite_nouveau_stock'])

    def test_lines_are_locked_once_the_inventory_is_no_longer_open(self):
        archive_id = self.start()
        line_id = self.sheet(archive_id)["MED-1"]['id_ligne_archive']
        for state in ("CLOTURE", "ANNULE"):
            ArchiveInventaire.objects.filter(pk=archive_id).update(statut=state)
            with self.subTest(state=state):
                for response in (
                    self.count((line_id, 5)),
                    self.client.patch(f"{LINES_URL}{line_id}/", {"quantite_nouveau_stock": 5}, format='json'),
                    self.client.delete(f"{LINES_URL}{line_id}/"),
                ):
                    self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
                    self.assertEqual(response.data['code'], 'INVENTAIRE_NON_OUVERT')
        self.assertIsNone(LigneArchiveInventaire.objects.get(pk=line_id).quantite_nouveau_stock)
