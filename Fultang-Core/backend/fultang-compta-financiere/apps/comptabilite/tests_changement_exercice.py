"""
Changement d'exercice : ouverture de N+1, transfert des soldes, clôture de N.

L'exercice écoulé est ici ANNEE-1 (il est échu, donc clôturable) et le suivant ANNEE.
"""
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.caisse.models import CaisseJournaliere, Quittance
from apps.comptabilite import changement_exercice, moteur
from apps.comptabilite.exercice_scope import get_exercice_ouvert
from apps.comptabilite.models import (
    AuditLog, CompteComptable, EcritureComptable, ExerciceComptable, Journal, LigneEcriture,
)
from apps.comptabilite.tests_socle_ecritures import ANNEE, DansUnEtablissement
from apps.comptabilite.tresorerie_helper import get_tresorerie_detail

N = ANNEE - 1
FIN_N = date(N, 12, 30)


class ChangementExerciceTests(DansUnEtablissement, TestCase):
    def setUp(self):
        super().setUp()
        self.exercice.delete()
        self.exercice_clos.statut = 'ouvert'
        self.exercice_clos.save()
        self.ancien = self.exercice_clos
        self.role('ComptableFinancier')
        # 2025 : 100 000 en caisse, 40 000 facturés non réglés, 30 000 d'achats à crédit.
        self.ecrit('JC', '571', '706', 100000)
        self.ecrit('JV', '411', '706', 40000)
        self.ecrit('JA', '601', '401', 30000)

    def role(self, role):
        self.client._credentials['HTTP_X_USER_ROLES'] = role

    def ecrit(self, journal, debit, credit, montant, jour=FIN_N, **options):
        return moteur.enregistrer_ecriture(
            journal=journal, date_ecriture=jour, libelle=f'{debit} à {credit}',
            lignes=[moteur.debit(self.comptes[debit], montant), moteur.credit(self.comptes[credit], montant)], **options)

    def soldes(self, exercice):
        lignes = LigneEcriture.objects.filter(ecriture__exercice=exercice, ecriture__statut='validee')
        return changement_exercice._soldes(lignes)

    def solde(self, exercice, numero):
        return self.soldes(exercice).get(self.comptes[numero].id, 0)

    def ouvrir(self, **corps):
        reponse = self.client.post('/api/exercices/', corps, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.data)
        return ExerciceComptable.objects.get(pk=reponse.data['id'])

    def cloturer(self, statut=200):
        reponse = self.client.post(f'/api/exercices/{self.ancien.id}/cloturer/')
        self.assertEqual(reponse.status_code, statut, reponse.data)
        self.ancien.refresh_from_db()
        return reponse.data

    def verifier_transfert(self, nouveau):
        self.assertEqual(self.solde(nouveau, '571'), 100000)
        self.assertEqual(self.solde(nouveau, '411'), 40000)
        self.assertEqual(self.solde(nouveau, '401'), -30000)
        self.assertEqual(self.solde(nouveau, '12'), -110000)  # résultat : 140 000 − 30 000
        self.assertEqual(self.solde(nouveau, '706'), 0)

    # ── Ouverture ────────────────────────────────────────────────────
    def test_le_suivant_s_ouvre_avant_la_cloture_et_recoit_les_soldes(self):
        nouveau = self.ouvrir()
        self.assertEqual((nouveau.annee, nouveau.date_debut, nouveau.date_fin),
                         (ANNEE, date(ANNEE, 1, 1), date(ANNEE, 12, 31)))
        self.ancien.refresh_from_db()
        self.assertEqual(self.ancien.statut, 'ouvert')
        self.verifier_transfert(nouveau)
        self.assertEqual(get_exercice_ouvert(), nouveau)
        self.assertTrue(AuditLog.objects.filter(module='exercice', action='creation').exists())

    def test_ouvertures_refusees(self):
        for corps in ({'annee': ANNEE + 1}, {'annee': N}, {'date_debut': f'{ANNEE}-02-01'}):
            self.assertEqual(self.client.post('/api/exercices/', corps, format='json').status_code, 400, corps)
        self.ouvrir(annee=ANNEE)
        refus = self.client.post('/api/exercices/', {}, format='json')  # troisième ouvert à la fois
        self.assertEqual(refus.data['code'], 'EXERCICE_PRECEDENT_OUVERT')
        self.assertEqual(ExerciceComptable.objects.count(), 2)

    def test_seuls_le_comptable_et_l_administrateur_changent_d_exercice(self):
        for role in ('Caissier', 'Receptionniste', 'comptable'):
            self.role(role)
            self.assertEqual(self.client.post('/api/exercices/', {}, format='json').status_code, 403)
            self.assertEqual(self.client.post(f'/api/exercices/{self.ancien.id}/cloturer/').status_code, 403)
            self.assertEqual(self.client.get('/api/exercices/').status_code, 200)

    def test_un_exercice_ne_se_supprime_ni_ne_se_rouvre_par_l_api(self):
        url = f'/api/exercices/{self.ancien.id}/'
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.client.patch(url, {'statut': 'cloture', 'annee': 1999, 'observations': 'Vu'}, format='json')
        self.ancien.refresh_from_db()
        self.assertEqual((self.ancien.statut, self.ancien.annee, self.ancien.observations), ('ouvert', N, 'Vu'))

    # ── Transfert ────────────────────────────────────────────────────
    def test_actualiser_ne_reporte_que_la_difference(self):
        nouveau = self.ouvrir()
        url = f'/api/exercices/{self.ancien.id}/report-nouveau/'
        self.assertEqual(self.client.post(url).data['ecritures_creees'], 0)
        self.ecrit('JC', '571', '411', 15000)
        # Avant l'actualisation, l'argent reçu entre-temps compte déjà dans la trésorerie.
        detail = get_tresorerie_detail(nouveau)
        self.assertEqual((detail['solde'], detail['report_en_attente']), (115000, 15000))
        self.assertEqual(self.client.post(url).data['ecritures_creees'], 1)
        detail = get_tresorerie_detail(nouveau)
        self.assertEqual((detail['solde'], detail['report_en_attente']), (115000, 0))
        self.assertEqual(self.solde(nouveau, '411'), 25000)
        self.assertEqual(EcritureComptable.objects.filter(exercice=nouveau).count(), 2)

    def test_un_compte_desactive_garde_son_solde(self):
        CompteComptable.objects.filter(numero_compte='411').update(actif=False)
        nouveau = self.ouvrir()
        self.verifier_transfert(nouveau)
        balance = self.client.get(f'/api/ecritures/balance/?exercice={nouveau.id}').data
        self.assertTrue(balance['equilibre'])

    def test_transfert_contre_passe_puis_refait(self):
        nouveau = self.ouvrir()
        moteur.contre_passer(EcritureComptable.objects.get(exercice=nouveau), motif='Transfert à refaire')
        self.assertEqual(self.solde(nouveau, '571'), 0)
        changement_exercice.transferer_soldes(self.ancien)
        self.verifier_transfert(nouveau)

    def test_soldes_d_ouverture_saisis_a_la_main(self):
        """Ils ne sont ni doublés ni écrasés ; s'ils sont faux, la clôture l'exige corrigé."""
        nouveau = ExerciceComptable.objects.create(
            annee=ANNEE, date_debut=date(ANNEE, 1, 1), date_fin=date(ANNEE, 12, 31))
        saisie = self.ecrit('JRN', '571', '12', 90000, jour=date(ANNEE, 1, 1))
        self.assertEqual(self.client.post(f'/api/exercices/{self.ancien.id}/report-nouveau/').status_code, 400)
        self.assertEqual([b['code'] for b in self.cloturer(400)['bloquants']], ['REPORT_MANUEL'])
        moteur.contre_passer(saisie, motif='Remplacée par le transfert')
        self.cloturer()
        self.verifier_transfert(nouveau)

    # ── Clôture ──────────────────────────────────────────────────────
    def test_cloture_complete_le_transfert(self):
        nouveau = self.ouvrir()
        self.ecrit('JB', '521', '706', 5000)
        reponse = self.cloturer()
        self.assertEqual(reponse['resultat_net'], 115000)
        self.assertFalse(reponse['report_a_nouveau']['provisoire'])
        self.assertEqual((self.ancien.statut, self.ancien.resultat_net), ('cloture', 115000))
        self.assertIn('Njoya', self.ancien.cloture_par_nom)
        self.assertEqual(self.solde(nouveau, '521'), 5000)
        self.assertEqual(self.solde(nouveau, '12'), -115000)
        bilan = self.soldes(nouveau)
        self.assertEqual(sum(bilan.values()), 0)
        self.assertEqual(self.cloturer(400)['bloquants'][0]['code'], 'DEJA_CLOTURE')

    def test_cloture_ouvre_le_suivant_s_il_manque(self):
        reponse = self.cloturer()
        nouveau = ExerciceComptable.objects.get(annee=ANNEE)
        self.assertEqual(reponse['report_a_nouveau']['exercice_cible'], ANNEE)
        self.assertEqual(EcritureComptable.objects.filter(exercice=nouveau).count(), 1)
        self.verifier_transfert(nouveau)

    def test_ce_qui_est_en_suspens_empeche_la_cloture(self):
        self.ecrit('JC', '571', '706', 1000, valider=False)
        Quittance.objects.create(montant=2000, motif='Soin', type_recette='consultation', mode_paiement='cheque',
                                 est_validee=True, exercice=self.ancien)
        CaisseJournaliere.objects.create(date=FIN_N, solde_ouverture=0)
        controle = self.client.get(f'/api/exercices/{self.ancien.id}/controle-cloture/').data
        self.assertFalse(controle['peut_cloturer'])
        self.assertEqual({b['code'] for b in self.cloturer(400)['bloquants']},
                         {'BROUILLONS', 'RECUS_A_COMPTABILISER', 'CAISSE_OUVERTE'})
        self.assertEqual(self.ancien.statut, 'ouvert')
        self.assertFalse(ExerciceComptable.objects.filter(annee=ANNEE).exists())

    def test_pas_de_cloture_avant_le_lendemain_du_dernier_jour(self):
        with patch('apps.comptabilite.changement_exercice.timezone.localdate', return_value=self.ancien.date_fin):
            self.assertEqual(self.cloturer(400)['bloquants'][0]['code'], 'NON_ECHU')

    def test_un_transfert_impossible_annule_toute_la_cloture(self):
        Journal.objects.filter(code='JRN').delete()
        self.cloturer(400)
        self.assertEqual(self.ancien.statut, 'ouvert')
        self.assertFalse(ExerciceComptable.objects.filter(annee=ANNEE).exists())

    def test_ecriture_commencee_avant_la_cloture_refusee_apres(self):
        perime = ExerciceComptable.objects.get(pk=self.ancien.pk)
        self.cloturer()
        with self.assertRaises(moteur.EcritureRefusee):
            self.ecrit('JC', '571', '706', 1000, exercice=perime)

    def test_deux_exercices_de_suite(self):
        """Rien ne se perd ni ne se double d'une année sur l'autre."""
        nouveau = self.ouvrir()
        self.cloturer()
        self.ecrit('JC', '571', '411', 40000, jour=date(ANNEE, 1, 2))
        demain = date(ANNEE + 1, 1, 2)
        with patch('apps.comptabilite.changement_exercice.timezone.localdate', return_value=demain):
            changement_exercice.cloturer_exercice(nouveau)
        troisieme = ExerciceComptable.objects.get(annee=ANNEE + 1)
        self.assertEqual(self.solde(troisieme, '571'), 140000)
        self.assertEqual(self.solde(troisieme, '411'), 0)
        self.assertEqual(self.solde(troisieme, '12'), -110000)

    # ── Janvier : les pièces de l'exercice écoulé ─────────────────────
    def test_les_pieces_de_l_exercice_ecoule_restent_accessibles(self):
        recu = Quittance.objects.create(montant=2000, motif='Soin', type_recette='consultation', mode_paiement='cheque',
                                        est_validee=True, exercice=self.ancien,
                                        date_validation=timezone.make_aware(datetime(N, 12, 31, 23, 30)))
        brouillon = self.ecrit('JC', '571', '706', 1000, valider=False)
        self.ouvrir()
        self.assertEqual(self.client.get('/api/quittances/a_comptabiliser/').data['nombre'], 1)
        reponse = self.client.post(f'/api/quittances/{recu.id}/generer_ecriture/',
                                   {'compte_produit_id': self.comptes['706'].id}, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.data)
        self.assertEqual(EcritureComptable.objects.get(quittance_id=recu.id).exercice, self.ancien)
        self.assertEqual(self.client.patch(f'/api/ecritures/{brouillon.id}/valider/').status_code, 200)
        self.cloturer()

    # ── Caisse ───────────────────────────────────────────────────────
    def test_la_caisse_de_decembre_se_cloture_en_janvier_et_son_argent_suit(self):
        caisse = CaisseJournaliere.objects.create(date=FIN_N, solde_ouverture=100000, solde_theorique=100000)
        nouveau = self.ouvrir()
        self.role('Caissier')
        reponse = self.client.patch(f'/api/caisse-journaliere/{caisse.id}/fermer/',
                                    {'solde_physique': 99000, 'motif_ecart': 'Erreur de monnaie'}, format='json')
        self.assertEqual(reponse.status_code, 200, reponse.data)
        self.assertEqual(EcritureComptable.objects.get(caisse_id=caisse.id).exercice, self.ancien)
        ouverte = self.client.post('/api/caisse-journaliere/ouvrir/', {}, format='json')
        self.assertEqual(Decimal(ouverte.data['solde_ouverture']), 99000)
        self.role('ComptableFinancier')
        self.cloturer()  # la caisse de janvier, ouverte, ne gêne pas
        self.assertEqual(self.solde(nouveau, '571'), 99000)

    def test_une_caisse_oubliee_se_cloture_meme_apres_l_exercice(self):
        caisse = CaisseJournaliere.objects.create(date=FIN_N, solde_ouverture=1000)
        nouveau = self.ouvrir()
        ExerciceComptable.objects.filter(pk=self.ancien.pk).update(statut='cloture')
        self.role('Caissier')
        reponse = self.client.patch(f'/api/caisse-journaliere/{caisse.id}/fermer/',
                                    {'solde_physique': 900, 'motif_ecart': 'Erreur de monnaie'}, format='json')
        self.assertEqual(reponse.status_code, 200, reponse.data)
        self.assertEqual(EcritureComptable.objects.get(caisse_id=caisse.id).exercice, nouveau)

    def test_pas_de_caisse_sans_exercice(self):
        self.role('Caissier')
        reponse = self.client.post('/api/caisse-journaliere/ouvrir/', {'solde_ouverture': 1000}, format='json')
        self.assertEqual((reponse.status_code, reponse.data['code']), (400, 'EXERCICE_ABSENT'))
