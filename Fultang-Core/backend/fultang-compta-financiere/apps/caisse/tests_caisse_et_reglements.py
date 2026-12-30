"""
Tests du package 2 — Caisse et règlements (feuille de route compta financière).

  2.1  Encaissements et reçus         2.3  Avoirs et annulation de facture
  2.2  Règlement en une fois         2.4  Clôture de caisse
"""
import threading
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.utils import timezone

from apps.caisse import facturation
from apps.caisse.models import (
    AvoirPatient, CaisseJournaliere, DepenseMenue, FacturePatient, MessageSortant, Quittance, SequencePieceCaisse,
)
from apps.caisse.montant_en_lettres import montant_en_lettres
from apps.comptabilite.models import (
    AuditLog, EcritureComptable, ExerciceComptable, LigneEcriture, ParametreCompte,
)
from apps.comptabilite.tests_socle_ecritures import ETABLISSEMENT_TEST, DansUnEtablissement
from apps.sorties.models import OrdrePaiement
from config.tenant_routing.context import reset_tenant_context, set_tenant_context

PATIENT = '7a1c0000-0000-4000-8000-000000000001'
EXAMEN = 'examen-11111111-0000-4000-8000-000000000001'
VISITE = 'visite-22222222-0000-4000-8000-000000000002'
ANNEE = timezone.localdate().year


class BaseCaisse(DansUnEtablissement):
    """Une caisse ouverte avec 50 000 FCFA ; `caissier` et `comptable` agissent par l'API."""

    def setUp(self):
        super().setUp()
        self.reglages = {'assurance.active': True}
        for cible, options in (('apps.integration.reglages.en_vigueur', {'side_effect': lambda *a: self.reglages}),
                               ('apps.integration.relais.envoyer', {'return_value': True}),
                               ('apps.messaging.kafka_producer.publish_event', {})):
            p = patch(cible, **options)
            p.start()
            self.addCleanup(p.stop)
        self.caisse = CaisseJournaliere.objects.create(
            date=timezone.localdate(), solde_ouverture=50000, solde_theorique=50000)

    def appel(self, methode, chemin, corps=None, role='Caissier'):
        self.client._credentials['HTTP_X_USER_ROLES'] = role
        return getattr(self.client, methode)(f'/api/{chemin}', corps or {}, format='json')

    def facture(self, montant=10000, prestation='', type_recette='consultation', **plus):
        r = self.appel('post', 'factures-patient/', {
            'patient_id': PATIENT, 'patient_nom': 'Amina Bella',
            'lignes': [{'prestation': prestation, 'libelle': 'Consultation', 'montant': montant,
                        'type_recette': type_recette}], **plus})
        self.assertEqual(r.status_code, 201, r.content)
        return FacturePatient.objects.get(pk=r.json()['facture']['id'])

    def encaisser(self, facture, montant, **plus):
        return self.appel('post', f'factures-patient/{facture.id}/encaisser/',
                          {'montant': montant, 'mode_paiement': 'especes', **plus})

    def lignes(self, **filtre):
        """{(compte, sens): montant} de l'écriture désignée."""
        ecriture = EcritureComptable.objects.get(**filtre)
        return ecriture, {(l.compte.numero_compte, 'D' if l.montant_debit else 'C'): int(l.montant_debit or l.montant_credit)
                          for l in ecriture.lignes.all()}

    def assertEquilibre(self):
        total = sum((l.montant_debit or 0) - (l.montant_credit or 0) for l in LigneEcriture.objects.all())
        self.assertEqual(total, 0)


class MontantEnLettresTests(SimpleTestCase):
    def test_montants(self):
        for montant, attendu in {
            0: 'Zéro franc CFA', 1: 'Un franc CFA', 21: 'Vingt et un francs CFA',
            71: 'Soixante et onze francs CFA', 80: 'Quatre-vingts francs CFA', 81: 'Quatre-vingt-un francs CFA',
            91: 'Quatre-vingt-onze francs CFA', 99: 'Quatre-vingt-dix-neuf francs CFA',
            200: 'Deux cents francs CFA', 201: 'Deux cent un francs CFA', 1000: 'Mille francs CFA',
            10000: 'Dix mille francs CFA', 80000: 'Quatre-vingt mille francs CFA',
            200000: 'Deux cent mille francs CFA', 12575: 'Douze mille cinq cent soixante-quinze francs CFA',
            1000000: 'Un million de francs CFA', 80000000: 'Quatre-vingts millions de francs CFA',
            1200500: 'Un million deux cent mille cinq cents francs CFA',
        }.items():
            self.assertEqual(montant_en_lettres(Decimal(montant)), attendu)


