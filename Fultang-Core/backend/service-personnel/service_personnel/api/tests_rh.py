"""Gestion RH du Sprint 2 : chef de service nommé par le directeur, contrats, congés, planning, paie."""
import datetime
import uuid
from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Conge, Contrat, FichePaie, Infirmiere, Medecin, Prime, Service, StatutConge
from .tenant_routing.context import set_tenant_context
from .tests import _creer_agent

TENANT = uuid.uuid4()


class BaseRh(APITestCase):
    def setUp(self):
        for cible, valeur in (('api.tenant_routing.router.ensure_connection_alias', 'default'),
                              ('api.permissions.functional_service_cache.get', True)):
            patcher = patch(cible, return_value=valeur)
            patcher.start()
            self.addCleanup(patcher.stop)
        set_tenant_context(TENANT)
        self.addCleanup(lambda: set_tenant_context(None))
        self.service = Service.objects.create(nom_service='Chirurgie', code_analytique='CHIR')
        self.autre_service = Service.objects.create(nom_service='Maternité', code_analytique='MAT')
        self.medecin = _creer_agent(Medecin, 'chir@example.test', TENANT, specialite='Chirurgie',
                                    service=self.service)
        self.infirmiere = _creer_agent(Infirmiere, 'ide@example.test', TENANT, grade='IDE',
                                       service=self.service)

    def en_tant_que(self, role, user_id=None):
        self.client.credentials(HTTP_X_USER_ID=str(user_id or uuid.uuid4()), HTTP_X_USER_ROLES=role,
                                HTTP_X_TENANT_ID=str(TENANT))


