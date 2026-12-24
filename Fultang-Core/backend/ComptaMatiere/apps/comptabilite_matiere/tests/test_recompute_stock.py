"""Tests du recalcul du stock après un inventaire ou une sortie défectueuse (CM-S4-05)."""
from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from ..models import ArchiveInventaire, LigneArchiveInventaire, LigneSortie, Materiel, Sortie
from .test_inventory_approval import LINES_URL, URL, InventoryMixin, make_user

BASE_URL = "/api/compta_matiere"


class RecomputeStockTest(InventoryMixin, APITestCase):
    def setUp(self):
        self.create_materials()
        Materiel.objects.update(quantite_stock=0)
        self.move("livraisons", {
            "bon_livraison_numero": "BL-1", "nom_fournisseur": "F", "contact_fournisseur": "600000000",
            "date_reception": timezone.now().isoformat(), "id_personnel_receptionnaire": "u-1",
            "lines": [{"material_id": self.gloves.pk, "quantite_conforme": 20, "quantite_non_conforme": 3},
                      {"material_id": self.bed.pk, "quantite_conforme": 4}]})

    def move(self, kind, data):
        self.as_accountant()
        response = self.client.post(f"{BASE_URL}/{kind}/enregistrer/", data, format='json')
        self.assertEqual(response.status_code, 201, response.data)

    def take_out(self, reason, quantity):
        self.move("sorties", {
            "numero_sortie": "S-1", "date_sortie": timezone.now().isoformat(), "motif_sortie": reason,
            "idPersonnel": "u-1", "lignes": [{"id_materiel": self.gloves.pk, "quantite": quantity}]})

    def recompute(self, **options):
        output = StringIO()
        call_command('recompute_stock', stdout=output, **options)
        return output.getvalue()

    def test_defective_output_is_deducted_but_delivery_rejection_is_not(self):
        self.take_out("DEFECTUEUX", 5)
        self.assertEqual(self.stock(self.gloves), 15)
        Materiel.objects.filter(pk=self.gloves.pk).update(quantite_stock=999)
        self.assertIn("999 → 15", self.recompute())
        self.assertEqual(self.stock(self.gloves), 15)

    def test_approved_inventory_corrections_are_kept(self):
        self.start()
        self.take_out("UTILISATION_SERVICE", 5)
        self.count(self.gloves, 13)
        self.count(self.bed, 6)
        self.submit()
        self.assertIn("0 matériel(s)", self.recompute())
        self.as_director()
        self.act("approuver")
        self.assertIn("0 matériel(s)", self.recompute())
        self.assertEqual((self.stock(self.gloves), self.stock(self.bed)), (13, 6))

    def test_pharmacy_inventory_is_kept(self):
        self.client.force_authenticate(user=make_user("Pharmacien", "u-3"))
        self.archive_id = self.client.post(
            URL, {"code_archive": "ARC-P", "id_responsable": "u-3"}, format='json').data['id_archive']
        line = self.client.post(LINES_URL, {
            "id_archive": self.archive_id, "id_materiel": self.gloves.pk, "code_materiel": "MED-1",
            "nom_materiel": "Gants", "quantite_ancien_stock": 20}, format='json').data
        self.client.patch(f"{LINES_URL}{line['id_ligne_archive']}/", {"quantite_nouveau_stock": 12}, format='json')
        self.client.patch(
            f"{BASE_URL}/materiels-medicaux/{self.gloves.pk}/", {"quantite_stock": 12}, format='json')
        self.act("terminer")
        self.recompute()
        self.assertEqual(self.stock(self.gloves), 12)

    def test_wrong_stock_is_corrected_and_dry_run_writes_nothing(self):
        Materiel.objects.filter(pk=self.gloves.pk).update(quantite_stock=999)
        self.assertIn("999 → 20", self.recompute(dry_run=True))
        self.assertEqual(self.stock(self.gloves), 999)
        self.recompute()
        self.assertEqual(self.stock(self.gloves), 20)

    def test_material_with_an_ambiguous_old_defective_output_is_left_alone(self):
        output = Sortie.objects.create(
            numero_sortie="OLD", date_sortie=timezone.now() - timedelta(days=400), motif_sortie="DEFECTUEUX",
            idPersonnel="u-1")
        LigneSortie.objects.create(
            id_sortie=output, id_materiel=self.gloves, code_materiel="MED-1", nom_materiel="Gants",
            type_materiel="MEDICAL", quantite=2)
        Materiel.objects.filter(pk=self.gloves.pk).update(quantite_stock=999)
        self.assertIn("MED-1 (Gants): non recalculé", self.recompute())
        self.assertEqual(self.stock(self.gloves), 999)

    def test_material_with_an_old_closed_inventory_is_left_alone(self):
        archive = ArchiveInventaire.objects.create(code_archive="OLD", id_responsable="u-1", statut="CLOTURE")
        LigneArchiveInventaire.objects.create(
            id_archive=archive, id_materiel=self.bed, code_materiel="DUR-1", nom_materiel="Lit",
            quantite_ancien_stock=4, quantite_nouveau_stock=2)
        Materiel.objects.filter(pk=self.bed.pk).update(quantite_stock=2)
        self.assertIn("DUR-1 (Lit): non recalculé", self.recompute())
        self.assertEqual(self.stock(self.bed), 2)