class EncaissementTests(BaseCaisse, TestCase):
    """2.1"""

    def test_encaissement_egal_au_solde_solde_la_facture(self):
        """Exemple chiffré : 10 000 FCFA en espèces, débit 571, crédit 411, facture soldée."""
        facture = self.facture(10000)
        _, ventes = self.lignes(facture_patient_id=facture.id, quittance_id=None)
        self.assertEqual(ventes, {('411', 'D'): 10000, ('706', 'C'): 10000})
        r = self.encaisser(facture, 10000, payeur='Paul Bella')
        self.assertEqual(r.status_code, 201, r.content)
        recu = r.json()['recu']
        self.assertEqual(recu['numero'], f'REC-{ANNEE}-000001')
        self.assertEqual(recu['montant_en_lettres'], 'Dix mille francs CFA')
        self.assertEqual((recu['payeur'], recu['motif']), ('Paul Bella', 'Consultation'))
        self.assertEqual(r.json()['facture']['statut'], 'soldee')
        self.assertEqual(Decimal(r.json()['facture']['solde']), 0)
        ecriture, lignes = self.lignes(quittance_id=recu['id'])
        self.assertEqual(lignes, {('571', 'D'): 10000, ('411', 'C'): 10000})
        self.assertEqual((ecriture.journal.code, ecriture.statut, ecriture.piece_justificative),
                         ('JC', 'validee', recu['numero']))
        self.assertEqual(self.solde('411'), 0)
        self.assertEqual(self.appel('get', f"quittances/{recu['id']}/recu/").json()['montant_en_lettres'],
                         'Dix mille francs CFA')

    def test_montant_superieur_au_solde_refuse(self):
        facture = self.facture(10000)
        for plus in ({}, {'autoriser_excedent': True}):
            r = self.encaisser(facture, 12000, **plus)
            self.assertEqual((r.status_code, r.json()['code']), (400, 'EXCEDENT_REFUSE'))
        self.assertEqual(Quittance.objects.count(), 0)
        self.assertFalse(SequencePieceCaisse.objects.filter(type_piece='REC', dernier_numero__gt=0).exists())

    def test_recu_valide_ni_modifiable_ni_supprimable(self):
        recu = self.encaisser(self.facture(), 10000).json()['recu']
        for methode, corps in (('patch', {'montant': 1}), ('delete', None)):
            r = self.appel(methode, f"quittances/{recu['id']}/", corps)
            self.assertEqual((r.status_code, r.json()['code']), (409, 'RECU_INTANGIBLE'))
        self.assertEqual(Quittance.objects.get().montant, 10000)

    def test_annulation_garde_le_numero_et_rouvre_la_facture(self):
        facture = self.facture(10000)
        recu = self.encaisser(facture, 10000).json()['recu']
        chemin = f"quittances/{recu['id']}/annuler/"
        self.assertEqual(self.appel('post', chemin, {'motif': 'Erreur de montant'}).status_code, 403)  # caissier
        self.assertEqual(self.appel('post', chemin, {'motif': ''}, 'ComptableFinancier').status_code, 400)
        r = self.appel('post', chemin, {'motif': 'Erreur de montant'}, 'ComptableFinancier')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()['numero'], r.json()['est_annulee']), (recu['numero'], True))
        facture.refresh_from_db()
        self.assertEqual((facture.solde, facture.statut), (10000, 'non_reglee'))
        self.assertEqual((self.solde('571'), self.solde('411')), (0, 10000))
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 50000)
        self.assertEqual(self.appel('post', chemin, {'motif': 'Encore une fois'}, 'Admin').status_code, 400)
        nouveau = self.encaisser(facture, 10000).json()['recu']
        self.assertEqual(nouveau['numero'], f'REC-{ANNEE}-000002')  # jamais réutilisé
        self.assertEquilibre()

    def test_ecriture_d_un_recu_ne_se_contre_passe_pas_seule(self):
        recu = self.encaisser(self.facture(), 10000).json()['recu']
        ecriture = EcritureComptable.objects.get(quittance_id=recu['id'])
        r = self.appel('post', f'ecritures/{ecriture.id}/contre-passer/', {'motif': 'Erreur de saisie'},
                       'ComptableFinancier')
        self.assertEqual(r.status_code, 400)
        self.assertIn("annulation du reçu", r.json()['error'])

    def test_montants_invalides(self):
        facture = self.facture()
        for montant in (0, -500, 100.5, 'abc', None, 'NaN', 'Infinity'):
            self.assertEqual(self.encaisser(facture, montant).status_code, 400, montant)

    def test_facture_et_encaissement_refuses_ensemble(self):
        r = self.appel('post', 'factures-patient/', {
            'patient_id': PATIENT, 'lignes': [{'libelle': 'Consultation', 'montant': 5000}],
            'encaissement': {'montant': 9000, 'mode_paiement': 'especes'}})
        self.assertEqual(r.status_code, 400)
        self.assertEqual((FacturePatient.objects.count(), EcritureComptable.objects.count()), (0, 0))

    def test_quittance_sans_facture_recoit_aussi_un_numero_de_recu(self):
        r = self.appel('post', 'quittances/', {'montant': 3000, 'motif': 'Carnet', 'type_recette': 'autre',
                                               'mode_paiement': 'especes', 'est_validee': True})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['numero_recu'], f'REC-{ANNEE}-000001')
        r = self.appel('post', 'quittances/', {'montant': -3000, 'motif': 'Carnet', 'type_recette': 'autre',
                                               'mode_paiement': 'especes'})
        self.assertEqual(r.status_code, 400)

    def test_quittance_en_attente_validee_plus_tard(self):
        q = self.appel('post', 'quittances/', {'montant': 3000, 'motif': 'Carnet', 'type_recette': 'autre',
                                               'mode_paiement': 'especes'}).json()
        self.assertIsNone(q['numero_recu'])
        self.assertEqual(self.appel('patch', f"quittances/{q['id']}/", {'est_validee': True}).status_code, 400)
        self.assertEqual(self.appel('patch', f"quittances/{q['id']}/", {'montant': 3500}).status_code, 200)
        self.assertEqual(self.appel('post', f"quittances/{q['id']}/valider/").json()['numero_recu'],
                         f'REC-{ANNEE}-000001')
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 53500)

    def test_details_du_mode_de_paiement(self):
        r = self.encaisser(self.facture(), 10000, mode_paiement='cheque', cheque_numero='778', cheque_banque='BICEC',
                           cheque_titulaire='P. Bella')
        self.assertEqual(r.status_code, 201, r.content)
        q = Quittance.objects.get()
        self.assertEqual((q.cheque.numero, q.journal.code), ('778', 'JB'))
        self.assertEqual(self.solde('521'), 10000)
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 50000)  # un chèque n'est pas de l'argent liquide