@override_settings(RH_PERMISSIONS_ENFORCED=True)
class NominationChefTests(BaseRh):
    def url(self, service=None):
        return f'/api/services/{(service or self.service).id_service}/nommer-chef/'

    def test_le_directeur_nomme_un_agent_du_service(self):
        self.en_tant_que('Directeur')
        reponse = self.client.post(self.url(), {'personnel_id': str(self.medecin.id_personnel)}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.service.refresh_from_db()
        self.assertEqual(self.service.chef_service_id, self.medecin.id_personnel)
        self.assertIsNotNone(self.service.date_nomination_chef)
        self.assertEqual(reponse.data['chef_service_details']['nom'], 'Test')

    def test_le_rh_et_l_administrateur_ne_nomment_pas(self):
        for role in ('ResponsableRH', 'Admin'):
            self.en_tant_que(role)
            reponse = self.client.post(self.url(), {'personnel_id': str(self.medecin.id_personnel)}, format='json')
            self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN, role)

    def test_le_chef_ne_change_pas_par_une_modification_du_service(self):
        self.en_tant_que('Admin')
        reponse = self.client.patch(f'/api/services/{self.service.id_service}/',
                                    {'chef_service_id': str(self.medecin.id_personnel)}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        reponse = self.client.patch(f'/api/services/{self.service.id_service}/',
                                    {'desc_service': 'Bloc opératoire'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)

    def test_agent_d_un_autre_service_refuse(self):
        self.en_tant_que('Directeur')
        reponse = self.client.post(self.url(self.autre_service), {'personnel_id': str(self.medecin.id_personnel)},
                                   format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("n'est pas affecté", str(reponse.data))

    def test_agent_non_actif_refuse(self):
        Medecin.objects.filter(pk=self.medecin.pk).update(statut='Suspendu')
        self.en_tant_que('Directeur')
        reponse = self.client.post(self.url(), {'personnel_id': str(self.medecin.id_personnel)}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)

    def test_retirer_le_chef(self):
        Service.objects.filter(pk=self.service.pk).update(chef_service_id=self.medecin.id_personnel)
        self.en_tant_que('Directeur')
        reponse = self.client.post(self.url(), {'personnel_id': None}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.service.refresh_from_db()
        self.assertIsNone(self.service.chef_service_id)


@override_settings(RH_PERMISSIONS_ENFORCED=True)
class ContratTests(BaseRh):
    def contrat(self, **extra):
        donnees = {'personnel_id': str(self.medecin.id_personnel), 'type_contrat': 'CDI',
                   'date_debut': '2026-01-01', 'salaire_base': '400000'}
        donnees.update(extra)
        return self.client.post('/api/contrats/', donnees, format='json')

    def test_le_rh_saisit_un_contrat_nomme(self):
        self.en_tant_que('ResponsableRH')
        reponse = self.contrat()
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)
        self.assertEqual(reponse.data['statut'], 'EN_COURS')
        self.assertEqual(reponse.data['agent']['service_nom'], 'Chirurgie')

    def test_un_agent_ordinaire_ne_saisit_pas_de_contrat(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        self.assertEqual(self.contrat().status_code, status.HTTP_403_FORBIDDEN)

    def test_regles_de_dates(self):
        self.en_tant_que('ResponsableRH')
        self.assertEqual(self.contrat(date_fin='2026-12-31').status_code, 400)  # CDI avec fin
        self.assertEqual(self.contrat(type_contrat='CDD').status_code, 400)  # CDD sans fin
        self.assertEqual(self.contrat(type_contrat='CDD', date_fin='2025-01-01').status_code, 400)
        self.assertEqual(self.contrat(salaire_base='0').status_code, 400)

    def test_un_seul_contrat_en_cours(self):
        self.en_tant_que('ResponsableRH')
        premier = self.contrat()
        self.assertEqual(self.contrat().status_code, status.HTTP_400_BAD_REQUEST)
        fin = self.client.post(f"/api/contrats/{premier.data['id']}/terminer/",
                               {'date_fin': '2026-06-30', 'statut': 'TERMINE'}, format='json')
        self.assertEqual(fin.data['statut'], 'TERMINE')
        self.assertEqual(self.contrat(date_debut='2026-07-01').status_code, status.HTTP_201_CREATED)

    def test_l_agent_ne_voit_que_son_contrat(self):
        self.en_tant_que('ResponsableRH')
        self.contrat()
        self.contrat(personnel_id=str(self.infirmiere.id_personnel))
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        liste = self.client.get('/api/contrats/').data
        self.assertEqual([c['personnel_id'] for c in liste], [str(self.infirmiere.id_personnel)])


@override_settings(RH_PERMISSIONS_ENFORCED=True, CONGE_JOURS_ANNUELS=18)
class CongeTests(BaseRh):
    def setUp(self):
        super().setUp()
        for agent in (self.medecin, self.infirmiere):
            Contrat.objects.create(personnel_id=agent.id_personnel, type_contrat='CDI',
                                   date_debut=datetime.date(2020, 1, 1), salaire_base=Decimal('300000'))

    def demande(self, debut='2026-08-03', fin='2026-08-14', type_conge='ANNUEL', **extra):
        return self.client.post('/api/conges/', {'type_conge': type_conge, 'date_debut': debut, 'date_fin': fin,
                                                 **extra}, format='json')

    def test_l_agent_demande_pour_lui_meme(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        reponse = self.demande(personnel_id=str(self.medecin.id_personnel))
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)
        self.assertEqual(reponse.data['personnel_id'], str(self.infirmiere.id_personnel))
        self.assertEqual(reponse.data['statut'], 'DEMANDE')
        # 3 au 14 août 2026 : 12 jours, dont un dimanche (9 août) → 11 jours ouvrables.
        self.assertEqual((reponse.data['nb_jours'], reponse.data['nb_jours_calendaires']), (11, 12))

    def test_seul_le_rh_approuve(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        conge = self.demande().data
        self.assertEqual(self.client.post(f"/api/conges/{conge['id']}/approuver/").status_code, 403)
        self.en_tant_que('ResponsableRH')
        reponse = self.client.post(f"/api/conges/{conge['id']}/approuver/")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.assertEqual(reponse.data['statut'], 'APPROUVE')

    def test_refus_avec_motif_obligatoire(self):
        self.en_tant_que('ResponsableRH')
        conge = self.demande(personnel_id=str(self.medecin.id_personnel)).data
        self.assertEqual(self.client.post(f"/api/conges/{conge['id']}/refuser/").status_code, 400)
        reponse = self.client.post(f"/api/conges/{conge['id']}/refuser/", {'commentaire': 'Effectif insuffisant'},
                                   format='json')
        self.assertEqual(reponse.data['statut'], 'REFUSE')

    def test_chevauchement_refuse(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        self.demande()
        self.assertEqual(self.demande(debut='2026-08-10', fin='2026-08-20').status_code, 400)

    def test_droit_annuel_controle_a_l_approbation(self):
        self.en_tant_que('ResponsableRH')
        premier = self.demande(personnel_id=str(self.medecin.id_personnel)).data  # 11 jours ouvrables
        self.client.post(f"/api/conges/{premier['id']}/approuver/")
        second = self.demande(personnel_id=str(self.medecin.id_personnel), debut='2026-10-01',
                              fin='2026-10-10').data  # 9 jours ouvrables : 20 > 18
        reponse = self.client.post(f"/api/conges/{second['id']}/approuver/")
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Droit annuel', reponse.data['detail'])
        solde = self.client.get(f'/api/conges/solde/?personnel_id={self.medecin.id_personnel}&annee=2026').data
        self.assertEqual((solde['pris'], solde['restant']), (11, 7))

    def test_annulation_par_l_agent(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        conge = self.demande(debut='2030-01-05', fin='2030-01-06').data
        reponse = self.client.post(f"/api/conges/{conge['id']}/annuler/")
        self.assertEqual(reponse.data['statut'], 'ANNULE')


@override_settings(RH_PERMISSIONS_ENFORCED=True)
class PlanningTests(BaseRh):
    def creneau(self, creneau='MATIN', jour='2026-12-30', agent=None):
        return self.client.post('/api/planning/', {
            'personnel_id': str((agent or self.infirmiere).id_personnel), 'service': self.service.id_service,
            'date': jour, 'creneau': creneau}, format='json')

    def test_le_rh_planifie(self):
        self.en_tant_que('ResponsableRH')
        reponse = self.creneau()
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)
        self.assertEqual(reponse.data['service_nom'], 'Chirurgie')

    def test_doublon_et_garde_refuses(self):
        self.en_tant_que('ResponsableRH')
        self.creneau()
        self.assertEqual(self.creneau().status_code, 400)
        self.assertEqual(self.creneau('GARDE_24H').status_code, 400)
        self.assertEqual(self.creneau('SOIR').status_code, 201)

    def test_agent_en_conge_non_planifiable(self):
        Conge.objects.create(personnel_id=self.infirmiere.id_personnel, date_debut=datetime.date(2026, 12, 28),
                             date_fin=datetime.date(2027, 1, 3), statut=StatutConge.APPROUVE)
        self.en_tant_que('ResponsableRH')
        reponse = self.creneau()
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('en congé', str(reponse.data))

    def test_agent_suspendu_non_planifiable(self):
        Infirmiere.objects.filter(pk=self.infirmiere.pk).update(statut='Suspendu')
        self.en_tant_que('ResponsableRH')
        self.assertEqual(self.creneau().status_code, 400)

    def test_un_infirmier_ne_planifie_pas(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        self.assertEqual(self.creneau().status_code, 403)


@override_settings(RH_PERMISSIONS_ENFORCED=True, PAIE_TAUX_COTISATION_SALARIE='0.042',
                   PAIE_PLAFOND_COTISATION='750000')
class PaieTests(BaseRh):
    def setUp(self):
        super().setUp()
        Contrat.objects.create(personnel_id=self.medecin.id_personnel, type_contrat='CDI',
                               date_debut=datetime.date(2025, 1, 1), salaire_base=Decimal('500000'))
        Prime.objects.create(personnel_id=self.medecin.id_personnel, service=self.service,
                             montant_fcfa=Decimal('50000'), motif='Garde', date_debut=datetime.date(2026, 1, 1))

    def calculer(self, periode='2026-12'):
        return self.client.post('/api/paie/calculer/', {'periode': periode}, format='json')

    def test_calcul_du_mois(self):
        self.en_tant_que('ResponsableRH')
        reponse = self.calculer()
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.assertEqual(reponse.data['creees'], 1)
        fiche = FichePaie.objects.get(personnel_id=self.medecin.id_personnel, periode='2026-12')
        self.assertEqual(fiche.salaire_brut, Decimal('550000.00'))
        self.assertEqual(fiche.cotisation_sociale, Decimal('23100.00'))
        self.assertEqual(fiche.net_a_payer, Decimal('526900.00'))

    def test_conge_sans_solde_retenu(self):
        Conge.objects.create(personnel_id=self.medecin.id_personnel, type_conge='SANS_SOLDE',
                             date_debut=datetime.date(2026, 12, 1), date_fin=datetime.date(2026, 12, 3),
                             statut=StatutConge.APPROUVE)
        self.en_tant_que('ResponsableRH')
        self.calculer()
        fiche = FichePaie.objects.get(periode='2026-12')
        self.assertEqual(fiche.retenue_absences, Decimal('50000.00'))
        self.assertEqual(fiche.salaire_brut, Decimal('500000.00'))

    def test_cotisation_plafonnee(self):
        Contrat.objects.filter(personnel_id=self.medecin.id_personnel).update(salaire_base=Decimal('2000000'))
        self.en_tant_que('ResponsableRH')
        self.calculer()
        self.assertEqual(FichePaie.objects.get(periode='2026-12').cotisation_sociale, Decimal('31500.00'))

    def test_fiche_validee_jamais_recalculee(self):
        self.en_tant_que('ResponsableRH')
        fiche_id = self.calculer().data['fiches'][0]['id']
        self.assertEqual(self.client.post(f'/api/paie/{fiche_id}/valider/').status_code, 200)
        Contrat.objects.update(salaire_base=Decimal('900000'))
        reponse = self.calculer()
        self.assertEqual(reponse.data['deja_validees'], 1)
        self.assertEqual(FichePaie.objects.get(pk=fiche_id).salaire_base, Decimal('500000.00'))

    def test_periode_mal_ecrite(self):
        self.en_tant_que('ResponsableRH')
        self.assertEqual(self.calculer('décembre').status_code, 400)

    def test_l_agent_ne_voit_que_ses_fiches_validees(self):
        self.en_tant_que('ResponsableRH')
        fiche_id = self.calculer().data['fiches'][0]['id']
        self.en_tant_que('Medecin', self.medecin.id_personnel)
        self.assertEqual(self.client.get('/api/paie/').data, [])
        self.assertEqual(self.calculer().status_code, 403)
        self.en_tant_que('ResponsableRH')
        self.client.post(f'/api/paie/{fiche_id}/valider/')
        self.en_tant_que('Medecin', self.medecin.id_personnel)
        self.assertEqual(len(self.client.get('/api/paie/').data), 1)

    def test_tableau_de_bord(self):
        self.en_tant_que('ResponsableRH')
        donnees = self.client.get('/api/tableau-rh/').data
        self.assertEqual(donnees['effectif_total'], 2)
        self.assertEqual(donnees['sans_contrat'], 1)  # l'infirmière
        self.en_tant_que('Infirmier')
        self.assertEqual(self.client.get('/api/tableau-rh/').status_code, 403)


@override_settings(RH_PERMISSIONS_ENFORCED=True)
class ReglesDuJalonTests(BaseRh):
    """Recette du 29/12 : congés sous contrat, jours ouvrables, contrat après l'embauche, poste, chef."""

    def test_pas_de_conge_hors_contrat(self):
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        reponse = self.client.post('/api/conges/', {'type_conge': 'ANNUEL', 'date_debut': '2027-02-01',
                                                    'date_fin': '2027-02-05'}, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('hors contrat', str(reponse.data))

    def test_conge_au_dela_de_la_fin_du_cdd_refuse(self):
        Contrat.objects.create(personnel_id=self.infirmiere.id_personnel, type_contrat='CDD',
                               date_debut=datetime.date(2026, 1, 1), date_fin=datetime.date(2027, 1, 31),
                               salaire_base=Decimal('250000'))
        self.en_tant_que('Infirmier', self.infirmiere.id_personnel)
        demande = lambda fin: self.client.post('/api/conges/', {'type_conge': 'ANNUEL', 'date_debut': '2027-01-25',
                                                                'date_fin': fin}, format='json')
        self.assertEqual(demande('2027-02-03').status_code, 400)
        self.assertEqual(demande('2027-01-30').status_code, 201)

    def test_jours_ouvrables(self):
        from .models import jours_ouvrables
        # 29/12/2026 au 04/01/2027 : 7 jours, moins le dimanche 3 et le 1er janvier → 5.
        self.assertEqual(jours_ouvrables(datetime.date(2026, 12, 29), datetime.date(2027, 1, 4)), 5)

    def test_contrat_avant_l_embauche_refuse(self):
        self.en_tant_que('ResponsableRH')
        reponse = self.client.post('/api/contrats/', {'personnel_id': str(self.medecin.id_personnel),
                                                      'type_contrat': 'CDI', 'date_debut': '2019-12-01',
                                                      'salaire_base': '400000'}, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("date d'embauche", str(reponse.data))

    def test_changer_de_poste_garde_le_dossier(self):
        Contrat.objects.create(personnel_id=self.infirmiere.id_personnel, type_contrat='CDI',
                               date_debut=datetime.date(2020, 1, 1), salaire_base=Decimal('250000'))
        self.en_tant_que('ResponsableRH')
        reponse = self.client.post(f'/api/personnel/{self.infirmiere.id_personnel}/changer-poste/',
                                   {'poste': 'medecin', 'specialite': 'Pédiatrie', 'numero_ordre': 'ON-1'},
                                   format='json')
        self.assertEqual(reponse.status_code, 200, reponse.data)
        self.assertEqual((reponse.data['poste'], reponse.data['id']), ('medecin', str(self.infirmiere.id_personnel)))
        self.assertFalse(Infirmiere.objects.filter(pk=self.infirmiere.pk).exists())
        medecin = Medecin.objects.get(pk=self.infirmiere.pk)
        self.assertEqual((medecin.specialite, medecin.email, medecin.mot_de_passe),
                         ('Pédiatrie', 'ide@example.test', self.infirmiere.mot_de_passe))
        self.assertTrue(Contrat.objects.filter(personnel_id=medecin.id_personnel).exists())

    def test_poste_de_direction_refuse_au_changement(self):
        self.en_tant_que('ResponsableRH')
        reponse = self.client.post(f'/api/personnel/{self.infirmiere.id_personnel}/changer-poste/',
                                   {'poste': 'directeur'}, format='json')
        self.assertIn(reponse.status_code, (400, 403))
        self.assertTrue(Infirmiere.objects.filter(pk=self.infirmiere.pk).exists())

    def test_le_chef_qui_change_de_service_n_est_plus_chef(self):
        Service.objects.filter(pk=self.service.pk).update(chef_service_id=self.medecin.id_personnel)
        self.en_tant_que('ResponsableRH')
        reponse = self.client.patch(f'/api/personnel/{self.medecin.id_personnel}/',
                                    {'service': self.autre_service.id_service}, format='json')
        self.assertEqual(reponse.status_code, 200, reponse.data)
        self.service.refresh_from_db()
        self.assertIsNone(self.service.chef_service_id)

    def test_le_chef_qui_change_de_poste_reste_chef(self):
        Service.objects.filter(pk=self.service.pk).update(chef_service_id=self.infirmiere.id_personnel)
        self.en_tant_que('ResponsableRH')
        self.client.post(f'/api/personnel/{self.infirmiere.id_personnel}/changer-poste/', {'poste': 'medecin'},
                         format='json')
        self.service.refresh_from_db()
        self.assertEqual(self.service.chef_service_id, self.infirmiere.id_personnel)

    def test_le_chef_supprime_n_est_plus_chef(self):
        Service.objects.filter(pk=self.service.pk).update(chef_service_id=self.medecin.id_personnel)
        self.en_tant_que('ResponsableRH')
        self.assertEqual(self.client.delete(f'/api/personnel/{self.medecin.id_personnel}/').status_code, 204)
        self.service.refresh_from_db()
        self.assertIsNone(self.service.chef_service_id)


@override_settings(RH_PERMISSIONS_ENFORCED=True)
class SuppressionParLeRhTests(BaseRh):
    def test_le_rh_supprime_un_agent_et_son_dossier(self):
        Contrat.objects.create(personnel_id=self.infirmiere.id_personnel, type_contrat='CDI',
                               date_debut=datetime.date(2020, 1, 1), salaire_base=Decimal('250000'))
        self.en_tant_que('ResponsableRH')
        self.assertEqual(self.client.delete(f'/api/personnel/{self.infirmiere.id_personnel}/').status_code, 204)
        self.assertFalse(Contrat.objects.filter(personnel_id=self.infirmiere.id_personnel).exists())

    def test_paie_validee_empeche_la_suppression(self):
        FichePaie.objects.create(personnel_id=self.infirmiere.id_personnel, periode='2026-11', statut='VALIDEE')
        self.en_tant_que('ResponsableRH')
        reponse = self.client.delete(f'/api/personnel/{self.infirmiere.id_personnel}/')
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('Licencié', reponse.data['detail'])
