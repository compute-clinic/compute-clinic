"""Tests de la sortie multi-articles en une seule transaction (CM-S1-02, RG-CM-006).

Les tests tournent dans le contexte d'établissement posé par TenantAwareTestRunner.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import LigneSortie, Materiel, MaterielMedical, Sortie

URL = "/api/compta_matiere/sorties/enregistrer/"


class SortieCompleteTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=User.objects.create_user(username='cm', password='x'))
        self.gants = Materiel.objects.create(
            code_materiel="DUR-001", nom_Materiel="Gants de travail",
            prix_achat_unitaire=Decimal("500.00"), quantite_stock=10,
        )
        self.seringues = Materiel.objects.create(
            code_materiel="MED-001", nom_Materiel="Seringues",
            prix_achat_unitaire=Decimal("100.00"), quantite_stock=50,
        )
        self.compteur = 0

    def corps(self, lignes, **en_tete):
        self.compteur += 1
        donnees = {
            "numero_sortie": f"SRT-TEST-{self.compteur}",
            "date_sortie": timezone.now().isoformat(),
            "motif_sortie": "UTILISATION_SERVICE",
            "idPersonnel": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
            "service_responsable": "Chirurgie",
            "lignes": lignes,
        }
        donnees.update(en_tete)
        return donnees

    def stock(self, materiel):
        materiel.refresh_from_db()
        return materiel.quantite_stock

    def test_sortie_de_deux_articles_reussit_et_decremente(self):
        r = self.client.post(URL, self.corps([
            {"id_materiel": self.gants.pk, "quantite": 3},
            {"id_materiel": self.seringues.pk, "quantite": 20},
        ]), format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(len(r.data['lignes']), 2)
        self.assertEqual(self.stock(self.gants), 7)
        self.assertEqual(self.stock(self.seringues), 30)
        self.assertEqual(LigneSortie.objects.filter(id_sortie=r.data['idSortie']).count(), 2)

    def test_stock_decremente_une_seule_fois(self):
        """Avant, l'écran réécrivait le stock après LigneSortie.save : ici, une seule baisse."""
        self.client.post(URL, self.corps([{"id_materiel": self.gants.pk, "quantite": 4}]), format='json')
        self.assertEqual(self.stock(self.gants), 6)

    def test_stock_insuffisant_sur_un_article_n_enregistre_rien(self):
        r = self.client.post(URL, self.corps([
            {"id_materiel": self.seringues.pk, "quantite": 5},
            {"id_materiel": self.gants.pk, "quantite": 11},
        ]), format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Gants de travail", str(r.data['lignes']))
        self.assertEqual(Sortie.objects.count(), 0)
        self.assertEqual(LigneSortie.objects.count(), 0)
        self.assertEqual(self.stock(self.seringues), 50)
        self.assertEqual(self.stock(self.gants), 10)

    def test_deux_lignes_du_meme_article_comptent_ensemble(self):
        r = self.client.post(URL, self.corps([
            {"id_materiel": self.gants.pk, "quantite": 6},
            {"id_materiel": self.gants.pk, "quantite": 6},
        ]), format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.stock(self.gants), 10)

        r = self.client.post(URL, self.corps([
            {"id_materiel": self.gants.pk, "quantite": 6},
            {"id_materiel": self.gants.pk, "quantite": 4},
        ]), format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(self.stock(self.gants), 0)

    def test_article_inconnu_n_enregistre_rien(self):
        r = self.client.post(URL, self.corps([
            {"id_materiel": self.gants.pk, "quantite": 1},
            {"id_materiel": 999999, "quantite": 1},
        ]), format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Sortie.objects.count(), 0)
        self.assertEqual(self.stock(self.gants), 10)

    def test_sortie_sans_article_refusee(self):
        r = self.client.post(URL, self.corps([]), format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Sortie.objects.count(), 0)

    def test_numero_deja_utilise_refuse(self):
        corps = self.corps([{"id_materiel": self.gants.pk, "quantite": 1}])
        self.assertEqual(self.client.post(URL, corps, format='json').status_code, status.HTTP_201_CREATED)
        r = self.client.post(URL, corps, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.stock(self.gants), 9)

    def test_prix_et_libelles_lus_dans_le_catalogue(self):
        medicament = MaterielMedical.objects.create(
            code_materiel="MED-PARA", nom_Materiel="Paracétamol 500 mg",
            prix_achat_unitaire=Decimal("50.00"), prix_vente_unitaire=Decimal("75.00"),
            quantite_stock=100,
        )
        r = self.client.post(URL, self.corps([
            {"id_materiel": medicament.pk, "quantite": 2},
            {"id_materiel": self.gants.pk, "quantite": 1},
        ], motif_sortie="VENTE"), format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        ligne_med = LigneSortie.objects.get(id_materiel=medicament.pk)
        self.assertEqual(ligne_med.type_materiel, "MEDICAL")
        self.assertEqual(ligne_med.prix_unitaire, Decimal("75.00"))
        self.assertEqual(ligne_med.nom_materiel, "Paracétamol 500 mg")
        ligne_dur = LigneSortie.objects.get(id_materiel=self.gants.pk)
        self.assertEqual(ligne_dur.type_materiel, "DURABLE")
        self.assertIsNone(ligne_dur.prix_unitaire)
        self.assertEqual(Sortie.objects.get(pk=r.data['idSortie']).montant_total, Decimal("150.00"))