class ReglementsTests(BaseCaisse, TestCase):
    """2.2"""

    def test_aucun_versement_partiel(self):
        facture = self.facture(30000)
        for mode in ('especes', 'mobile_money', 'virement'):
            r = self.encaisser(facture, 12000, mode_paiement=mode)
            self.assertEqual((r.status_code, r.json()['code']), (400, 'PAIEMENT_PARTIEL_REFUSE'))
        # Avec la facture : ni facture, ni reçu si le montant est incomplet.
        r = self.appel('post', 'factures-patient/', {
            'patient_id': PATIENT, 'lignes': [{'libelle': 'Soin', 'montant': 5000}],
            'encaissement': {'montant': 1000, 'mode_paiement': 'especes'}})
        self.assertEqual(r.json()['code'], 'PAIEMENT_PARTIEL_REFUSE')
        self.assertEqual((FacturePatient.objects.count(), Quittance.objects.count()), (1, 0))
        r = self.encaisser(facture, 30000).json()['facture']
        self.assertEqual((Decimal(r['solde']), r['statut']), (0, 'soldee'))
        r = self.encaisser(facture, 1)
        self.assertEqual((r.status_code, r.json()['code']), (400, 'FACTURE_SOLDEE'))
        self.assertEqual(self.solde('411'), 0)

    def test_le_caissier_cree_une_facture_avec_tous_ses_renseignements(self):
        demain = (timezone.localdate() + timedelta(days=1)).isoformat()
        renseignements = {
            'service': 'Chirurgie', 'prescripteur': 'Dr Mbarga', 'payeur': 'Paul Bella',
            'payeur_telephone': '690000000', 'assureur': 'Assurance A', 'numero_police': 'P-12',
            'date_echeance': demain, 'observations': 'Règlement en fin de mois'}
        r = self.appel('post', 'factures-patient/', {
            'patient_id': PATIENT, 'patient_nom': 'Amina Bella', 'motif': 'Petite chirurgie', **renseignements,
            'lignes': [{'libelle': 'Pansement', 'type_recette': 'chirurgie', 'quantite': 3, 'prix_unitaire': 1500},
                       {'libelle': 'Consultation', 'type_recette': 'consultation', 'montant': 5000}]})
        self.assertEqual(r.status_code, 201, r.content)
        facture = r.json()['facture']
        self.assertEqual({c: facture[c] for c in renseignements}, renseignements)
        self.assertEqual(Decimal(facture['montant_total']), 9500)
        self.assertEqual([(l['quantite'], l['prix_unitaire'], l['montant']) for l in facture['lignes']],
                         [(3, 1500, 4500), (1, 5000, 5000)])
        self.assertEquilibre()
        # Sans autre précision, le reçu est au nom du payeur de la facture.
        recu = self.encaisser(FacturePatient.objects.get(), 9500).json()['recu']
        self.assertEqual(recu['payeur'], 'Paul Bella')

    def test_facture_aux_renseignements_invalides_refusee(self):
        hier = (timezone.localdate() - timedelta(days=1)).isoformat()
        for plus, ligne, code in (
                ({'date_echeance': hier}, {}, 'ECHEANCE_INVALIDE'), ({'date_echeance': 'bientôt'}, {}, 'ECHEANCE_INVALIDE'),
                ({'service': 'x' * 101}, {}, 'CHAMP_TROP_LONG'), ({}, {'quantite': 0}, 'QUANTITE_INVALIDE'),
                ({}, {'quantite': 1.5}, 'QUANTITE_INVALIDE'), ({}, {'prix_unitaire': -5}, 'MONTANT_INVALIDE')):
            r = self.appel('post', 'factures-patient/', {
                'patient_id': PATIENT, **plus,
                'lignes': [{'libelle': 'Soin', 'quantite': 1, 'prix_unitaire': 100, **ligne}]})
            self.assertEqual((r.status_code, r.json()['code']), (400, code), (plus, ligne))
        self.assertEqual(FacturePatient.objects.count(), 0)

    def test_acte_facture_une_seule_fois(self):
        self.facture(prestation=EXAMEN)
        r = self.appel('post', 'factures-patient/', {
            'patient_id': PATIENT, 'lignes': [{'prestation': EXAMEN, 'libelle': 'NFS', 'montant': 10000}]})
        self.assertEqual((r.status_code, r.json()['code']), (400, 'ACTE_DEJA_FACTURE'))
        self.assertEqual(SequencePieceCaisse.objects.get(type_piece='FAC').dernier_numero, 1)  # pas de trou

    def test_actes_annonces_payes_seulement_quand_la_facture_est_soldee(self):
        facture = self.facture(10000, prestation=VISITE)
        self.encaisser(facture, 4000, mode_paiement='assurance')
        self.assertFalse(MessageSortant.objects.exists())
        self.encaisser(facture, 6000)
        self.assertEqual(MessageSortant.objects.get().charge['prestations'], [VISITE])

    def test_fiche_patient_suit_la_facture(self):
        from apps.integration.medical_client import _etat_paiements
        acte = {'id': EXAMEN, 'montant': 10000, 'date_tri': '2026-01-01'}
        facture = self.facture(10000, prestation=EXAMEN)
        self.encaisser(facture, 4000, mode_paiement='assurance')
        actes, a_payer, reste = _etat_paiements(PATIENT, [acte])
        self.assertEqual((actes[0]['statut_encaissement'], a_payer, reste), ('facture', [], 6000))
        self.encaisser(facture, 6000)
        actes, _, reste = _etat_paiements(PATIENT, [acte])
        self.assertEqual((actes[0]['statut_encaissement'], reste), ('paye', 0))
        # Facture annulée : l'acte redevient à facturer, même noté payé par le suivi médical.
        self.appel('post', f'factures-patient/{facture.id}/avoir/', {'motif': 'Mauvais patient'}, 'ComptableFinancier')
        actes, a_payer, reste = _etat_paiements(PATIENT, [{**acte, 'paye_hors_quittance': True}])
        self.assertEqual((actes[0]['statut_encaissement'], reste), ('impaye', 10000))

    def test_consultation_expiree_facturee_a_nouveau(self):
        """Paiement expiré avant la consultation : une nouvelle facture, une seule, et un nouveau reçu."""
        from apps.integration import medical_client as mc
        ident = VISITE.partition('-')[2]
        visite = {'id': ident, 'patient': PATIENT, 'statut': 'EN_COURS', 'paiement_valide': True,
                  'etape_parcours': 'EN_ATTENTE_MEDECIN', 'date_heure': '2026-01-01', 'reglages': {}}
        snapshot = {'consultation_to_patient': {}, 'consultation_meta': {}, 'examens': [], 'visites': [visite],
                    'hospitalisations': [], 'medicaments': [], 'prescriptions': [], 'visite_dates': {}, 'salles': {}}

        def etat():
            actes, _, reste = mc._etat_paiements(PATIENT, mc._collect_patient_prestations(PATIENT, snapshot))
            return actes[0]['statut_encaissement'], reste

        def refacturer():
            return self.appel('post', 'factures-patient/', {'patient_id': PATIENT, 'lignes': [
                {'prestation': VISITE, 'libelle': 'Consultation', 'montant': 10000, 'type_recette': 'consultation'}]})

        with patch.object(mc, '_fetch_medical_snapshot', return_value=snapshot) as lecture, \
                patch.object(mc, '_tarif_consultation', return_value=10000):
            premiere = self.facture(10000, prestation=VISITE)
            lecture.assert_not_called()  # premier paiement : aucun appel de plus au suivi médical
            recu = self.encaisser(premiere, 10000).json()['recu']
            # Paiement encore valable : l'acte reste facturé une seule fois.
            self.assertEqual((etat(), refacturer().json()['code']), (('paye', 0), 'ACTE_DEJA_FACTURE'))

            maintenant = timezone.now()
            Quittance.objects.filter(pk=recu['id']).update(date_validation=maintenant - timedelta(days=15))
            visite.update(etape_parcours='PAIEMENT_EXPIRE', paiement_expire_le=(maintenant - timedelta(days=1)).isoformat())
            self.assertEqual(etat(), ('impaye', 10000))

            # Nouvelle facture : la dette n'est comptée qu'une fois et l'acte ne se facture pas une 3e fois.
            r = refacturer()
            self.assertEqual(r.status_code, 201, r.content)
            seconde = FacturePatient.objects.get(pk=r.json()['facture']['id'])
            self.assertEqual((etat(), refacturer().json()['code']), (('facture', 10000), 'ACTE_DEJA_FACTURE'))

            # Payée : un message au nouveau numéro part au suivi médical, qui prolonge la visite.
            second_recu = self.encaisser(seconde, 10000).json()['recu']
            self.assertEqual((etat(), refacturer().json()['code']), (('paye', 0), 'ACTE_DEJA_FACTURE'))
            self.assertEqual(sorted(m.charge['quittance_id'] for m in MessageSortant.objects.all()),
                             sorted([str(recu['id']), str(second_recu['id'])]))

            # Reçu du renouvellement annulé : il est dû de nouveau, sur sa facture.
            self.appel('post', f"quittances/{second_recu['id']}/annuler/", {'motif': 'Erreur de caisse'}, 'ComptableFinancier')
            self.assertEqual(etat(), ('facture', 10000))
            # Facture du renouvellement annulée par avoir : l'ancienne ne paie toujours rien.
            self.appel('post', f'factures-patient/{seconde.id}/avoir/', {'motif': 'Mauvais montant'}, 'ComptableFinancier')
            self.assertEqual(etat(), ('impaye', 10000))
            self.assertEqual(refacturer().status_code, 201)
        self.assertEquilibre()

    def test_assurance_ne_regle_que_sa_part(self):
        facture = self.facture(10001)
        r = self.encaisser(facture, 10001, mode_paiement='assurance', taux_couverture=80).json()
        self.assertEqual((Decimal(r['recu']['montant']), Decimal(r['facture']['solde'])), (8001, 2000))
        self.assertEqual(self.encaisser(facture, 2000).json()['facture']['statut'], 'soldee')
        self.assertEqual(self.encaisser(self.facture(), 100, mode_paiement='assurance', taux_couverture=150).status_code, 400)
        self.reglages['assurance.active'] = False
        self.assertEqual(self.encaisser(self.facture(), 100, mode_paiement='assurance').json()['code'], 'ASSURANCE_INACTIVE')

    def test_compte_de_produit_parametrable_par_type(self):
        ParametreCompte.objects.create(cle='produits_pharmacie', compte=self.comptes['707'])
        facture = self.facture(4000, type_recette='pharmacie')
        self.assertEqual(self.lignes(facture_patient_id=facture.id)[1], {('411', 'D'): 4000, ('707', 'C'): 4000})

    def test_deux_exercices_ouverts_en_janvier(self):
        from datetime import date
        ExerciceComptable.objects.create(annee=ANNEE + 1, date_debut=date(ANNEE + 1, 1, 1),
                                         date_fin=date(ANNEE + 1, 12, 31), statut='ouvert')
        self.assertEqual(self.facture().numero, f'FAC-{ANNEE}-000001')
        r = self.appel('post', 'quittances/', {'montant': 3000, 'motif': 'Carnet', 'type_recette': 'autre',
                                               'mode_paiement': 'especes', 'est_validee': True})
        self.assertEqual((r.status_code, r.json()['exercice']), (201, self.exercice.id))


