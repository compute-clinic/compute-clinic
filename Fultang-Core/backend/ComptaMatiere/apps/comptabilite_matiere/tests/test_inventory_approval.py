"""Tests des écarts, du rapport et de la décision du Directeur (CM-S4-04, RG-CM-009)."""
from decimal import Decimal
from threading import Barrier, Thread
from types import SimpleNamespace
from unittest.mock import patch

from django.db import connection
from django.test import skipUnlessDBFeature
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from ..models import ArchiveInventaire, LigneArchiveInventaire, MaterielDurable, MaterielMedical, Rapport

BASE_URL = "/api/compta_matiere"
URL = f"{BASE_URL}/archives-inventaire/"
LINES_URL = f"{BASE_URL}/lignes-archive/"


def make_user(role, user_id):
    return SimpleNamespace(id=user_id, roles=[role], tenant_id=None, is_authenticated=True)


class InventoryMixin:
    def create_materials(self):
        self.gloves = MaterielMedical.objects.create(
            code_materiel="MED-1", nom_Materiel="Gants", prix_achat_unitaire=100, prix_vente_unitaire=150,
            quantite_stock=20, categorie="CONSOMMABLE", unite_mesure="BOITE")
        self.bed = MaterielDurable.objects.create(
            code_materiel="DUR-1", nom_Materiel="Lit", prix_achat_unitaire=1000, quantite_stock=4,
            Etat="BON_ETAT", localisation="Maternité")

    def as_accountant(self):
        self.client.force_authenticate(user=make_user("ComptableMatiere", "u-1"))

    def as_director(self):
        self.client.force_authenticate(user=make_user("Directeur", "u-2"))

    def start(self):
        self.as_accountant()
        self.archive_id = self.client.post(f"{URL}demarrer/", {}, format='json').data['id_archive']

    def count(self, material, quantity):
        self.as_accountant()
        line = LigneArchiveInventaire.objects.get(id_archive=self.archive_id, id_materiel=material.pk)
        response = self.client.put(f"{LINES_URL}batch_update/", {"updates": [
            {"id_ligne_archive": line.pk, "quantite_nouveau_stock": quantity}]}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def act(self, action, **data):
        return self.client.post(f"{URL}{self.archive_id}/{action}/", data, format='json')

    def submit(self):
        self.as_accountant()
        response = self.act("soumettre")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response

    def submit_counts(self, gloves, beds):
        self.start()
        self.count(self.gloves, gloves)
        self.count(self.bed, beds)
        return self.submit()

    def stock(self, material):
        material.refresh_from_db()
        return material.quantite_stock


class InventoryApprovalTest(InventoryMixin, APITestCase):
    def setUp(self):
        self.create_materials()

    def deliver(self, material, quantity):
        self.as_accountant()
        response = self.client.post(f"{BASE_URL}/livraisons/enregistrer/", {
            "bon_livraison_numero": "BL-1", "nom_fournisseur": "F", "contact_fournisseur": "600000000",
            "date_reception": timezone.now().isoformat(), "id_personnel_receptionnaire": "u-1",
            "lines": [{"material_id": material.pk, "quantite_conforme": quantity}]}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def take_out(self, material, quantity):
        self.as_accountant()
        response = self.client.post(f"{BASE_URL}/sorties/enregistrer/", {
            "numero_sortie": f"S-{timezone.now().timestamp()}", "date_sortie": timezone.now().isoformat(),
            "motif_sortie": "UTILISATION_SERVICE", "idPersonnel": "u-1",
            "lignes": [{"id_materiel": material.pk, "quantite": quantity}]}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def assert_conflict(self, response, code):
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
        self.assertEqual(response.data['code'], code)

    # --- Soumission et rapport ---

    def test_submission_creates_the_gap_report_without_changing_stock(self):
        response = self.submit_counts(gloves=17, beds=5)
        self.assertEqual((response.data['statut'], response.data['submitted_by']), ("A_VALIDER", "u-1"))
        summary = response.data['gap_summary']
        self.assertEqual(
            (summary['surplus_count'], summary['shortage_count'], summary['surplus_value'],
             summary['shortage_value'], summary['net_value']),
            (1, 1, Decimal(1000), Decimal(300), Decimal(700)))
        report = Rapport.objects.get()
        self.assertEqual(
            (report.type_rapport, report.id_destinataire, report.archive_associee_id, report.id_expediteur),
            ("INVENTAIRE", "DIRECTION", self.archive_id, "u-1"))
        self.assertEqual(response.data['rapport_associe'], report.pk)
        self.assertIn("Gants (MED-1) : stock figé 20, compté 17, écart -3, correction -3", report.corps)
        self.assertIn("Valeur nette : 700 FCFA", report.corps)
        self.assertEqual((self.stock(self.gloves), self.stock(self.bed)), (20, 4))

    def test_submission_is_refused_while_a_material_is_not_counted(self):
        self.start()
        self.count(self.gloves, 20)
        response = self.act("soumettre")
        self.assert_conflict(response, 'ARTICLES_NON_COMPTES')
        self.assertIn("Lit", response.data['detail'])
        self.assertEqual(Rapport.objects.count(), 0)

    def test_submitted_inventory_is_frozen_for_the_accountant(self):
        self.submit_counts(gloves=17, beds=4)
        line = LigneArchiveInventaire.objects.first()
        self.assert_conflict(self.client.patch(
            f"{LINES_URL}{line.pk}/", {"quantite_nouveau_stock": 1}, format='json'), 'INVENTAIRE_NON_OUVERT')
        self.assert_conflict(self.act("annuler"), 'INVENTAIRE_NON_OUVERT')
        self.assert_conflict(self.act("soumettre"), 'INVENTAIRE_NON_OUVERT')
        self.assert_conflict(self.client.post(f"{URL}demarrer/", {}, format='json'), 'INVENTAIRE_EN_COURS')
        self.assert_conflict(self.client.delete(f"{URL}{self.archive_id}/"), 'INVENTAIRE_ARCHIVE')

    # --- Approbation ---

    def test_approval_aligns_stock_on_the_counts(self):
        self.submit_counts(gloves=17, beds=5)
        self.as_director()
        response = self.act("approuver", comment="Vu")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            (response.data['statut'], response.data['decided_by'], response.data['decision_comment']),
            ("CLOTURE", "u-2", "Vu"))
        self.assertIsNotNone(response.data['date_termine'])
        self.assertEqual((self.stock(self.gloves), self.stock(self.bed)), (17, 5))
        self.assert_conflict(self.act("approuver"), 'INVENTAIRE_NON_SOUMIS')
        self.assertEqual(self.stock(self.gloves), 17)

    def test_movement_after_the_count_is_kept(self):
        self.submit_counts(gloves=18, beds=4)
        self.deliver(self.gloves, 10)
        self.as_director()
        self.act("approuver")
        self.assertEqual(self.stock(self.gloves), 28)

    def test_movement_before_the_count_is_not_applied_twice(self):
        self.start()
        self.take_out(self.gloves, 5)
        self.count(self.gloves, 15)
        self.count(self.bed, 4)
        response = self.submit()
        line = next(item for item in response.data['lignes'] if item['code_materiel'] == "MED-1")
        self.assertEqual((line['difference'], line['stock_at_count'], line['correction']), (-5, 15, 0))
        self.assertEqual(response.data['gap_summary']['shortage_count'], 0)
        self.as_director()
        self.act("approuver")
        self.assertEqual(self.stock(self.gloves), 15)

    def test_approval_is_refused_when_stock_would_become_negative(self):
        self.submit_counts(gloves=0, beds=5)
        self.take_out(self.gloves, 3)
        self.as_director()
        response = self.act("approuver")
        self.assert_conflict(response, 'CORRECTION_IMPOSSIBLE')
        self.assertIn("Gants", response.data['detail'])
        self.assertEqual((self.stock(self.gloves), self.stock(self.bed)), (17, 4))
        self.assertEqual(ArchiveInventaire.objects.get().statut, "A_VALIDER")

    def test_failure_during_approval_changes_nothing(self):
        self.submit_counts(gloves=17, beds=5)
        self.as_director()
        self.client.raise_request_exception = False
        with patch('apps.comptabilite_matiere.inventory._record_decision', side_effect=RuntimeError):
            self.assertEqual(self.act("approuver").status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual((self.stock(self.gloves), self.stock(self.bed)), (20, 4))

    # --- Rejet ---

    def test_rejection_reopens_the_inventory_with_its_counts(self):
        self.submit_counts(gloves=17, beds=4)
        self.as_director()
        for data in ({}, {"comment": "  "}):
            self.assertEqual(self.act("rejeter", **data).status_code, status.HTTP_400_BAD_REQUEST)
        response = self.act("rejeter", comment="Recompter les gants")
        self.assertEqual(
            (response.data['statut'], response.data['decision_comment'], response.data['date_termine']),
            ("OUVERT", "Recompter les gants", None))
        self.assertEqual(self.stock(self.gloves), 20)
        self.assertEqual(LigneArchiveInventaire.objects.get(code_materiel="MED-1").quantite_nouveau_stock, 17)
        self.count(self.gloves, 19)
        self.assertEqual(self.submit().data['decision_comment'], "")
        self.as_director()
        self.act("approuver")
        self.assertEqual(self.stock(self.gloves), 19)

    # --- Droits et contournements ---

    def test_only_the_director_decides(self):
        self.submit_counts(gloves=17, beds=4)
        for role in ("ComptableMatiere", "Pharmacien", "Infirmiere"):
            self.client.force_authenticate(user=make_user(role, "u-3"))
            with self.subTest(role=role):
                for action in ("approuver", "rejeter"):
                    self.assertEqual(self.act(action, comment="x").status_code, status.HTTP_403_FORBIDDEN)
        self.as_director()
        self.assertEqual(self.act("annuler").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.stock(self.gloves), 20)

    def test_accountant_cannot_bypass_the_director(self):
        self.start()
        self.count(self.gloves, 1)
        self.assert_conflict(self.act("terminer"), 'VALIDATION_REQUISE')
        self.client.patch(
            f"{URL}{self.archive_id}/", {"statut": "CLOTURE", "requires_approval": False}, format='json')
        archive = ArchiveInventaire.objects.get()
        self.assertEqual((archive.statut, archive.requires_approval), ("OUVERT", True))
        self.assertEqual(self.stock(self.gloves), 20)

    def test_pharmacy_inventory_still_closes_without_the_director(self):
        self.client.force_authenticate(user=make_user("Pharmacien", "u-3"))
        self.archive_id = self.client.post(
            URL, {"code_archive": "ARC-P", "id_responsable": "u-3"}, format='json').data['id_archive']
        line = self.client.post(LINES_URL, {
            "id_archive": self.archive_id, "id_materiel": self.gloves.pk, "code_materiel": "MED-1",
            "nom_materiel": "Gants", "quantite_ancien_stock": 20}, format='json').data
        self.client.patch(
            f"{LINES_URL}{line['id_ligne_archive']}/", {"quantite_nouveau_stock": 12}, format='json')
        self.assertEqual(self.act("terminer").status_code, status.HTTP_200_OK)
        self.assertEqual(self.stock(self.gloves), 12)


@skipUnlessDBFeature('has_select_for_update')
class SimultaneousDecisionTest(InventoryMixin, APITransactionTestCase):
    def test_simultaneous_decisions_apply_the_correction_once(self):
        self.create_materials()
        self.submit_counts(gloves=17, beds=4)
        barrier, codes = Barrier(6), []

        def decide(number):
            client = APIClient()
            client.force_authenticate(user=make_user("Directeur", f"u-{number}"))
            action = "approuver" if number % 2 else "rejeter"
            try:
                barrier.wait(timeout=10)
                codes.append(client.post(
                    f"{URL}{self.archive_id}/{action}/", {"comment": "x"}, format='json').status_code)
            finally:
                connection.close()

        threads = [Thread(target=decide, args=(number,)) for number in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(codes), [200] + [409] * 5)
        archive = ArchiveInventaire.objects.get()
        self.assertEqual(self.stock(self.gloves), 17 if archive.statut == "CLOTURE" else 20)
