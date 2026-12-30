"""Budget prévisionnel : défini chaque année dans la plateforme, par le comptable."""
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.caisse.models import CaisseJournaliere, DepenseMenue
from apps.comptabilite.flux_operationnels import maj_budget_consomme
from apps.comptabilite.models import AuditLog, BudgetPrevisionnel, EcritureComptable
from apps.comptabilite.tests_socle_ecritures import ANNEE, DansUnEtablissement
from apps.sorties.models import CategorieSortie


class BudgetTests(DansUnEtablissement, TestCase):
    def setUp(self):
        super().setUp()
        self.role('ComptableFinancier')
        self.categorie = CategorieSortie.objects.create(
            code='ACH', libelle='Achats', compte_comptable=self.comptes['601'])

    def role(self, role):
        self.client._credentials['HTTP_X_USER_ROLES'] = role

    def definir(self, statut=201, **champs):
        corps = {'exercice': self.exercice.id, 'categorie': self.categorie.id, 'libelle': 'Achats',
                 'service_hospitalier': 'pharmacie', 'montant_prevu': 500000, **champs}
        reponse = self.client.post('/api/budgets/', corps, format='json')
        self.assertEqual(reponse.status_code, statut, reponse.data)
        return reponse.data

    def test_le_budget_de_l_annee_suivante_se_definit_a_l_avance(self):
        self.exercice_clos.delete()
        suivant = self.client.post('/api/exercices/', {}, format='json').data['id']
        self.definir()
        self.assertEqual(self.client.get(f'/api/budgets/?exercice={suivant}').data, [])  # jamais recopié
        self.definir(exercice=suivant, montant_prevu=700000)
        lignes = self.client.get(f'/api/budgets/?exercice={suivant}').data
        self.assertEqual([(b['exercice_annee'], Decimal(b['montant_prevu'])) for b in lignes], [(ANNEE + 1, 700000)])

    def test_modifier_puis_supprimer(self):
        url = f"/api/budgets/{self.definir()['id']}/"
        reponse = self.client.patch(url, {'montant_prevu': 650000, 'montant_consomme': 1}, format='json')
        self.assertEqual((Decimal(reponse.data['montant_prevu']), Decimal(reponse.data['montant_consomme'])), (650000, 0))
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(set(AuditLog.objects.filter(module='budget').values_list('action', flat=True)),
                         {'creation', 'modification', 'suppression'})

    def test_budget_entame(self):
        budget = BudgetPrevisionnel.objects.get(pk=self.definir()['id'])
        BudgetPrevisionnel.objects.filter(pk=budget.pk).update(montant_consomme=300000)
        url = f'/api/budgets/{budget.pk}/'
        self.assertEqual(self.client.patch(url, {'montant_prevu': 200000}, format='json').status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 400)

    def test_saisies_refusees(self):
        self.definir()
        self.definir(400)  # même catégorie, même service, même année
        self.definir(service_hospitalier='')
        self.definir(400, service_hospitalier=None)  # idem pour le budget commun
        self.definir(400, service_hospitalier='chirurgie', montant_prevu=0)
        self.definir(400, exercice=self.exercice_clos.id)

    def test_le_budget_d_une_annee_cloturee_ne_change_plus(self):
        budget = BudgetPrevisionnel.objects.create(exercice=self.exercice_clos, categorie=self.categorie,
                                                   libelle='Ancien', montant_prevu=1000)
        url = f'/api/budgets/{budget.pk}/'
        self.assertEqual(self.client.patch(url, {'montant_prevu': 2000}, format='json').status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 400)

    def test_reserve_au_comptable_et_a_l_administrateur(self):
        for role in ('Caissier', 'Directeur', 'Receptionniste'):
            self.role(role)
            self.definir(403)
            self.assertEqual(self.client.get('/api/budgets/').status_code, 200)

    def test_les_depenses_deja_faites_comptent_dans_le_budget(self):
        caisse = CaisseJournaliere.objects.create(date=timezone.localdate(), solde_ouverture=50000)
        depense = DepenseMenue.objects.create(caisse=caisse, montant=12000, motif='Achat', categorie_sortie=self.categorie)
        EcritureComptable.objects.create(
            numero_ecriture='D1', journal=next(iter(self.journaux.values())), exercice=self.exercice, libelle='Achat',
            date_ecriture=timezone.localdate(), depense_menue_id=depense.id)
        self.assertEqual(Decimal(self.definir()['montant_consomme']), 12000)
        self.assertEqual(Decimal(self.definir(service_hospitalier='chirurgie')['montant_consomme']), 0)

    def test_la_depense_va_d_abord_au_budget_commun(self):
        service = self.definir()['id']
        commun = self.definir(service_hospitalier=None)['id']
        maj_budget_consomme(self.exercice, 5000, categorie_sortie=self.categorie)
        consomme = dict(BudgetPrevisionnel.objects.values_list('id', 'montant_consomme'))
        self.assertEqual((consomme[service], consomme[commun]), (0, 5000))

    def test_les_deux_codes_d_une_meme_categorie_partagent_le_budget(self):
        salaires, jumelle = (CategorieSortie.objects.create(
            code=code, libelle='Salaires', compte_comptable=self.comptes['601']) for code in ('CAT-SAL', 'SAL'))
        budget = self.definir(categorie=salaires.id)['id']
        self.definir(400, categorie=jumelle.id)
        maj_budget_consomme(self.exercice, 9000, type_sortie='salaire')
        self.assertEqual(BudgetPrevisionnel.objects.get(pk=budget).montant_consomme, 9000)
