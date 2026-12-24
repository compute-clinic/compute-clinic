"""Tests de la gestion du catalogue (CM-S4-01, CAT-1)."""
from decimal import Decimal
from types import SimpleNamespace

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import (
    ArchiveInventaire, LigneArchiveInventaire, LigneLivraison, LigneSortie, Livraison,
    Materiel, MaterielDurable, MaterielMedical, Sortie,
)

BASE_URL = "/api/compta_matiere"
MEDICAL_URL = f"{BASE_URL}/materiels-medicaux/"
DURABLE_URL = f"{BASE_URL}/materiels-durables/"


def make_user(*roles):
    return SimpleNamespace(id="u-1", roles=list(roles), tenant_id=None, is_authenticated=True)


class CatalogueTest(APITestCase):
    def setUp(self):
        self.login("ComptableMatiere")

    def login(self, *roles):
        self.client.force_authenticate(user=make_user(*roles))

    def medical_data(self, **fields):
        return {
            "code_materiel": "MED-001", "nom_Materiel": "Compresses", "categorie": "CONSOMMABLE",
            "unite_mesure": "BOITE", "prix_achat_unitaire": "100.00", "prix_vente_unitaire": "150.00", **fields,
        }

    def create_medical(self, **fields):
        response = self.client.post(MEDICAL_URL, self.medical_data(**fields), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return MaterielMedical.objects.get(code_materiel=response.data['code_materiel'])

    def url(self, material, action=""):
        base = MEDICAL_URL if isinstance(material, MaterielMedical) else DURABLE_URL
        return f"{base}{material.pk}/{action}"

    def deliver(self, material, quantity=10, number="BL-1"):
        return self.client.post(f"{BASE_URL}/livraisons/enregistrer/", {
            "bon_livraison_numero": number, "nom_fournisseur": "F", "contact_fournisseur": "600000000",
            "date_reception": timezone.now().isoformat(), "id_personnel_receptionnaire": "u-1",
            "lines": [{"material_id": material.pk, "quantite_conforme": quantity}],
        }, format='json')

    def take_out(self, material, quantity, number="SRT-1"):
        return self.client.post(f"{BASE_URL}/sorties/enregistrer/", {
            "numero_sortie": number, "date_sortie": timezone.now().isoformat(),
            "motif_sortie": "UTILISATION_SERVICE", "idPersonnel": "u-1",
            "lignes": [{"id_materiel": material.pk, "quantite": quantity}],
        }, format='json')

    def assert_conflict(self, response, code):
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
        self.assertEqual(response.data['code'], code)
        self.assertTrue(response.data['detail'])

    # --- Création et modification ---

    def test_created_material_starts_active_with_no_stock(self):
        material = self.create_medical(critical_threshold=25, quantite_stock=500, is_active=False)
        self.assertEqual((material.quantite_stock, material.critical_threshold, material.is_active), (0, 25, True))

    def test_threshold_defaults_to_ten_and_refuses_negative_values(self):
        self.assertEqual(self.create_medical().critical_threshold, 10)
        response = self.client.post(
            MEDICAL_URL, self.medical_data(code_materiel="MED-002", critical_threshold=-1), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('critical_threshold', response.data)

    def test_code_already_used_is_refused_with_a_readable_message(self):
        self.create_medical()
        durable = {"code_materiel": "MED-001", "nom_Materiel": "Lit", "prix_achat_unitaire": "1000.00",
                   "Etat": "BON_ETAT", "localisation": "Magasin"}
        for url, data in ((MEDICAL_URL, self.medical_data()), (DURABLE_URL, durable)):
            response = self.client.post(url, data, format='json')
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(response.data['code_materiel'], ["Un article avec le code MED-001 existe déjà."])

    def test_code_longer_than_fifty_characters_is_refused(self):
        response = self.client.post(MEDICAL_URL, self.medical_data(code_materiel="M" * 51), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code_materiel', response.data)

    def test_medical_material_can_be_edited(self):
        material = self.create_medical()
        response = self.client.patch(self.url(material), {
            "nom_Materiel": "Compresses stériles", "prix_achat_unitaire": "120.00", "prix_vente_unitaire": "180.00",
            "critical_threshold": 30, "categorie": "REACTIF", "unite_mesure": "SACHET",
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        material.refresh_from_db()
        self.assertEqual(
            (material.nom_Materiel, material.prix_achat_unitaire, material.prix_vente_unitaire,
             material.critical_threshold, material.categorie, material.unite_mesure),
            ("Compresses stériles", Decimal("120.00"), Decimal("180.00"), 30, "REACTIF", "SACHET"))

    def test_durable_material_can_be_created_and_edited(self):
        response = self.client.post(DURABLE_URL, {
            "code_materiel": "DUR-001", "nom_Materiel": "Lit", "prix_achat_unitaire": "1000.00",
            "Etat": "BON_ETAT", "localisation": "Magasin", "critical_threshold": 2,
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        bed = MaterielDurable.objects.get()
        response = self.client.patch(self.url(bed), {"localisation": "Maternité", "critical_threshold": 1}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        bed.refresh_from_db()
        self.assertEqual((bed.localisation, bed.critical_threshold), ("Maternité", 1))

    def test_edit_cannot_change_stock_or_active_flag(self):
        material = self.create_medical()
        response = self.client.patch(self.url(material), {"nom_Materiel": "X", "quantite_stock": 5}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('quantite_stock', response.data)
        self.client.patch(self.url(material), {"nom_Materiel": "Y", "is_active": False}, format='json')
        material.refresh_from_db()
        self.assertEqual((material.nom_Materiel, material.quantite_stock, material.is_active), ("Y", 0, True))

    # --- Droits ---

    def test_other_roles_cannot_manage_the_catalogue(self):
        material = self.create_medical()
        for role in ("Pharmacien", "Directeur", "Infirmiere"):
            self.login(role)
            with self.subTest(role=role):
                for response in (
                    self.client.post(MEDICAL_URL, self.medical_data(code_materiel="MED-009"), format='json'),
                    self.client.patch(self.url(material), {"nom_Materiel": "X"}, format='json'),
                    self.client.put(self.url(material), self.medical_data(), format='json'),
                    self.client.post(self.url(material, "desactiver/")),
                    self.client.post(self.url(material, "reactiver/")),
                    self.client.delete(self.url(material)),
                    self.client.delete(f"{BASE_URL}/materiels/{material.pk}/"),
                ):
                    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.client.get(MEDICAL_URL).status_code, status.HTTP_200_OK)
        self.assertEqual(Materiel.objects.count(), 1)

    def test_administrator_can_manage_the_catalogue(self):
        self.login("Admin")
        self.create_medical()

    def test_pharmacy_screens_can_still_adjust_stock(self):
        """Vente et inventaire de la pharmacie envoient seulement « quantite_stock »."""
        material = self.create_medical()
        self.login("Pharmacien")
        response = self.client.patch(self.url(material), {"quantite_stock": 8}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        material.refresh_from_db()
        self.assertEqual(material.quantite_stock, 8)

    # --- Désactivation ---

    def test_material_with_stock_cannot_be_deactivated(self):
        material = self.create_medical()
        self.deliver(material)
        self.assert_conflict(self.client.post(self.url(material, "desactiver/")), 'ARTICLE_EN_STOCK')
        self.assertEqual(self.take_out(material, 10).status_code, status.HTTP_201_CREATED)
        response = self.client.post(self.url(material, "desactiver/"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(response.data['is_active'])

    def test_inactive_material_cannot_be_received_or_taken_out_until_reactivated(self):
        material = self.create_medical()
        self.client.post(self.url(material, "desactiver/"))

        response = self.deliver(material)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("désactivé", str(response.data['lines'][0]))
        response = self.take_out(material, 1)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'ARTICLE_DESACTIVE')
        self.assert_conflict(
            self.client.patch(self.url(material), {"quantite_stock": 8}, format='json'), 'ARTICLE_DESACTIVE')
        self.assertEqual(Livraison.objects.count() + Sortie.objects.count(), 0)

        self.assertTrue(self.client.post(self.url(material, "reactiver/")).data['is_active'])
        self.assertEqual(self.deliver(material).status_code, status.HTTP_201_CREATED)

    def test_old_line_routes_also_refuse_an_inactive_material(self):
        material = self.create_medical()
        self.client.post(self.url(material, "desactiver/"))
        delivery = Livraison.objects.create(
            bon_livraison_numero="BL-9", nom_fournisseur="F", contact_fournisseur="6",
            date_reception=timezone.now(), montant_total=0, id_personnel_receptionnaire="u-1")
        output = Sortie.objects.create(
            numero_sortie="S-9", date_sortie=timezone.now(), motif_sortie="VENTE", idPersonnel="u-1")
        response = self.client.post(f"{BASE_URL}/lignes-livraison/", {
            "id_livraison": delivery.pk, "materiel": material.pk, "type_materiel": "MEDICAL",
            "code_materiel": "MED-001", "nom_materiel": "Compresses", "quantite_conforme": 1,
            "quantite_non_conforme": 0, "prix_unitaire_achat": "100.00"}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('materiel', response.data)
        response = self.client.post(f"{BASE_URL}/lignes-sortie/", {
            "id_sortie": output.pk, "id_materiel": material.pk, "type_materiel": "MEDICAL", "quantite": 1,
            "code_materiel": "MED-001", "nom_materiel": "Compresses"}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('id_materiel', response.data)
        self.assertEqual(LigneLivraison.objects.count() + LigneSortie.objects.count(), 0)

    def test_list_can_be_filtered_on_active_materials(self):
        self.create_medical()
        inactive = self.create_medical(code_materiel="MED-002")
        self.client.post(self.url(inactive, "desactiver/"))
        codes = lambda **params: {item['code_materiel'] for item in self.client.get(MEDICAL_URL, params).data}
        self.assertEqual(codes(), {"MED-001", "MED-002"})
        self.assertEqual(codes(is_active="true"), {"MED-001"})
        self.assertEqual(codes(is_active="false"), {"MED-002"})

    # --- Suppression ---

    def test_material_without_movement_can_be_deleted(self):
        material = self.create_medical()
        self.assertEqual(self.client.delete(self.url(material)).status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Materiel.objects.count(), 0)

    def test_material_with_movements_cannot_be_deleted(self):
        delivered = self.create_medical()
        self.deliver(delivered)
        self.take_out(delivered, 10)
        counted = self.create_medical(code_materiel="MED-002")
        archive = ArchiveInventaire.objects.create(code_archive="ARC-1", id_responsable="u-1")
        LigneArchiveInventaire.objects.create(
            id_archive=archive, id_materiel=counted, code_materiel="MED-002", nom_materiel="Compresses",
            quantite_ancien_stock=0, quantite_nouveau_stock=0)
        for material in (delivered, counted):
            self.assert_conflict(self.client.delete(self.url(material)), 'ARTICLE_AVEC_MOUVEMENTS')
            self.assert_conflict(
                self.client.delete(f"{BASE_URL}/materiels/{material.pk}/"), 'ARTICLE_AVEC_MOUVEMENTS')
        self.assertEqual(Materiel.objects.count(), 2)

    def test_material_with_stock_but_no_movement_cannot_be_deleted(self):
        material = self.create_medical()
        Materiel.objects.filter(pk=material.pk).update(quantite_stock=3)
        self.assert_conflict(self.client.delete(self.url(material)), 'ARTICLE_EN_STOCK')