class AvoirTests(BaseCaisse, TestCase):
    """2.3"""

    def avoir(self, facture, role='ComptableFinancier', **corps):
        return self.appel('post', f'factures-patient/{facture.id}/avoir/', {'motif': 'Examen non réalisé', **corps}, role)

    def test_avoir_partiel(self):
        """Exemple chiffré : 20 000, 5 000 payés par l'assurance, avoir de 8 000 → reste 7 000."""
        facture = self.facture(20000)
        self.encaisser(facture, 5000, mode_paiement='assurance')
        r = self.avoir(facture, montant=8000)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['avoir']['numero'], f'AV-{ANNEE}-000001')
        self.assertEqual((Decimal(r.json()['facture']['solde']), r.json()['facture']['statut']),
                         (7000, 'partiellement_reglee'))
        ecriture, lignes = self.lignes(avoir_id=r.json()['avoir']['id'])
        self.assertEqual((ecriture.journal.code, lignes), ('JV', {('706', 'D'): 8000, ('411', 'C'): 8000}))
        self.assertEqual(self.solde('411'), 12000)  # 7 000 dus par le patient, 5 000 par l'assureur
        historique = self.appel('get', f'factures-patient/{facture.id}/historique/').json()['historique']
        self.assertEqual([(h['type'], Decimal(h['solde_apres'])) for h in historique],
                         [('facture', 20000), ('reglement', 15000), ('avoir', 7000)])

    def test_avoir_total_annule_le_solde_et_libere_les_actes(self):
        facture = self.facture(20000, prestation=EXAMEN)
        r = self.avoir(facture).json()['facture']
        self.assertEqual((Decimal(r['solde']), r['est_annulee']), (0, True))
        self.assertEqual(self.avoir(facture).json()['code'], 'FACTURE_ANNULEE')
        self.facture(15000, prestation=EXAMEN)
        self.assertFalse(MessageSortant.objects.exists())

    def test_avoir_superieur_a_la_facture_refuse(self):
        facture = self.facture(20000)
        self.assertEqual(self.avoir(facture, montant=20001).json()['code'], 'AVOIR_TROP_ELEVE')
        self.avoir(facture, montant=15000)
        self.assertEqual(self.avoir(facture, montant=5001).json()['code'], 'AVOIR_TROP_ELEVE')

    def test_motif_et_role_exiges(self):
        facture = self.facture()
        self.assertEqual(self.avoir(facture, motif=' ').json()['code'], 'MOTIF_REQUIS')
        self.assertEqual(self.avoir(facture, role='Caissier').status_code, 403)
        self.assertEqual(AvoirPatient.objects.count(), 0)

    def test_avoir_sur_facture_payee_signale_un_trop_percu(self):
        facture = self.facture(20000)
        self.encaisser(facture, 20000)
        r = self.avoir(facture, montant=8000).json()['facture']
        self.assertEqual((Decimal(r['reste_du']), Decimal(r['trop_percu'])), (0, 8000))

    def test_avoirs_successifs_reprennent_exactement_les_comptes(self):
        ParametreCompte.objects.create(cle='produits_pharmacie', compte=self.comptes['707'])
        r = self.appel('post', 'factures-patient/', {'patient_id': PATIENT, 'lignes': [
            {'libelle': 'Consultation', 'montant': 3333, 'type_recette': 'consultation'},
            {'libelle': 'Sirop', 'montant': 6667, 'type_recette': 'pharmacie'}]})
        facture = FacturePatient.objects.get(pk=r.json()['facture']['id'])
        for montant in (1, 1, 777, None):
            self.assertEqual(self.avoir(facture, montant=montant).status_code, 201)
        self.assertEqual([self.solde(c) for c in ('706', '707', '411')], [0, 0, 0])


