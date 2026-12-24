"""Tests de la livraison d'un matériel durable, comme un lit (CM-S3-03, BF-22, LIV-4).

Les tests tournent dans le contexte d'établissement posé par TenantAwareTestRunner.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import LigneLivraison, Livraison, MaterielDurable

BASE_URL = "/api/compta_matiere"


class DurableDeliveryTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=User.objects.create_user(username='cm', password='x'))
        self.delivery_count = 0

    def register(self, line):
        self.delivery_count += 1
        return self.client.post(f"{BASE_URL}/livraisons/enregistrer/", {
            "bon_livraison_numero": f"BL-LIT-{self.delivery_count}",
            "nom_fournisseur": "Fournisseur A",
            "contact_fournisseur": "600000000",
            "date_reception": timezone.now().isoformat(),
            "lines": [line],
        }, format='json')

    def bed_line(self, code="DUR-001", quantity=4, **material_fields):
        return {
            "material_type": "DURABLE",
            "new_material": {
                "code_materiel": code, "nom_Materiel": "Lit médicalisé",
                "prix_achat_unitaire": "250000.00", "Etat": "BON_ETAT",
                "localisation": "Magasin central", **material_fields,
            },
            "quantite_conforme": quantity,
        }

    def test_received_bed_is_listed_with_state_and_location(self):
        response = self.register(self.bed_line())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(LigneLivraison.objects.get().type_materiel, "DURABLE")

        durables = self.client.get(f"{BASE_URL}/materiels-durables/").data
        self.assertEqual(len(durables), 1)
        self.assertEqual(durables[0]['nom_Materiel'], "Lit médicalisé")
        self.assertEqual(durables[0]['Etat'], "BON_ETAT")
        self.assertEqual(durables[0]['localisation'], "Magasin central")
        self.assertEqual(durables[0]['quantite_stock'], 4)
        self.assertTrue(durables[0]['est_operationnel'])

    def test_each_state_of_the_model_is_accepted(self):
        for index, state in enumerate(MaterielDurable.EtatChoices.values):
            with self.subTest(state=state):
                response = self.register(self.bed_line(code=f"DUR-10{index}", Etat=state))
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                self.assertEqual(MaterielDurable.objects.get(code_materiel=f"DUR-10{index}").Etat, state)

    def test_unknown_state_or_empty_location_saves_nothing(self):
        for fields in ({"Etat": "EN_BON_ETAT"}, {"localisation": "  "}):
            with self.subTest(fields=fields):
                self.assertEqual(self.register(self.bed_line(**fields)).status_code, 400)
        self.assertEqual(MaterielDurable.objects.count(), 0)
        self.assertEqual(Livraison.objects.count(), 0)

    def test_receiving_an_existing_durable_adds_to_its_quantity(self):
        self.register(self.bed_line())
        bed = MaterielDurable.objects.get()
        response = self.register({"material_id": bed.pk, "quantite_conforme": 2})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        bed.refresh_from_db()
        self.assertEqual(bed.quantite_stock, 6)
        self.assertEqual(bed.localisation, "Magasin central")

    def test_repair_then_return_to_service(self):
        """Avant, « remettre en service » tombait en erreur : l'état EN_BON_ETAT n'existe pas."""
        bed = MaterielDurable.objects.create(
            code_materiel="DUR-001", nom_Materiel="Lit", prix_achat_unitaire=Decimal("100.00"),
            quantite_stock=1, localisation="Chirurgie",
        )
        url = f"{BASE_URL}/materiels-durables/{bed.pk}"
        self.assertEqual(self.client.post(f"{url}/mettre_en_reparation/").status_code, 200)
        bed.refresh_from_db()
        self.assertEqual(bed.Etat, "EN_REPARATION")

        self.assertEqual(self.client.post(f"{url}/remettre_en_service/").status_code, 200)
        bed.refresh_from_db()
        self.assertEqual(bed.Etat, "BON_ETAT")
        self.assertEqual(self.client.post(f"{url}/remettre_en_service/").status_code, 400)
