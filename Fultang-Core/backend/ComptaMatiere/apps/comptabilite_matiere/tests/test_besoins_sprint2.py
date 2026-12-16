"""Tests du Sprint 2 : circuit des besoins, historique, catalogue, évaluation.

Les tests tournent dans le contexte d'établissement posé par TenantAwareTestRunner.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import Besoin, HistoriqueStatutBesoin, LigneBesoin, LigneSortie, Materiel, Sortie

BASE = "/api/compta_matiere/besoins/"
LIGNES = "/api/compta_matiere/lignes-besoin/"
EMETTEUR = "33333333-3333-3333-3333-333333333333"


class CircuitBesoinTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=User.objects.create_user(username='dir', password='x'))
        self.besoin = Besoin.objects.create(motif="Stock de compresses épuisé", idPersonnel_emetteur=EMETTEUR)

    def changer(self, statut, commentaire=''):
        return self.client.post(f"{BASE}{self.besoin.pk}/changer-statut/",
                                {"statut": statut, "commentaire": commentaire}, format='json')

    def statut(self):
        self.besoin.refresh_from_db()
        return self.besoin.statut

    def test_code_unique_genere_a_la_creation(self):
        autre = Besoin.objects.create(motif="Autre", idPersonnel_emetteur=EMETTEUR)
        self.assertTrue(self.besoin.code_besoin.startswith(f"BES-{self.besoin.pk}-"))
        self.assertNotEqual(self.besoin.code_besoin, autre.code_besoin)

    def test_circuit_complet_et_historique(self):
        self.assertEqual(self.changer("APPROUVE").status_code, status.HTTP_200_OK)
        r = self.changer("TRAITE")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(self.statut(), "TRAITE")
        etapes = list(HistoriqueStatutBesoin.objects.filter(id_besoin=self.besoin)
                      .values_list('ancien_statut', 'nouveau_statut'))
        self.assertEqual(etapes, [("NON_TRAITE", "APPROUVE"), ("APPROUVE", "TRAITE")])
        self.assertEqual(len(r.data['historique']), 2)
        self.assertEqual(r.data['transitions_possibles'], [])

    def test_un_besoin_traite_ne_peut_plus_etre_rejete(self):
        """Cause des « rejets aléatoires » : un PATCH libre pouvait rejeter un besoin déjà servi."""
        self.changer("APPROUVE")
        self.changer("TRAITE")
        r = self.client.patch(f"{BASE}{self.besoin.pk}/", {"statut": "REJETE"}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.statut(), "TRAITE")

    def test_un_besoin_rejete_reste_rejete(self):
        self.changer("REJETE", "Hors budget")
        r = self.client.patch(f"{BASE}{self.besoin.pk}/", {"statut": "APPROUVE"}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.statut(), "REJETE")

    def test_on_ne_saute_pas_l_approbation(self):
        r = self.changer("TRAITE")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.statut(), "NON_TRAITE")

    def test_redemander_le_meme_statut_ne_change_rien(self):
        """L'écran du Directeur renvoie APPROUVE quand la demande d'achat est approuvée."""
        self.changer("APPROUVE")
        r = self.client.patch(f"{BASE}{self.besoin.pk}/", {"statut": "APPROUVE"}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(HistoriqueStatutBesoin.objects.filter(id_besoin=self.besoin).count(), 1)

    def test_rejet_sans_motif_refuse(self):
        r = self.changer("REJETE")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.statut(), "NON_TRAITE")

    def test_rejet_garde_son_motif(self):
        self.changer("REJETE", "Hors budget du trimestre")
        self.besoin.refresh_from_db()
        self.assertEqual(self.besoin.commentaire_directeur, "Hors budget du trimestre")
        self.assertIsNotNone(self.besoin.date_traitement_directeur)
        self.assertEqual(HistoriqueStatutBesoin.objects.get(id_besoin=self.besoin).commentaire,
                         "Hors budget du trimestre")

    def test_ancien_patch_de_l_ecran_toujours_accepte(self):
        """Le PATCH des écrans actuels (statut + commentaire) passe par la machine à états."""
        r = self.client.patch(f"{BASE}{self.besoin.pk}/",
                              {"statut": "REJETE", "commentaire_directeur": "Rejeté par le directeur"},
                              format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(self.statut(), "REJETE")
        self.assertEqual(HistoriqueStatutBesoin.objects.filter(id_besoin=self.besoin).count(), 1)

    def test_route_modifier_statut_respecte_le_circuit(self):
        self.besoin.commentaire_directeur = "Vu"
        self.besoin.save()
        r = self.client.patch(f"{BASE}{self.besoin.pk}/modifier_statut/", {"statut": "TRAITE"}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.statut(), "NON_TRAITE")

    @override_settings(BESOIN_CONTROLE_ROLES=True)
    def test_controle_des_roles_quand_le_drapeau_est_actif(self):
        # L'utilisateur de test n'a aucun rôle : refusé.
        r = self.changer("APPROUVE")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.statut(), "NON_TRAITE")


class CatalogueEtEvaluationTest(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=User.objects.create_user(username='cm', password='x'))
        self.compresses = Materiel.objects.create(
            code_materiel="MED-COMP", nom_Materiel="Compresses stériles",
            prix_achat_unitaire=Decimal("500.00"), quantite_stock=30,
        )
        self.besoin = Besoin.objects.create(motif="Bloc opératoire", idPersonnel_emetteur=EMETTEUR)

    def ajouter_ligne(self, **donnees):
        corps = {"id_besoin": self.besoin.pk, "quantite_demandee": 50, "priorite": "NORMAL"}
        corps.update(donnees)
        return self.client.post(LIGNES, corps, format='json')

    def test_ligne_du_catalogue_prend_nom_et_prix_du_catalogue(self):
        r = self.ajouter_ligne(id_materiel=self.compresses.pk, materiel_nom="nom saisi à la main")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        ligne = LigneBesoin.objects.get()
        self.assertEqual(ligne.materiel_nom, "Compresses stériles")
        self.assertEqual(ligne.prix_unitaire_estime, Decimal("500.00"))

    def test_montant_estime_calcule_depuis_le_catalogue(self):
        self.ajouter_ligne(id_materiel=self.compresses.pk)
        r = self.client.get(f"{BASE}{self.besoin.pk}/")
        self.assertEqual(r.data['montant_estime'], "25000.00")
        self.assertTrue(r.data['montant_estime_complet'])

    def test_ligne_libre_ne_compte_pas_dans_le_montant(self):
        self.ajouter_ligne(id_materiel=self.compresses.pk)
        self.ajouter_ligne(materiel_nom="G1-TEST Tensiomètre", quantite_demandee=2)
        r = self.client.get(f"{BASE}{self.besoin.pk}/")
        self.assertEqual(r.data['montant_estime'], "25000.00")
        self.assertFalse(r.data['montant_estime_complet'])

    def test_formulaire_envoie_id_materiel_vide_pour_un_article_libre(self):
        """Le formulaire envoie id_materiel: null quand l'article n'a pas été choisi dans la liste."""
        r = self.ajouter_ligne(id_materiel=None, materiel_nom="G1-TEST Tensiomètre", quantite_demandee=2)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        ligne = LigneBesoin.objects.get()
        self.assertIsNone(ligne.id_materiel)
        self.assertEqual(ligne.materiel_nom, "G1-TEST Tensiomètre")

    @override_settings(BESOIN_CATALOGUE_OBLIGATOIRE=True)
    def test_catalogue_obligatoire_quand_le_drapeau_est_actif(self):
        r = self.ajouter_ligne(materiel_nom="G1-TEST Tensiomètre")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(LigneBesoin.objects.count(), 0)

    def test_articles_figes_apres_examen(self):
        self.besoin.statut = "APPROUVE"
        self.besoin.save()
        r = self.ajouter_ligne(id_materiel=self.compresses.pk)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_evaluation_sur_le_stock_reel(self):
        self.ajouter_ligne(id_materiel=self.compresses.pk)
        sortie = Sortie.objects.create(numero_sortie="S-EVA", date_sortie=timezone.now() - timedelta(days=10),
                                       motif_sortie="UTILISATION_SERVICE", idPersonnel=EMETTEUR)
        LigneSortie.objects.create(id_sortie=sortie, id_materiel=self.compresses, code_materiel="MED-COMP",
                                   nom_materiel="Compresses stériles", type_materiel="MEDICAL", quantite=9)
        # Stock : 30 - 9 = 21 ; consommation 9 / 90 j = 0,10 par jour.
        r = self.client.get(f"{BASE}{self.besoin.pk}/evaluation/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        ligne = r.data['lignes'][0]
        self.assertEqual(ligne['stock_actuel'], 21)
        self.assertEqual(ligne['consommation_par_jour'], "0.10")
        self.assertEqual(ligne['jours_avant_rupture'], 210)
        self.assertEqual(ligne['quantite_servie_depuis_stock'], 21)
        self.assertEqual(ligne['quantite_a_commander'], 29)
        self.assertEqual(ligne['montant_a_commander'], "14500.00")
        self.assertEqual(r.data['proposition'], "COMMANDER")

    def test_evaluation_ne_devine_pas_un_article_hors_catalogue(self):
        """EVA-2 : « G1-TEST Compresses stériles » ne doit pas être pris pour « Compresses stériles »."""
        self.ajouter_ligne(materiel_nom="G1-TEST Compresses stériles")
        r = self.client.get(f"{BASE}{self.besoin.pk}/evaluation/")
        self.assertFalse(r.data['lignes'][0]['au_catalogue'])
        self.assertNotIn('stock_actuel', r.data['lignes'][0])
        self.assertEqual(r.data['proposition'], "A_PRECISER")
