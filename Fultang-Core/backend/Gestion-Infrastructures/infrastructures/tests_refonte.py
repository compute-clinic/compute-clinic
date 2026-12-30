"""Refonte du Sprint 2 : bâtiment validé par le directeur, étages uniques, numéro de salle calculé, lits réels."""
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Batiment, Etage, EtatLit, Lit, Salle, TypeBatiment, TypeSalle
from .tests import ADMIN_TEST, ETABLISSEMENT_TEST, DansUnEtablissementMixin

DIRECTEUR = "2f9d3c4e-1b2a-4c3d-8e9f-0a1b2c3d4e5f"


class BaseRefonte(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.type_bat = TypeBatiment.objects.create(nom="PAVILLON")
        self.type_salle = TypeSalle.objects.create(nom="HOSPITALISATION")

    def en_tant_que(self, role, user_id=ADMIN_TEST):
        self.client.credentials(HTTP_X_USER_ID=user_id, HTTP_X_USER_ROLES=role, HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)

    def demander_batiment(self, **extra):
        donnees = {'nom': 'Pavillon Mère-Enfant', 'type': self.type_bat.id, 'nb_etages': 3,
                   'date_construction': '2024-05-01'}
        donnees.update(extra)
        return self.client.post('/api/batiments/', donnees, format='json')

    def batiment_valide(self):
        batiment = Batiment.objects.create(nom='Bloc B', code='B', type=self.type_bat, nb_etages=4,
                                           date_construction='2010-01-01', statut='VALIDE')
        for numero in range(4):
            Etage.objects.create(batiment=batiment, numero=numero)
        return batiment

    def creer_salle(self, etage, **extra):
        donnees = {'type': self.type_salle.id, 'etage': etage.id, 'nb_places_total': 4, 'service': 6}
        donnees.update(extra)
        return self.client.post('/api/salles/', donnees, format='json')


@override_settings(INFRA_PERMISSIONS_ENFORCED=True)
class CircuitDuBatimentTests(BaseRefonte):
    def test_l_administrateur_demande_le_directeur_valide(self):
        reponse = self.demander_batiment()
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)
        self.assertEqual((reponse.data['statut'], reponse.data['code']), ('DEMANDE', 'A'))
        self.assertEqual(reponse.data['demande_par_id'], ADMIN_TEST)
        batiment_id = reponse.data['id']
        # L'administrateur ne valide pas sa propre demande.
        self.assertEqual(self.client.post(f'/api/batiments/{batiment_id}/valider/').status_code, 403)
        self.en_tant_que('Directeur', DIRECTEUR)
        reponse = self.client.post(f'/api/batiments/{batiment_id}/valider/')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.assertEqual(reponse.data['statut'], 'VALIDE')
        self.assertEqual(reponse.data['decide_par_id'], DIRECTEUR)
        noms = list(Etage.objects.filter(batiment_id=batiment_id).order_by('numero').values_list('nom', flat=True))
        self.assertEqual(noms, ['Rez-de-chaussée', '1er étage', '2e étage'])

    def test_pas_d_etage_ni_de_salle_dans_un_batiment_non_valide(self):
        batiment_id = self.demander_batiment().data['id']
        reponse = self.client.post('/api/etages/', {'batiment': batiment_id, 'numero': 0}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("n'est pas validé", str(reponse.data))

    def test_rejet_avec_motif_puis_correction(self):
        batiment_id = self.demander_batiment().data['id']
        self.en_tant_que('Directeur', DIRECTEUR)
        self.assertEqual(self.client.post(f'/api/batiments/{batiment_id}/rejeter/').status_code, 400)
        reponse = self.client.post(f'/api/batiments/{batiment_id}/rejeter/', {'motif': 'Plan manquant'}, format='json')
        self.assertEqual(reponse.data['statut'], 'REJETE')
        self.en_tant_que('Admin')
        reponse = self.client.patch(f'/api/batiments/{batiment_id}/', {'nb_etages': 2}, format='json')
        self.assertEqual(reponse.data['statut'], 'DEMANDE')
        self.assertEqual(reponse.data['motif_rejet'], '')

    def test_code_unique(self):
        self.demander_batiment(code='a')
        reponse = self.demander_batiment(nom='Autre', code='A')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)

    def test_hors_service_refuse_si_lit_occupe(self):
        batiment = self.batiment_valide()
        salle_id = self.creer_salle(batiment.etages.get(numero=1)).data['id']
        self.en_tant_que('Infirmiere')
        self.client.post('/api/lits/occuper/', {'salle': salle_id, 'numero': 1, 'hospitalisation_id': 'h1'},
                         format='json')
        self.en_tant_que('Directeur', DIRECTEUR)
        self.assertEqual(self.client.post(f'/api/batiments/{batiment.id}/hors-service/').status_code, 400)
        self.en_tant_que('Infirmiere')
        self.client.post('/api/lits/liberer/', {'hospitalisation_id': 'h1'}, format='json')
        self.en_tant_que('Directeur', DIRECTEUR)
        reponse = self.client.post(f'/api/batiments/{batiment.id}/hors-service/')
        self.assertEqual(reponse.data['statut'], 'HORS_SERVICE')
        self.assertEqual(Salle.objects.get(pk=salle_id).statut, 'HORS_SERVICE')