class ClotureTests(BaseCaisse, TestCase):
    """2.4"""

    def fermer(self, caisse=None, **corps):
        return self.appel('patch', f'caisse-journaliere/{(caisse or self.caisse).id}/fermer/', corps)

    def ouvrir(self, **corps):
        return self.appel('post', 'caisse-journaliere/ouvrir/', corps)

    def journee(self):
        """Ouverture 50 000, encaissements 200 000, décaissements 30 000."""
        self.encaisser(self.facture(200000), 200000)
        r = self.appel('post', 'depenses-menues/', {'caisse': self.caisse.id, 'montant': 30000, 'motif': 'Carburant'}, 'ComptableFinancier')
        self.assertEqual(r.status_code, 201, r.content)

    def test_solde_theorique_et_ecart_comptabilise(self):
        """Exemple chiffré : théorique 220 000, compté 219 000, écart −1 000."""
        self.journee()
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 220000)
        r = self.fermer(solde_physique=219000)
        self.assertEqual((r.status_code, r.json()['code']), (400, 'ECART_A_JUSTIFIER'))
        r = self.fermer(solde_physique=219000, motif_ecart='Erreur de rendu de monnaie')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((Decimal(r.json()['ecart']), r.json()['statut']), (-1000, 'fermee'))
        self.assertEqual(self.lignes(caisse_id=self.caisse.id)[1], {('658', 'D'): 1000, ('571', 'C'): 1000})
        self.assertTrue(AuditLog.objects.filter(module='caisse', action='cloture',
                                                description__contains='rendu de monnaie').exists())

    def test_excedent_de_caisse(self):
        self.fermer(solde_physique=50500, motif_ecart='Monnaie non rendue')
        self.assertEqual(self.lignes(caisse_id=self.caisse.id)[1], {('571', 'D'): 500, ('758', 'C'): 500})

    def test_cloture_sans_comptage_refusee(self):
        for corps in ({}, {'solde_physique': ''}, {'solde_physique': 'abc'}, {'solde_physique': -1}):
            self.assertEqual(self.fermer(**corps).status_code, 400)
        self.caisse.refresh_from_db()
        self.assertEqual(self.caisse.statut, 'ouverte')

    def test_caisse_cloturee_refuse_toute_operation(self):
        facture = self.facture()
        attente = self.appel('post', 'quittances/', {'montant': 3000, 'motif': 'Carnet', 'type_recette': 'autre',
                                                     'mode_paiement': 'especes'}).json()
        self.assertEqual(self.fermer(solde_physique=50000).status_code, 200)
        self.assertEqual(self.encaisser(facture, 10000).json()['code'], 'CAISSE_FERMEE')
        self.assertEqual(self.appel('post', f"quittances/{attente['id']}/valider/").json()['code'], 'CAISSE_FERMEE')
        r = self.appel('post', 'depenses-menues/', {'caisse': self.caisse.id, 'montant': 100, 'motif': 'Taxi'}, 'ComptableFinancier')
        self.assertEqual((r.status_code, r.json()['code'], DepenseMenue.objects.count()), (400, 'CAISSE_FERMEE', 0))
        self.assertEqual(self.appel('patch', f'caisse-journaliere/{self.caisse.id}/', {'statut': 'ouverte'}).status_code, 405)
        self.assertEqual(self.appel('delete', f'caisse-journaliere/{self.caisse.id}/').status_code, 405)
        self.assertEqual(self.fermer(solde_physique=50000).status_code, 400)

    def test_nouvelle_caisse_standard_le_meme_jour(self):
        """La caisse clôturée reste verrouillée ; une nouvelle prend la suite le même jour."""
        CaisseJournaliere.objects.all().delete()
        self.assertEqual(self.ouvrir(solde_ouverture=50000).status_code, 201)
        matin = CaisseJournaliere.objects.get()
        self.encaisser(self.facture(200000), 200000)
        self.assertEqual(self.fermer(matin, solde_physique=250000).status_code, 200)
        r = self.ouvrir()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIn('ouverture n° 2', r.json()['libelle_periode'])
        # Les reçus du matin ne comptent qu'une fois (avant : 450 000).
        self.encaisser(self.facture(1000), 1000)
        self.assertEqual(CaisseJournaliere.get_ouverte().recalculer_solde_theorique(), 251000)
        matin.refresh_from_db()
        self.assertEqual((matin.statut, matin.recalculer_solde_theorique()), ('fermee', 250000))

    def test_anciens_recus_sans_caisse_non_comptes_deux_fois(self):
        Quittance.objects.create(montant=9000, motif='Ancien', type_recette='autre', mode_paiement='especes',
                                 est_validee=True)
        self.caisse.periode_debut = timezone.now() - timedelta(hours=5)
        self.caisse.save()
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 59000)
        self.fermer(solde_physique=59000)
        suivante = CaisseJournaliere.objects.create(date=timezone.localdate(), solde_ouverture=59000,
                                                    periode_debut=timezone.now() - timedelta(hours=5))
        self.assertEqual(suivante.recalculer_solde_theorique(), 59000)

    def test_recu_d_une_caisse_cloturee_rendu_par_la_caisse_du_jour(self):
        recu = self.encaisser(self.facture(), 10000).json()['recu']
        hier = timezone.localdate() - timedelta(days=1)
        self.assertEqual(self.fermer(solde_physique=60000).status_code, 200)
        corps, chemin = {'motif': 'Patient remboursé'}, f"quittances/{recu['id']}/annuler/"
        self.assertEqual(self.appel('post', chemin, corps, 'ComptableFinancier').json()['code'], 'CAISSE_FERMEE')
        CaisseJournaliere.objects.filter(pk=self.caisse.pk).update(date=hier)
        self.assertEqual(self.ouvrir().status_code, 201)
        self.assertEqual(self.appel('post', chemin, corps, 'ComptableFinancier').status_code, 200)
        self.assertEqual(CaisseJournaliere.get_ouverte().recalculer_solde_theorique(), 50000)
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 60000)  # la caisse clôturée ne bouge plus

    def test_le_caissier_n_enregistre_aucune_depense(self):
        r = self.appel('post', 'depenses-menues/', {'caisse': self.caisse.id, 'montant': 100, 'motif': 'Taxi'}, 'Caissier')
        self.assertEqual((r.status_code, DepenseMenue.objects.count()), (403, 0))
        self.assertEqual(self.appel('get', 'depenses-menues/').status_code, 200)

    def test_sortie_superieure_au_contenu_refusee(self):
        r = self.appel('post', 'depenses-menues/', {'caisse': self.caisse.id, 'montant': 50001, 'motif': 'Achat'}, 'ComptableFinancier')
        self.assertEqual(r.json()['code'], 'CAISSE_INSUFFISANTE')

    def executer(self, op, mot_de_passe='bon', role='ComptableFinancier', verification=None):
        """`verification` : réponse simulée du service du personnel (vrai, faux ou exception)."""
        self.client._credentials['HTTP_X_USER_EMAIL'] = 'i.njoya@hopital.test'
        with patch('apps.integration.identite.mot_de_passe_correct',
                   side_effect=verification or (lambda u, m: m == 'bon')):
            return self.appel('patch', f'ordres-paiement/{op.id}/executer/', {'mot_de_passe': mot_de_passe}, role)

    def test_decaissement_signe_par_le_mot_de_passe(self):
        from apps.integration.identite import VerificationImpossible
        op = OrdrePaiement.objects.create(type_sortie='charge', montant=20000, mode_paiement='caisse',
                                          statut='approuve_directeur', beneficiaire='Entretien')
        self.assertEqual(self.executer(op, '').json()['code'], 'MOT_DE_PASSE_REQUIS')
        self.appel('patch', f'ordres-paiement/{op.id}/', {'statut': 'execute'}, 'ComptableFinancier')  # sans effet
        r = self.executer(op, verification=VerificationImpossible)
        self.assertEqual((r.status_code, r.json()['code']), (503, 'VERIFICATION_IMPOSSIBLE'))
        for _ in range(5):
            r = self.executer(op, 'faux')
            self.assertEqual((r.status_code, r.json()['code']), (400, 'MOT_DE_PASSE_INCORRECT'))
        r = self.executer(op)  # même bon, après cinq erreurs
        self.assertEqual((r.status_code, r.json()['code']), (429, 'TROP_D_ESSAIS'))
        op.refresh_from_db()
        self.assertEqual((op.statut, self.caisse.recalculer_solde_theorique()), ('approuve_directeur', 50000))
        essais = AuditLog.objects.filter(action='refus')
        self.assertEqual(essais.count(), 5)
        self.assertNotIn('faux', str(list(essais.values())))
        essais.update(date_action=timezone.now() - timedelta(minutes=16))
        self.assertEqual(self.executer(op).status_code, 200)

    def test_ordre_de_paiement_en_especes_sort_de_la_caisse(self):
        op = OrdrePaiement.objects.create(type_sortie='charge', montant=20000, mode_paiement='caisse',
                                          statut='approuve_directeur', beneficiaire='Entretien')
        gros = OrdrePaiement.objects.create(type_sortie='charge', montant=90000, mode_paiement='caisse',
                                            statut='approuve_directeur', beneficiaire='Travaux')
        self.assertEqual(self.executer(op, role='Caissier').status_code, 403)  # le caissier ne décaisse pas
        self.assertEqual(self.executer(op).status_code, 200)
        self.assertEqual(self.caisse.recalculer_solde_theorique(), 30000)
        self.assertEqual(self.executer(gros).json()['code'], 'CAISSE_INSUFFISANTE')
        gros.refresh_from_db()
        self.assertEqual(gros.statut, 'approuve_directeur')

    def test_vidage_de_la_demonstration(self):
        from io import StringIO
        from django.core.management import get_commands, load_command_class
        facture = self.facture(20000)
        self.encaisser(facture, 5000, mode_paiement='assurance')
        self.appel('post', f'factures-patient/{facture.id}/avoir/', {'motif': 'Erreur de tarif'}, 'Admin')
        OrdrePaiement.objects.create(type_sortie='charge', montant=1, mode_paiement='caisse', caisse=self.caisse)
        commande = load_command_class(get_commands()['seed_demo'], 'seed_demo')
        commande.stdout = StringIO()
        commande._flush_all()
        self.assertEqual((FacturePatient.objects.count(), CaisseJournaliere.objects.count()), (0, 0))


