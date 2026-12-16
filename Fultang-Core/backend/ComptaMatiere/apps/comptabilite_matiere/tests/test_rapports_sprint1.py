"""Tests des rapports (CM-S1-03 : RAP-1, CM-R9).

Ce que le serveur doit garantir pour le Sprint 1 :
- un rapport envoyé est enregistré en base : on le relit après coup (F5) ;
- un objet de 100 caractères est accepté en entier (RAP-1 : l'écran le coupait à 10) ;
- « envoyés » et « reçus » sont deux listes distinctes ;
- le destinataire (par exemple le responsable RH) retrouve le rapport dans ses reçus
  et peut le marquer comme lu.
"""
from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import Rapport

BASE = "/api/compta_matiere/rapports/"
COMPTABLE = "11111111-1111-1111-1111-111111111111"
RH = "22222222-2222-2222-2222-222222222222"


class RapportsSprint1Test(APITestCase):
    def setUp(self):
        self.client.force_authenticate(user=User.objects.create_user(username='cm', password='x'))

    def envoyer(self, objet="Stock de novembre", expediteur=COMPTABLE, destinataire=RH):
        return self.client.post(BASE, {
            "objet": objet,
            "corps": "Point sur le stock.",
            "id_expediteur": expediteur,
            "id_destinataire": destinataire,
            "nom_expediteur": "Comptable matière",
            "nom_destinataire": "Responsable RH",
        }, format='json')

    def test_rapport_persiste_et_se_relit(self):
        r = self.envoyer()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Rapport.objects.count(), 1)
        relu = self.client.get(f"{BASE}sent/", {"user_id": COMPTABLE})
        self.assertEqual(relu.status_code, status.HTTP_200_OK)
        self.assertEqual([x['objet'] for x in relu.data], ["Stock de novembre"])

    def test_objet_de_100_caracteres_accepte_en_entier(self):
        objet = "R" * 100
        r = self.envoyer(objet=objet)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Rapport.objects.get().objet, objet)

    def test_envoyes_et_recus_sont_distincts(self):
        self.envoyer(objet="Du comptable au RH")
        self.envoyer(objet="Du RH au comptable", expediteur=RH, destinataire=COMPTABLE)

        envoyes = self.client.get(f"{BASE}sent/", {"user_id": COMPTABLE}).data
        recus = self.client.get(f"{BASE}received/", {"user_id": COMPTABLE}).data
        self.assertEqual([x['objet'] for x in envoyes], ["Du comptable au RH"])
        self.assertEqual([x['objet'] for x in recus], ["Du RH au comptable"])

    def test_le_rh_recoit_et_marque_comme_lu(self):
        rapport_id = self.envoyer().data.get('id') or Rapport.objects.get().id
        recus = self.client.get(f"{BASE}received/unread/", {"user_id": RH}).data
        self.assertEqual(len(recus), 1)

        r = self.client.post(f"{BASE}{rapport_id}/mark-read/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f"{BASE}received/unread/", {"user_id": RH}).data, [])
        self.assertTrue(Rapport.objects.get().est_lu)

    def test_listes_sans_utilisateur_refusees(self):
        self.assertEqual(self.client.get(f"{BASE}sent/").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get(f"{BASE}received/").status_code, status.HTTP_400_BAD_REQUEST)