@override_settings(INFRA_PERMISSIONS_ENFORCED=True)
class EtagesEtNumerosTests(BaseRefonte):
    def test_deux_etages_de_meme_numero_refuses(self):
        batiment = self.batiment_valide()
        reponse = self.client.post('/api/etages/', {'batiment': batiment.id, 'numero': 2}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('déjà un 2e étage', str(reponse.data))

    def test_pas_d_etage_au_dela_des_niveaux(self):
        batiment = self.batiment_valide()
        reponse = self.client.post('/api/etages/', {'batiment': batiment.id, 'numero': 4}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('4 niveau(x)', str(reponse.data))

    def test_seul_le_directeur_change_les_niveaux_d_un_batiment_valide(self):
        batiment = self.batiment_valide()
        self.assertEqual(self.client.patch(f'/api/batiments/{batiment.id}/', {'nb_etages': 5}, format='json').status_code, 400)
        self.en_tant_que('Directeur', DIRECTEUR)
        reponse = self.client.patch(f'/api/batiments/{batiment.id}/', {'nb_etages': 5}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.assertTrue(Etage.objects.filter(batiment=batiment, numero=4, nom='4e étage').exists())
        self.creer_salle(batiment.etages.get(numero=4))
        self.assertEqual(self.client.patch(f'/api/batiments/{batiment.id}/', {'nb_etages': 4}, format='json').status_code, 400)
        reponse = self.client.patch(f'/api/batiments/{batiment.id}/', {'nb_etages': 5}, format='json')
        self.assertEqual(reponse.status_code, 200)

    def test_numero_de_salle_deduit_de_l_etage(self):
        etage = self.batiment_valide().etages.get(numero=3)
        premiere = self.creer_salle(etage, numero='999').data
        seconde = self.creer_salle(etage).data
        self.assertEqual((premiere['numero'], seconde['numero']), ('301', '302'))
        self.assertEqual((premiere['code'], premiere['nom']), ('B-301', 'Salle 301'))
        self.assertEqual(premiere['etage_nom'], '3e étage')

    def test_salle_sans_etage_refusee(self):
        reponse = self.client.post('/api/salles/', {'type': self.type_salle.id, 'nb_places_total': 2}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('etage', reponse.data)

    def test_liste_des_salles_ordonnee(self):
        batiment = self.batiment_valide()
        self.creer_salle(batiment.etages.get(numero=2))
        self.creer_salle(batiment.etages.get(numero=0))
        self.creer_salle(batiment.etages.get(numero=1))
        codes = [s['code'] for s in self.client.get('/api/salles/').data]
        self.assertEqual(codes, ['B-001', 'B-101', 'B-201'])

    def test_etage_avec_salles_non_supprimable(self):
        etage = self.batiment_valide().etages.get(numero=1)
        self.creer_salle(etage)
        self.assertEqual(self.client.delete(f'/api/etages/{etage.id}/').status_code, 400)


@override_settings(INFRA_PERMISSIONS_ENFORCED=True)
class LitsTests(BaseRefonte):
    def setUp(self):
        super().setUp()
        self.etage = self.batiment_valide().etages.get(numero=1)
        self.salle = self.creer_salle(self.etage, nb_places_total=3).data

    def occuper(self, numero=1, hospitalisation='hosp-1', role='Infirmiere'):
        self.en_tant_que(role)
        return self.client.post('/api/lits/occuper/', {'salle': self.salle['id'], 'numero': numero,
                                                       'hospitalisation_id': hospitalisation,
                                                       'patient_id': 'pat-1'}, format='json')

    def test_une_salle_cree_ses_lits(self):
        self.assertEqual([lit['numero'] for lit in self.salle['lits']], [1, 2, 3])
        self.assertEqual(self.salle['nb_lits_libres'], 3)

    def test_occuper_puis_refuser_le_meme_lit(self):
        self.assertEqual(self.occuper().status_code, 200)
        reponse = self.occuper(hospitalisation='hosp-2')
        self.assertEqual(reponse.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(reponse.data['code'], 'LIT_OCCUPE')
        self.assertEqual(Salle.objects.get(pk=self.salle['id']).nb_places_disponibles, 2)

    def test_rejouer_la_meme_affectation_ne_change_rien(self):
        self.occuper()
        self.assertEqual(self.occuper().status_code, 200)

    def test_changer_de_lit_libere_l_ancien(self):
        self.occuper(1)
        self.occuper(2)
        etats = dict(Lit.objects.filter(salle_id=self.salle['id']).values_list('numero', 'etat'))
        self.assertEqual(etats, {1: 'NETTOYAGE', 2: 'OCCUPE', 3: 'LIBRE'})

    def test_sortie_nettoyage_puis_libre(self):
        self.occuper()
        reponse = self.client.post('/api/lits/liberer/', {'hospitalisation_id': 'hosp-1'}, format='json')
        [lit] = reponse.data['liberes']
        self.assertEqual(lit['etat'], 'NETTOYAGE')
        self.assertEqual(self.client.post(f"/api/lits/{lit['id']}/pret/").data['etat'], 'LIBRE')

    def test_salle_pleine_passe_occupee_puis_revient(self):
        for numero in (1, 2, 3):
            self.occuper(numero, hospitalisation=f'h{numero}')
        self.assertEqual(Salle.objects.get(pk=self.salle['id']).statut, 'OCCUPEE')
        self.client.post('/api/lits/liberer/', {'hospitalisation_id': 'h2', 'apres_nettoyage': False}, format='json')
        self.assertEqual(Salle.objects.get(pk=self.salle['id']).statut, 'DISPONIBLE')

    def test_lits_libres_d_un_service(self):
        self.occuper()
        self.en_tant_que('Infirmiere')
        lits = self.client.get('/api/lits/?service=6&etat=LIBRE').data
        self.assertEqual([lit['numero'] for lit in lits], [2, 3])
        self.assertEqual(lits[0]['salle_code'], 'B-101')

    def test_un_caissier_n_affecte_pas_de_lit(self):
        self.assertEqual(self.occuper(role='Caissier').status_code, 403)

    def test_reduire_les_lits_jamais_sous_un_lit_occupe(self):
        self.occuper(3)
        self.en_tant_que('Admin')
        reponse = self.client.patch(f"/api/salles/{self.salle['id']}/", {'nb_lits': 2}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        reponse = self.client.patch(f"/api/salles/{self.salle['id']}/", {'nb_places_total': 5, 'nb_lits': 5},
                                    format='json')
        self.assertEqual(len(reponse.data['lits']), 5)

    def test_salle_supprimable_sauf_lit_occupe(self):
        self.occuper()
        self.en_tant_que('Admin')
        self.assertEqual(self.client.delete(f"/api/salles/{self.salle['id']}/").status_code, 400)
        self.client.post('/api/lits/liberer/', {'hospitalisation_id': 'hosp-1'}, format='json')
        self.assertEqual(self.client.delete(f"/api/salles/{self.salle['id']}/").status_code, 204)
        self.assertFalse(Lit.objects.exists())

    def test_lit_hors_service_par_la_direction(self):
        lit = Lit.objects.get(salle_id=self.salle['id'], numero=2)
        self.en_tant_que('Infirmiere')
        self.assertEqual(self.client.post(f'/api/lits/{lit.id}/hors-service/').status_code, 403)
        self.en_tant_que('Admin')
        self.assertEqual(self.client.post(f'/api/lits/{lit.id}/hors-service/').data['etat'], 'HORS_SERVICE')
        self.assertEqual(self.occuper(2).status_code, 409)

    def test_arborescence_compte_les_lits(self):
        self.occuper()
        totaux = self.client.get('/api/arborescence/').data['totaux']
        self.assertEqual((totaux['lits'], totaux['lits_occupes'], totaux['lits_libres']), (3, 1, 2))


@override_settings(INFRA_PERMISSIONS_ENFORCED=True)
class PlacesOuLitsTests(BaseRefonte):
    """Le type de salle dit ce qu'elle accueille : lits, places ou ni l'un ni l'autre."""

    def setUp(self):
        super().setUp()
        self.etage = self.batiment_valide().etages.get(numero=1)
        self.attente, _ = TypeSalle.objects.get_or_create(nom="Salle d'attente")
        self.magasin, _ = TypeSalle.objects.get_or_create(nom="Magasin")

    def test_types_classes_par_nom(self):
        self.assertEqual((self.type_salle.accueil, self.attente.accueil, self.magasin.accueil),
                         ('LITS', 'PLACES', 'AUCUN'))

    def test_chambre_capacite_egale_aux_lits(self):
        salle = self.creer_salle(self.etage, nb_places_total=4, nb_lits=3).data
        self.assertEqual((salle['nb_places_total'], salle['nb_lits'], salle['nb_lits_libres']), (3, 3, 3))
        totaux = self.client.get('/api/arborescence/').data['totaux']
        self.assertEqual((totaux['lits'], totaux['lits_libres']), (3, 3))

    def test_salle_d_attente_a_des_places_sans_lits(self):
        salle = self.creer_salle(self.etage, type=self.attente.id, nb_places_total=12).data
        self.assertEqual((salle['nb_places_total'], salle['nb_lits'], salle['lits']), (12, 0, []))
        self.assertEqual(self.creer_salle(self.etage, type=self.attente.id, nb_places_total=None).status_code, 400)

    def test_magasin_capacite_libre(self):
        salle = self.creer_salle(self.etage, type=self.magasin.id, nb_places_total=40, unite_capacite='m²').data
        self.assertEqual((salle['nb_places_total'], salle['unite_capacite'], salle['nb_lits']), (40, 'm²', 0))

    def test_chambre_devenue_salle_d_attente_perd_ses_lits(self):
        salle = self.creer_salle(self.etage, nb_places_total=2).data
        reponse = self.client.patch(f"/api/salles/{salle['id']}/", {'type': self.attente.id, 'nb_places_total': 6},
                                    format='json')
        self.assertEqual(reponse.status_code, 200, reponse.data)
        self.assertEqual(reponse.data['lits'], [])

    def test_statuts_de_la_chambre(self):
        salle = self.creer_salle(self.etage, nb_places_total=2).data
        url = f"/api/salles/{salle['id']}/"
        self.assertEqual(self.client.patch(url, {'statut': 'OCCUPEE'}, format='json').status_code, 400)
        self.en_tant_que('Infirmiere')
        self.client.post('/api/lits/occuper/', {'salle': salle['id'], 'numero': 1, 'hospitalisation_id': 'h1'}, format='json')
        self.en_tant_que('Admin')
        self.assertEqual(self.client.patch(url, {'statut': 'EN_MAINTENANCE'}, format='json').status_code, 400)
        self.en_tant_que('Infirmiere')
        self.client.post('/api/lits/liberer/', {'hospitalisation_id': 'h1', 'apres_nettoyage': False}, format='json')
        self.en_tant_que('Admin')
        self.assertEqual(self.client.patch(url, {'statut': 'RESERVEE'}, format='json').status_code, 200)
        self.en_tant_que('Infirmiere')
        reponse = self.client.post('/api/lits/occuper/', {'salle': salle['id'], 'numero': 1, 'hospitalisation_id': 'h2'},
                                   format='json')
        self.assertEqual(reponse.status_code, 409)
        self.en_tant_que('Admin')
        self.assertEqual(self.client.patch(url, {'statut': 'DISPONIBLE'}, format='json').data['statut'], 'DISPONIBLE')