class MotDePasseTests(SimpleTestCase):
    def test_reponses_du_service_du_personnel(self):
        import io
        from urllib.error import HTTPError, URLError
        from apps.integration import identite
        from config.authentication import GatewayUser
        agent = GatewayUser('a1', ['ComptableFinancier'], 't1', 'a@hopital.test')
        cible = 'apps.integration.identite.urlopen'
        for compte, attendu in ((b'{"id": "a1"}', True), (b'{"id": "autre"}', False)):
            with patch(cible, return_value=io.BytesIO(compte)) as appel:
                self.assertIs(identite.mot_de_passe_correct(agent, 'x'), attendu)
            self.assertIn(b'"tenant_id": "t1"', appel.call_args.args[0].data)
        with patch(cible, side_effect=HTTPError('', 401, '', {}, None)):
            self.assertFalse(identite.mot_de_passe_correct(agent, 'x'))
        for panne in (HTTPError('', 503, '', {}, None), URLError('panne')):
            with patch(cible, side_effect=panne), self.assertRaises(identite.VerificationImpossible):
                identite.mot_de_passe_correct(agent, 'x')


class ListePatientsTests(BaseCaisse, TestCase):
    CHEMIN = 'caissier/patients/'

    def test_liste_et_recherche_avec_le_reste_du(self):
        self.encaisser(self.facture(10000), 4000, mode_paiement='assurance')
        self.facture(500)
        reponse = {'count': 41, 'next': 'x', 'results': [
            {'id': PATIENT, 'nom': 'Bella', 'prenom': 'Amina', 'matricule': 'P1', 'date_naissance': '1990-01-01'}]}
        with patch('apps.integration.medical_client._get', return_value=reponse) as medical:
            r = self.appel('get', self.CHEMIN + '?q=bella&page=2').json()
        self.assertIn('page=2&page_size=20&search=bella', medical.call_args.args[0])
        self.assertEqual((r['count'], r['page'], r['complet']), (41, 2, True))
        self.assertEqual((r['data'][0]['nb_factures_dues'], r['data'][0]['reste_du_factures']), (2, 6500))
        self.assertEqual(self.appel('get', 'caissier/rapport-caisse/').json()['kpis']['creances_clients'], 6500)

    def test_a_encaisser_comprend_les_restes_dus(self):
        self.encaisser(self.facture(10000), 4000, mode_paiement='assurance')
        chemin = 'caissier/patients-en-attente/'
        with patch('apps.caisse.views.caissier_views.fetch_patients_en_attente', return_value=[]):
            r = self.appel('get', chemin + '?avec_restes_dus=1').json()['data']
            self.assertEqual(self.appel('get', chemin).json()['data'], [])  # la réception garde sa liste
        self.assertEqual([(p['id'], p['montant_restant_total']) for p in r], [(PATIENT, 6000)])
        with patch('apps.caisse.views.caissier_views.fetch_patients_en_attente', return_value=[{'id': PATIENT}]):
            self.assertEqual(self.appel('get', chemin + '?avec_restes_dus=1').json()['count'], 1)  # pas de doublon

    def test_suivi_medical_injoignable(self):
        from apps.messaging.patient_cache import PatientCache
        PatientCache.objects.create(patient_id=PATIENT, nom='Bella', prenom='Amina')
        PatientCache.objects.create(patient_id='autre', nom='Talla')
        with patch('apps.integration.medical_client._get', return_value=None):
            r = self.appel('get', self.CHEMIN + '?q=bel&page=abc').json()
        self.assertEqual((r['count'], r['complet'], r['data'][0]['nom']), (1, False, 'Bella'))


