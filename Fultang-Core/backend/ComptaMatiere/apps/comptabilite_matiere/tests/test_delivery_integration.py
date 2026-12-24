"""Tests d'intégration de la réception (CM-S3-05).

Chaque scénario passe par les routes HTTP, avec les en-têtes que la Gateway ajoute,
et relit le résultat comme le font les écrans. Rien n'est lu directement en base.
Les règles de détail sont dans test_complete_delivery, test_durable_delivery et
test_non_conformity.
"""
import threading
from decimal import Decimal

from django.db import connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.tenant_routing.context import set_tenant_context

BASE_URL = "/api/compta_matiere"
ACCOUNTANT_ID = "11111111-1111-1111-1111-111111111111"
DIRECTOR_ID = "22222222-2222-2222-2222-222222222222"


def gateway_client(user_id, role):
    return APIClient(HTTP_X_USER_ID=user_id, HTTP_X_USER_ROLES=role)


def delivery_payload(number, *lines):
    return {
        "bon_livraison_numero": number,
        "nom_fournisseur": "Fournisseur A",
        "contact_fournisseur": "600000000",
        "date_reception": timezone.now().isoformat(),
        "id_personnel_receptionnaire": ACCOUNTANT_ID,
        "lines": list(lines),
    }


def new_medical_line(code, compliant, rejected=0, **fields):
    return {
        "material_type": "MEDICAL",
        "new_material": {
            "code_materiel": code, "nom_Materiel": f"Article {code}", "categorie": "CONSOMMABLE",
            "unite_mesure": "BOITE", "prix_achat_unitaire": "100.00", "prix_vente_unitaire": "150.00",
            **fields,
        },
        "quantite_conforme": compliant,
        "quantite_non_conforme": rejected,
    }


def new_bed_line(quantity, **fields):
    return {
        "material_type": "DURABLE",
        "new_material": {
            "code_materiel": "DUR-001", "nom_Materiel": "Lit médicalisé", "prix_achat_unitaire": "250000.00",
            "Etat": "BON_ETAT", "localisation": "Magasin central", **fields,
        },
        "quantite_conforme": quantity,
    }


def existing_line(material_id, compliant, rejected=0):
    return {"material_id": material_id, "quantite_conforme": compliant, "quantite_non_conforme": rejected}


