"""Recette du Sprint 4 (CM-S4-05) : du catalogue à l'inventaire approuvé, par les seules routes de l'API."""
from io import StringIO

from django.core.management import call_command
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import ArchiveInventaire, Materiel, Rapport
from .test_inventory_approval import make_user

BASE_URL = "/api/compta_matiere"


class Sprint4AcceptanceTest(APITestCase):
    def call(self, method, path, data=None, expected=status.HTTP_200_OK):
        response = getattr(self.client, method)(f"{BASE_URL}/{path}", data, format='json')
        self.assertEqual(response.status_code, expected, response.data)
        return response.data

    def login(self, role, user_id):
        self.client.force_authenticate(user=make_user(role, user_id))

    def stocks(self):
        return dict(Materiel.objects.values_list('code_materiel', 'quantite_stock'))

    def save_counts(self, archive_id, **counts):
        lines = self.call('get', f"lignes-archive/?archive={archive_id}")
        self.call('put', "lignes-archive/batch_update/", {"updates": [
            {"id_ligne_archive": line['id_ligne_archive'],
             "quantite_nouveau_stock": counts[line['code_materiel'].replace("-", "_")]}
            for line in lines if line['code_materiel'].replace("-", "_") in counts]})
        return lines

    def test_catalogue_then_physical_inventory(self):
        self.login("ComptableMatiere", "u-1")
        now = timezone.now().isoformat()

        # Catalogue : création, modification, désactivation, sans livraison fictive
        medical = {"categorie": "CONSOMMABLE", "unite_mesure": "BOITE", "prix_achat_unitaire": "100.00",
                   "prix_vente_unitaire": "150.00"}
        self.call('post', "materiels-medicaux/", {
            "code_materiel": "MED-1", "nom_Materiel": "Gants", **medical}, status.HTTP_201_CREATED)
        self.call('post', "materiels-medicaux/", {
            "code_materiel": "MED-2", "nom_Materiel": "Ancien article", **medical}, status.HTTP_201_CREATED)
        self.call('post', "materiels-durables/", {
            "code_materiel": "DUR-1", "nom_Materiel": "Lit", "prix_achat_unitaire": "1000.00",
            "Etat": "BON_ETAT", "localisation": "Maternité"}, status.HTTP_201_CREATED)
        ids = dict(Materiel.objects.values_list('code_materiel', 'pk'))
        self.call('patch', f"materiels-medicaux/{ids['MED-1']}/", {
            "critical_threshold": 5, "prix_achat_unitaire": "200.00"})
        self.assertFalse(self.call('post', f"materiels-medicaux/{ids['MED-2']}/desactiver/")['is_active'])

        # Entrée en stock par une livraison, puis règles d'intégrité du catalogue
        self.call('post', "livraisons/enregistrer/", {
            "bon_livraison_numero": "BL-1", "nom_fournisseur": "F", "contact_fournisseur": "600000000",
            "date_reception": now, "id_personnel_receptionnaire": "u-1",
            "lines": [{"material_id": ids['MED-1'], "quantite_conforme": 50, "quantite_non_conforme": 2},
                      {"material_id": ids['DUR-1'], "quantite_conforme": 4}]}, status.HTTP_201_CREATED)
        self.call('delete', f"materiels-medicaux/{ids['MED-1']}/", expected=status.HTTP_409_CONFLICT)
        self.call('post', f"materiels-medicaux/{ids['MED-1']}/desactiver/", expected=status.HTTP_409_CONFLICT)

        # Ouverture : stock figé des articles actifs, puis une sortie pendant le comptage
        archive_id = self.call(
            'post', "archives-inventaire/demarrer/", {}, status.HTTP_201_CREATED)['id_archive']
        self.call('post', "sorties/enregistrer/", {
            "numero_sortie": "S-1", "date_sortie": now, "motif_sortie": "UTILISATION_SERVICE",
            "idPersonnel": "u-1", "lignes": [{"id_materiel": ids['MED-1'], "quantite": 10}]},
            status.HTTP_201_CREATED)
        lines = self.save_counts(archive_id, MED_1=37)
        self.assertEqual({line['code_materiel']: line['quantite_ancien_stock'] for line in lines},
                         {"MED-1": 50, "DUR-1": 4})

        # Soumission incomplète refusée, puis rejet et approbation par le Directeur
        self.call('post', f"archives-inventaire/{archive_id}/soumettre/", expected=status.HTTP_409_CONFLICT)
        self.save_counts(archive_id, DUR_1=3)
        self.call('post', f"archives-inventaire/{archive_id}/soumettre/")
        self.login("Directeur", "u-2")
        self.call('post', f"archives-inventaire/{archive_id}/rejeter/", {"comment": "Recompter les lits"})
        self.login("ComptableMatiere", "u-1")
        self.save_counts(archive_id, DUR_1=5)
        summary = self.call('post', f"archives-inventaire/{archive_id}/soumettre/")['gap_summary']
        self.assertEqual((summary['surplus_value'], summary['shortage_value']), (1000, 600))
        self.assertEqual(self.stocks(), {"MED-1": 40, "MED-2": 0, "DUR-1": 4})
        self.login("Directeur", "u-2")
        self.call('post', f"archives-inventaire/{archive_id}/approuver/", {})

        # Stock aligné, rapports archivés, recalcul du stock en accord
        self.assertEqual(self.stocks(), {"MED-1": 37, "MED-2": 0, "DUR-1": 5})
        self.assertEqual(Rapport.objects.filter(archive_associee=archive_id).count(), 2)
        self.assertEqual(ArchiveInventaire.objects.get().statut, "CLOTURE")
        call_command('recompute_stock', stdout=StringIO())
        self.assertEqual(self.stocks(), {"MED-1": 37, "MED-2": 0, "DUR-1": 5})