@skipUnless(connection.vendor == 'postgresql', 'Verrou de ligne réel : à lancer sur PostgreSQL.')
class OperationsSimultaneesTests(BaseCaisse, TransactionTestCase):
    """Plusieurs postes à la fois : ni règlement en trop, ni numéro en double, ni trou."""

    def test_reglements_et_factures_simultanes(self):
        facture = self.facture(30000)
        depart, refus, erreurs = threading.Barrier(12), [], []

        def lancer(operation):
            jeton = set_tenant_context(ETABLISSEMENT_TEST)
            try:
                depart.wait()
                operation()
            except facturation.OperationRefusee as exc:
                refus.append(exc.code_metier)
            except Exception as exc:  # noqa: BLE001 — remonté par l'assertion ci-dessous
                erreurs.append(repr(exc))
            finally:
                reset_tenant_context(jeton)
                connection.close()

        def regler():
            facturation.encaisser(facture, montant=30000)

        def facturer_le_meme_acte():
            facturation.facturer(patient_id=PATIENT, lignes=[{'prestation': EXAMEN, 'libelle': 'NFS', 'montant': 4000}])

        fils = [threading.Thread(target=lancer, args=(o,)) for o in [regler] * 6 + [facturer_le_meme_acte] * 6]
        for f in fils:
            f.start()
        for f in fils:
            f.join()

        self.assertEqual(erreurs, [])
        facture.refresh_from_db()
        self.assertEqual((facture.solde, facture.reglements.count()), (0, 1))
        self.assertEqual(sorted(refus), ['ACTE_DEJA_FACTURE'] * 5 + ['FACTURE_SOLDEE'] * 5)
        self.assertEqual(Quittance.objects.get().numero_recu, f'REC-{ANNEE}-000001')
        self.assertEqual(FacturePatient.objects.count(), 2)
        self.assertEqual(SequencePieceCaisse.objects.get(type_piece='FAC').dernier_numero, 2)
        self.assertEquilibre()