class DeliveryIntegrationTest(APITestCase):
    def setUp(self):
        # Le middleware efface l'établissement après chaque requête : on le remet pour les tests suivants.
        self.addCleanup(set_tenant_context, None)
        self.accountant = gateway_client(ACCOUNTANT_ID, "ComptableMatiere")
        self.director = gateway_client(DIRECTOR_ID, "Directeur")

    def read(self, path, client=None, **params):
        response = (client or self.accountant).get(f"{BASE_URL}/{path}/", params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        data = response.json()
        return data['results'] if isinstance(data, dict) and 'results' in data else data

    def deliver(self, number, *lines, expected=status.HTTP_201_CREATED):
        response = self.accountant.post(
            f"{BASE_URL}/livraisons/enregistrer/", delivery_payload(number, *lines), format='json')
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def medical(self, code):
        return next(item for item in self.read("materiels-medicaux") if item['code_materiel'] == code)

    def snapshot(self):
        return {path: self.read(path) for path in
                ("livraisons", "lignes-livraison", "materiels-medicaux", "materiels-durables", "sorties", "rapports")}

    def test_request_without_gateway_identity_is_refused(self):
        response = APIClient().post(
            f"{BASE_URL}/livraisons/enregistrer/", delivery_payload("BL-1", new_medical_line("MED-001", 5)),
            format='json')
        self.assertIn(response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertEqual(self.read("livraisons"), [])

    def test_full_reception(self):
        delivery = self.deliver("BL-1", new_medical_line("MED-001", 20), new_bed_line(2))

        listed = self.read("livraisons")
        self.assertEqual([item['idLivraison'] for item in listed], [delivery['idLivraison']])
        self.assertEqual(Decimal(listed[0]['montant_total']), Decimal("502000.00"))
        self.assertEqual(len(self.read("lignes-livraison")), 2)
        self.assertEqual(self.medical("MED-001")['quantite_stock'], 20)
        self.assertEqual(self.read("materiels-durables")[0]['quantite_stock'], 2)
        self.assertEqual(self.read("sorties"), [])
        self.assertEqual(self.read("rapports"), [])

    def test_partial_receptions_add_up(self):
        """20 articles attendus, reçus en deux fois. Le contrôle contre la commande relève de CM-S3-01."""
        self.deliver("BL-1", new_medical_line("MED-001", 12))
        material_id = self.medical("MED-001")['idMateriel']
        self.deliver("BL-2", existing_line(material_id, 8))

        self.assertEqual(self.medical("MED-001")['quantite_stock'], 20)
        self.assertEqual(len(self.read("materiels-medicaux")), 1)
        self.assertEqual({item['bon_livraison_numero']: Decimal(item['montant_total'])
                          for item in self.read("livraisons")},
                         {"BL-1": Decimal("1200.00"), "BL-2": Decimal("800.00")})

    def test_goods_entirely_refused_at_reception(self):
        self.deliver("BL-1", new_medical_line("MED-001", 10))
        delivery = self.deliver("BL-2", existing_line(self.medical("MED-001")['idMateriel'], 0, rejected=10))

        self.assertEqual(self.medical("MED-001")['quantite_stock'], 10)
        self.assertEqual(Decimal(delivery['montant_total']), Decimal(0))
        self.assertEqual([item['numero_sortie'] for item in self.read("sorties")], [delivery['rejection_number']])

    def test_delivery_refused_by_the_server_changes_nothing(self):
        self.deliver("BL-1", new_medical_line("MED-001", 10))
        material_id = self.medical("MED-001")['idMateriel']
        before = self.snapshot()

        self.deliver("BL-2", existing_line(material_id, 5, rejected=2), new_medical_line("MED-002", 5),
                     new_bed_line(1, Etat="INCONNU"), expected=status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.snapshot(), before)

        # Après correction, le même numéro de bon est accepté.
        self.deliver("BL-2", existing_line(material_id, 5, rejected=2), new_medical_line("MED-002", 5),
                     new_bed_line(1))
        self.assertEqual(self.medical("MED-001")['quantite_stock'], 15)

    def test_durable_reception_then_repair_and_return(self):
        self.deliver("BL-1", new_bed_line(3))
        bed = self.read("materiels-durables")[0]
        self.assertEqual((bed['Etat'], bed['localisation'], bed['quantite_stock']), ("BON_ETAT", "Magasin central", 3))

        for action, state in (("mettre_en_reparation", "EN_REPARATION"), ("remettre_en_service", "BON_ETAT")):
            response = self.accountant.post(f"{BASE_URL}/materiels-durables/{bed['idMateriel']}/{action}/")
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
            self.assertEqual(self.read(f"materiels-durables/{bed['idMateriel']}")['Etat'], state)
        self.assertEqual(self.read("materiels-durables")[0]['quantite_stock'], 3)

    def test_non_conformity_reaches_the_director(self):
        delivery = self.deliver("BL-1", new_medical_line("MED-001", 10, rejected=5))

        self.assertEqual(self.medical("MED-001")['quantite_stock'], 10)
        output = self.read("sorties")[0]
        self.assertEqual((output['numero_sortie'], output['motif_sortie']),
                         (delivery['rejection_number'], "DEFECTUEUX"))
        self.assertEqual(self.read("rapports/received", user_id=ACCOUNTANT_ID), [])

        reports = self.read("rapports/received/unread", self.director, user_id=DIRECTOR_ID)
        self.assertEqual(len(reports), 1)
        self.assertIn(delivery['rejection_number'], reports[0]['corps'])
        response = self.director.post(f"{BASE_URL}/rapports/{reports[0]['id']}/mark-read/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        self.assertEqual(self.read("rapports/received/unread", self.director, user_id=DIRECTOR_ID), [])

    def test_only_accepted_items_can_leave_the_stock(self):
        self.deliver("BL-1", new_medical_line("MED-001", 10, rejected=5))
        material_id = self.medical("MED-001")['idMateriel']

        def take_out(number, quantity):
            return self.accountant.post(f"{BASE_URL}/sorties/enregistrer/", {
                "numero_sortie": number, "date_sortie": timezone.now().isoformat(),
                "motif_sortie": "UTILISATION_SERVICE", "idPersonnel": ACCOUNTANT_ID,
                "lignes": [{"id_materiel": material_id, "quantite": quantity}],
            }, format='json').status_code

        self.assertEqual(take_out("SRT-1", 11), status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.medical("MED-001")['quantite_stock'], 10)
        self.assertEqual(take_out("SRT-2", 10), status.HTTP_201_CREATED)
        self.assertEqual(self.medical("MED-001")['quantite_stock'], 0)


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentDeliveriesTest(TransactionTestCase):
    """Verrous de la réception : ne s'exécute que sur PostgreSQL (SQLite n'a pas ces verrous)."""

    WORKERS = 8
    ROUNDS = 5

    def setUp(self):
        self.addCleanup(set_tenant_context, None)

    def test_simultaneous_deliveries_keep_the_stock_exact(self):
        client = gateway_client(ACCOUNTANT_ID, "ComptableMatiere")
        first = client.post(f"{BASE_URL}/livraisons/enregistrer/", delivery_payload(
            "BL-0", new_medical_line("MED-001", 1), new_medical_line("MED-002", 1)), format='json')
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.content)
        material_ids = [item['idMateriel'] for item in client.get(f"{BASE_URL}/materiels-medicaux/").json()]

        barrier = threading.Barrier(self.WORKERS)
        status_codes = []

        def register(worker):
            worker_client = gateway_client(ACCOUNTANT_ID, "ComptableMatiere")
            # Ordre des articles inversé une fois sur deux : sans ordre fixe des verrous, interblocage.
            ordered_ids = material_ids if worker % 2 else material_ids[::-1]
            try:
                for round_number in range(self.ROUNDS):
                    barrier.wait(timeout=30)
                    status_codes.append(worker_client.post(
                        f"{BASE_URL}/livraisons/enregistrer/",
                        delivery_payload(f"BL-{worker}-{round_number}",
                                         *(existing_line(pk, 3, rejected=1) for pk in ordered_ids)),
                        format='json').status_code)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=register, args=(worker,)) for worker in range(self.WORKERS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        total = self.WORKERS * self.ROUNDS
        self.assertEqual(status_codes, [status.HTTP_201_CREATED] * total)
        stocks = [item['quantite_stock'] for item in client.get(f"{BASE_URL}/materiels-medicaux/").json()]
        self.assertEqual(stocks, [1 + 3 * total] * 2)
