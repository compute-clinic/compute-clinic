"""Tests de la livraison « tout ou rien » (CM-S3-02, BF-22, LIV-5).

Les tests tournent dans le contexte d'établissement posé par TenantAwareTestRunner.
"""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import LigneLivraison, Livraison, Materiel, MaterielDurable, MaterielMedical

URL = "/api/compta_matiere/livraisons/enregistrer/"


class CompleteDeliveryTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=User.objects.create_user(username='cm', password='x'))
        self.syringes = MaterielMedical.objects.create(
            code_materiel="MED-001", nom_Materiel="Seringues", categorie="CONSOMMABLE",
            unite_mesure="BOITE", prix_achat_unitaire=Decimal("100.00"),
            prix_vente_unitaire=Decimal("150.00"), quantite_stock=50,
        )

    def payload(self, lines, **header):
        return {
            "bon_livraison_numero": "BL-TEST-1",
            "nom_fournisseur": "Fournisseur A",
            "contact_fournisseur": "600000000",
            "date_reception": timezone.now().isoformat(),
            "lines": lines,
            **header,
        }

    def existing_line(self, **fields):
        return {"material_id": self.syringes.pk, "quantite_conforme": 10, **fields}

    def new_medical_line(self, code="MED-002", **material_fields):
        return {
            "material_type": "MEDICAL",
            "new_material": {
                "code_materiel": code, "nom_Materiel": "Compresses", "categorie": "CONSOMMABLE",
                "unite_mesure": "BOITE", "prix_achat_unitaire": "200.00",
                "prix_vente_unitaire": "300.00", **material_fields,
            },
            "quantite_conforme": 5,
        }

    def new_durable_line(self, **material_fields):
        return {
            "material_type": "DURABLE",
            "new_material": {
                "code_materiel": "DUR-001", "nom_Materiel": "Tensiomètre",
                "prix_achat_unitaire": "9000.00", "Etat": "BON_ETAT",
                "localisation": "Magasin", **material_fields,
            },
            "quantite_conforme": 2,
        }

    def post(self, payload):
        return self.client.post(URL, payload, format='json')

    def assert_nothing_saved(self):
        self.assertEqual(Livraison.objects.count(), 0)
        self.assertEqual(LigneLivraison.objects.count(), 0)
        self.assertEqual(list(Materiel.objects.values_list('code_materiel', flat=True)), ["MED-001"])
        self.syringes.refresh_from_db()
        self.assertEqual(self.syringes.quantite_stock, 50)

    def test_accepted_delivery_saves_everything(self):
        response = self.post(self.payload(
            [self.existing_line(quantite_non_conforme=3), self.new_medical_line(), self.new_durable_line()]
        ))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(len(response.data['lines']), 3)
        self.syringes.refresh_from_db()
        self.assertEqual(self.syringes.quantite_stock, 60)
        self.assertEqual(MaterielMedical.objects.get(code_materiel="MED-002").quantite_stock, 5)
        self.assertEqual(MaterielDurable.objects.get(code_materiel="DUR-001").quantite_stock, 2)
        # 10 x 100 + 5 x 200 + 2 x 9000 : seules les quantités conformes comptent
        self.assertEqual(Decimal(response.data['montant_total']), Decimal("20000.00"))

    def test_invalid_line_leaves_no_ghost_material(self):
        """Cas LIV-5 : l'état invalide du second article ne laisse pas le premier au catalogue."""
        response = self.post(self.payload(
            [self.existing_line(), self.new_medical_line(), self.new_durable_line(Etat="EN_BON_ETAT")]
        ))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Etat', response.data['lines'][2]['new_material'])
        self.assert_nothing_saved()

    def test_failure_in_the_middle_rolls_back_everything(self):
        """La base échoue sur la dernière ligne, après création d'articles et hausse du stock."""
        original_save = LigneLivraison.save
        saved_lines = []

        def failing_save(line, *args, **kwargs):
            if len(saved_lines) == 2:
                raise IntegrityError("échec simulé")
            original_save(line, *args, **kwargs)
            saved_lines.append(line)

        with patch.object(LigneLivraison, 'save', failing_save):
            response = self.post(self.payload(
                [self.existing_line(), self.new_medical_line(), self.new_durable_line()]
            ))
        self.assertEqual(len(saved_lines), 2)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_saved()

    def test_unknown_material_saves_nothing(self):
        response = self.post(self.payload(
            [self.new_medical_line(), {"material_id": 999999, "quantite_conforme": 1}]
        ))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_saved()

    def test_duplicate_delivery_number_saves_nothing_more(self):
        self.assertEqual(self.post(self.payload([self.existing_line()])).status_code, 201)
        response = self.post(self.payload([self.new_medical_line()]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['bon_livraison_numero'], ["Une livraison avec le bon n°BL-TEST-1 existe déjà."])
        self.assertFalse(Materiel.objects.filter(code_materiel="MED-002").exists())

    def test_delivery_number_rules_on_both_routes(self):
        """Le message lisible ne doit faire perdre ni l'unicité ni la longueur maximale."""
        self.assertEqual(self.post(self.payload([self.existing_line()])).status_code, 201)
        header = {key: value for key, value in self.payload([]).items() if key != 'lines'}
        old_route = "/api/compta_matiere/livraisons/"
        response = self.client.post(old_route, {**header, 'montant_total': 0}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['bon_livraison_numero'], ["Une livraison avec le bon n°BL-TEST-1 existe déjà."])
        for number in ("X" * 51, ""):
            payload = {**self.payload([self.existing_line()]), 'bon_livraison_numero': number}
            response = self.post(payload)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('bon_livraison_numero', response.data)
        self.assertEqual(Livraison.objects.count(), 1)

    def test_refused_number_can_be_used_again(self):
        self.assertEqual(self.post(self.payload([self.new_medical_line(unite_mesure="?")])).status_code, 400)
        self.assertEqual(self.post(self.payload([self.new_medical_line()])).status_code, 201)

    def test_same_code_for_two_new_materials_refused(self):
        response = self.post(self.payload([self.new_medical_line(), self.new_medical_line()]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_saved()

    def test_two_lines_of_same_material_add_up(self):
        response = self.post(self.payload([self.existing_line(), self.existing_line(quantite_conforme=7)]))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.syringes.refresh_from_db()
        self.assertEqual(self.syringes.quantite_stock, 67)

    def test_invalid_lines_refused(self):
        invalid_lines = [
            [],
            [{"quantite_conforme": 1}],
            [{**self.new_medical_line(), "material_id": self.syringes.pk}],
            [self.existing_line(quantite_conforme=0)],
            [self.existing_line(quantite_conforme=-1)],
        ]
        for lines in invalid_lines:
            with self.subTest(lines=lines):
                self.assertEqual(self.post(self.payload(lines)).status_code, 400)
        self.assert_nothing_saved()

    def test_catalogue_values_and_zero_opening_stock_are_enforced(self):
        new_line = self.new_medical_line(quantite_stock=500)
        response = self.post(self.payload([{**self.existing_line(), "prix_unitaire_achat": "1.00"}, new_line]))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        existing_line = LigneLivraison.objects.get(materiel_id=self.syringes.pk)
        self.assertEqual(existing_line.prix_unitaire_achat, Decimal("100.00"))
        self.assertEqual(existing_line.type_materiel, "MEDICAL")
        self.assertEqual(Materiel.objects.get(code_materiel="MED-002").quantite_stock, 5)


class DeliveryLineAtomicityTest(APITestCase):
    def test_failed_line_does_not_raise_stock(self):
        """Ancienne route : une ligne refusée par la base ne laisse plus le stock augmenté."""
        material = Materiel.objects.create(
            code_materiel="DUR-009", nom_Materiel="Lit", prix_achat_unitaire=Decimal("100.00"), quantite_stock=4,
        )
        delivery = Livraison.objects.create(
            bon_livraison_numero="BL-9", nom_fournisseur="F", contact_fournisseur="6",
            date_reception=timezone.now(), montant_total=0,
        )
        with self.assertRaises(IntegrityError):
            LigneLivraison.objects.create(
                id_livraison=delivery, materiel=material, type_materiel="DURABLE",
                quantite_conforme=3, prix_unitaire_achat=None,
            )
        material.refresh_from_db()
        self.assertEqual(material.quantite_stock, 4)
