"""Décaissements sans facture fournisseur, paiement d'une facture, quittances déjà comptabilisées, grand livre."""
from datetime import date

from django.test import TestCase

from apps.caisse.tests_caisse_et_reglements import ANNEE, BaseCaisse
from apps.comptabilite import moteur, parametrage
from apps.comptabilite.models import (
    AuditLog, BudgetPrevisionnel, CompteComptable, EcritureComptable, ExerciceComptable,
)
from apps.sorties.models import CategorieSortie, Facture, OrdrePaiement


class BaseDecaissement(BaseCaisse):
    def setUp(self):
        super().setUp()
        self.compte = CompteComptable.objects.get_or_create(
            numero_compte='627', defaults={'libelle': 'Électricité', 'classe': '6', 'type_compte': 'charge'})[0]
        self.nature = CategorieSortie.objects.create(
            code='ELEC', libelle='Électricité', type_categorie='service', compte_comptable=self.compte)

    def creer(self, role='ComptableFinancier', **plus):
        return self.appel('post', 'ordres-paiement/', {
            'categorie': self.nature.id, 'beneficiaire': 'ENEO', 'motif': 'Électricité de décembre',
            'piece_justificative': 'ENEO-4521', 'montant': 20000, 'mode_paiement': 'caisse', **plus}, role)

    def agir(self, op_id, action, role, **corps):
        self.client._credentials['HTTP_X_USER_EMAIL'] = 'i.njoya@hopital.test'
        from unittest.mock import patch
        with patch('apps.integration.identite.mot_de_passe_correct', return_value=True):
            return self.appel('patch', f'ordres-paiement/{op_id}/{action}/', {'mot_de_passe': 'bon', **corps}, role)


class DecaissementSansFactureTests(BaseDecaissement, TestCase):
    def test_du_formulaire_a_l_ecriture(self):
        budget = BudgetPrevisionnel.objects.create(
            exercice=ExerciceComptable.objects.get(annee=ANNEE), categorie=self.nature, montant_prevu=100000)
        r = self.creer()
        self.assertEqual((r.status_code, r.json()['statut'], r.json()['type_sortie']), (201, 'valide_comptable', 'charge'), r.content)
        op = r.json()['id']
        # Le comptable ne s'approuve pas lui-même, et rien ne sort avant l'accord.
        self.assertEqual(self.agir(op, 'approuver', 'ComptableFinancier').status_code, 403)
        self.assertEqual(self.agir(op, 'executer', 'ComptableFinancier').status_code, 400)
        self.assertEqual(self.agir(op, 'approuver', 'Directeur').status_code, 200)
        self.assertEqual(self.agir(op, 'executer', 'ComptableFinancier').status_code, 200)
        ecriture, lignes = self.lignes(ordre_paiement_id=op)
        self.assertEqual(lignes, {('627', 'D'): 20000, ('571', 'C'): 20000})
        self.assertEqual((ecriture.statut, ecriture.piece_justificative), ('validee', 'ENEO-4521'))
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 30000)
        budget.refresh_from_db()
        self.assertEqual(budget.montant_consomme, 20000)
        from apps.comptabilite.flux_operationnels import depenses_deja_faites
        self.assertEqual(depenses_deja_faites(budget.exercice, self.nature), 20000)
        self.assertTrue(AuditLog.objects.filter(module='ordre_paiement', action='creation').exists())

    def test_informations_obligatoires(self):
        for manque in ('categorie', 'beneficiaire', 'motif', 'piece_justificative'):
            self.assertEqual(self.creer(**{manque: ''}).status_code, 400, manque)
        self.assertEqual(self.creer(montant=0).status_code, 400)
        CompteComptable.objects.filter(pk=self.compte.pk).update(classe='4')
        self.assertEqual(self.creer().status_code, 400)
        CompteComptable.objects.filter(pk=self.compte.pk).update(classe='6')
        CategorieSortie.objects.update(type_categorie='salaire')
        self.assertEqual(self.creer().status_code, 400)
        self.assertFalse(OrdrePaiement.objects.exists())

    def test_seul_le_comptable_prepare(self):
        for role in ('Caissier', 'Receptionniste', 'Directeur'):
            self.assertEqual(self.creer(role).status_code, 403, role)

    def test_refus_du_directeur(self):
        op = self.creer().json()['id']
        self.assertEqual(self.agir(op, 'refuser', 'ComptableFinancier', motif='Trop cher').status_code, 403)
        self.assertEqual(self.agir(op, 'refuser', 'Directeur').status_code, 400)
        r = self.agir(op, 'refuser', 'Directeur', motif='Trop cher')
        self.assertEqual((r.json()['statut'], r.json()['motif_refus']), ('refuse', 'Trop cher'))
        self.assertEqual(self.agir(op, 'approuver', 'Directeur').status_code, 400)
        self.assertEqual(self.agir(op, 'executer', 'ComptableFinancier').status_code, 400)
        self.assertFalse(EcritureComptable.objects.filter(ordre_paiement_id=op).exists())

    def test_ordre_valide_intangible(self):
        op = self.creer().json()['id']
        self.assertEqual(self.appel('patch', f'ordres-paiement/{op}/', {'montant': 45000}, 'ComptableFinancier').status_code, 400)
        self.assertEqual(self.appel('delete', f'ordres-paiement/{op}/', role='ComptableFinancier').status_code, 400)
        self.assertEqual(OrdrePaiement.objects.get(pk=op).montant, 20000)


