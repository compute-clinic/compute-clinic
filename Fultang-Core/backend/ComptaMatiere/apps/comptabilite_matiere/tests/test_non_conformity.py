"""Tests des non-conformités et avaries (CM-S3-04, BF-25, RG-CM-004 ; écarts LIV-3 et SOR-3)."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.db import IntegrityError
from django.core.management import call_command
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..evaluation_besoin import _consommation_par_jour
from ..models import LigneSortie, Livraison, MaterielMedical, Rapport, Sortie

BASE_URL = "/api/compta_matiere"
ACCOUNTANT_ID = "11111111-1111-1111-1111-111111111111"
DIRECTOR_ID = "22222222-2222-2222-2222-222222222222"


def make_user(user_id, *roles):
    return SimpleNamespace(id=user_id, roles=list(roles), tenant_id=None, is_authenticated=True)


class NonConformityTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=make_user(ACCOUNTANT_ID, "ComptableMatiere"))
        self.compresses = MaterielMedical.objects.create(
            code_materiel="MED-001", nom_Materiel="Compresses", categorie="CONSOMMABLE",
            unite_mesure="BOITE", prix_achat_unitaire=Decimal("100.00"),
            prix_vente_unitaire=Decimal("150.00"), quantite_stock=0,
        )
        # Stock de départ apporté par une livraison, comme l'exige le projet.
        self.assertEqual(self.deliver(50, 0, number="BL-0").status_code, 201)

    def deliver(self, compliant, rejected, number="BL-1"):
        return self.client.post(f"{BASE_URL}/livraisons/enregistrer/", {
            "bon_livraison_numero": number,
            "nom_fournisseur": "Fournisseur A",
            "contact_fournisseur": "600000000",
            "date_reception": timezone.now().isoformat(),
            "id_personnel_receptionnaire": ACCOUNTANT_ID,
            "lines": [{
                "material_id": self.compresses.pk,
                "quantite_conforme": compliant,
                "quantite_non_conforme": rejected,
            }],
        }, format='json')

    def output(self, reason, quantity=3):
        return self.client.post(f"{BASE_URL}/sorties/enregistrer/", {
            "numero_sortie": "SRT-1", "date_sortie": timezone.now().isoformat(),
            "motif_sortie": reason, "idPersonnel": ACCOUNTANT_ID,
            "lignes": [{"id_materiel": self.compresses.pk, "quantite": quantity}],
        }, format='json')

    def stock(self):
        self.compresses.refresh_from_db()
        return self.compresses.quantite_stock

    def received_subjects(self, user_id):
        response = self.client.get(f"{BASE_URL}/rapports/received/", {"user_id": user_id})
        return [report['objet'] for report in response.data]

    def test_compliant_delivery_creates_no_rejection(self):
        self.assertIsNone(self.deliver(10, 0).data['rejection_number'])
        self.assertEqual(Sortie.objects.count(), 0)
        self.assertEqual(Rapport.objects.count(), 0)

    def test_five_rejected_items_create_output_and_report_without_touching_stock(self):
        response = self.deliver(10, 5)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.stock(), 60)

        rejection = Sortie.objects.get()
        self.assertEqual(rejection.motif_sortie, "DEFECTUEUX")
        self.assertEqual(rejection.numero_sortie, response.data['rejection_number'])
        self.assertEqual(rejection.source_delivery_id, response.data['idLivraison'])
        self.assertEqual(rejection.idPersonnel, ACCOUNTANT_ID)
        self.assertEqual(rejection.lignes.get().quantite, 5)

        report = Rapport.objects.get()
        self.assertEqual(report.type_rapport, "LIVRAISON")
        self.assertIn("Compresses (MED-001) : 5 non conforme(s)", report.corps)
        self.assertIn(rejection.numero_sortie, report.corps)

    def test_fully_rejected_delivery_leaves_stock_unchanged(self):
        self.assertEqual(self.deliver(0, 5).status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.stock(), 50)
        self.assertEqual(LigneSortie.objects.get().quantite, 5)

    def test_editing_a_rejection_line_leaves_stock_unchanged(self):
        self.deliver(10, 5)
        line = LigneSortie.objects.get()
        line.quantite = 2
        line.save()
        self.assertEqual(self.stock(), 60)

    def test_stock_recomputation_agrees_after_a_rejection(self):
        self.deliver(10, 5)
        call_command('recompute_stock', verbosity=0)
        self.assertEqual(self.stock(), 60)

    def test_rejection_is_not_counted_as_consumption(self):
        self.deliver(10, 5)
        self.assertEqual(_consommation_par_jour(self.compresses), 0)
        self.output("UTILISATION_SERVICE", quantity=9)
        self.assertEqual(_consommation_par_jour(self.compresses), Decimal(9) / 90)

    def test_report_failure_cancels_the_delivery(self):
        with patch.object(Rapport.objects, 'create', side_effect=IntegrityError("échec simulé")):
            response = self.deliver(10, 5)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Livraison.objects.count(), 1)
        self.assertEqual(Sortie.objects.count(), 0)
        self.assertEqual(self.stock(), 50)

    def test_defective_stock_item_leaves_stock_and_creates_a_report(self):
        self.assertEqual(self.output("DEFECTUEUX").status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.stock(), 47)
        report = Rapport.objects.get()
        self.assertEqual(report.type_rapport, "STOCK")
        self.assertIn("SRT-1", report.objet)

    def test_other_output_reasons_create_no_report(self):
        self.assertEqual(self.output("UTILISATION_SERVICE").status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rapport.objects.count(), 0)

    def test_only_directors_receive_management_reports(self):
        self.deliver(10, 5)
        self.assertEqual(self.received_subjects(ACCOUNTANT_ID), [])
        self.client.force_authenticate(user=make_user(DIRECTOR_ID, "Directeur"))
        self.assertEqual(self.received_subjects(DIRECTOR_ID), ["Livraison BL-1 : articles non conformes"])
        unread = self.client.get(f"{BASE_URL}/rapports/received/unread/", {"user_id": DIRECTOR_ID})
        self.assertEqual(len(unread.data), 1)