class PaiementDeFactureTests(BaseDecaissement, TestCase):
    def test_charge_comptee_une_seule_fois(self):
        """Avant : une facture payée sous la nature « charge » débitait la charge une deuxième fois."""
        facture = Facture.objects.create(numero_facture='F-1', montant_ht=20000, montant_ttc=20000)
        r = self.appel('patch', f'factures-fournisseur/{facture.id}/comptabiliser/', {}, 'ComptableFinancier')
        self.assertEqual(r.status_code, 200, r.content)
        op = OrdrePaiement.objects.create(facture=facture, type_sortie='charge', montant=20000, mode_paiement='caisse',
                                          statut='approuve_directeur', beneficiaire='Entretien')
        self.assertEqual(self.agir(op.id, 'executer', 'ComptableFinancier').status_code, 200)
        self.assertEqual(self.lignes(ordre_paiement_id=op.id)[1], {('401', 'D'): 20000, ('571', 'C'): 20000})


class LectureComptableTests(BaseDecaissement, TestCase):
    def test_quittance_de_caisse_visible_avec_sa_piece(self):
        recu = self.encaisser(self.facture(10000), 10000).json()['recu']
        self.assertEqual(self.appel('get', 'quittances/a_comptabiliser/', role='ComptableFinancier').json()['nombre'], 0)
        r = self.appel('get', 'quittances/comptabilisees/', role='ComptableFinancier').json()
        self.assertEqual(r['nombre'], 1)
        ligne = r['quittances'][0]
        piece = EcritureComptable.objects.get(quittance_id=recu['id']).numero_piece
        self.assertEqual((ligne['id'], ligne['numero_piece'], ligne['automatique']), (recu['id'], piece, True))

    def test_grand_livre_general_sur_un_seul_exercice(self):
        suivant = ExerciceComptable.objects.create(
            annee=ANNEE + 1, date_debut=date(ANNEE + 1, 1, 1), date_fin=date(ANNEE + 1, 12, 31), statut='ouvert')
        self.encaisser(self.facture(10000), 10000)
        moteur.enregistrer_ecriture(
            journal=parametrage.journal('operations_diverses'), date_ecriture=date(ANNEE + 1, 1, 1), libelle='Ouverture',
            lignes=[moteur.debit(parametrage.compte('caisse'), 777), moteur.credit(parametrage.compte('clients'), 777)])

        def debits(**params):
            r = self.client.get('/api/ecritures/grand-livre-global/', params).json()
            return {c['numero_compte']: c['total_debit'] for c in r['comptes']}['571']
        self.assertEqual((debits(), debits(exercice=suivant.id)), (10000, 777))
