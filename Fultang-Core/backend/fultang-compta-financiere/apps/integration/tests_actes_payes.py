"""Quittance qui nomme ses actes, état des paiements par acte, caisse de la veille à clôturer."""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from apps.caisse.models import CaisseJournaliere, MessageSortant, Quittance
from apps.caisse.serializers import QuittanceSerializer
from apps.integration import medical_client as mc
from apps.integration import relais
from config.tenant_routing.context import reset_tenant_context, set_tenant_context

ETABLISSEMENT_TEST = '5e7a1c00-0000-4000-8000-00000000e7ab'
VISITE = '7b1d2f4e-0000-0000-0000-000000000001'
EXAMEN = '7b1d2f4e-0000-0000-0000-000000000002'


class DansUnEtablissement(TestCase):
    def setUp(self):
        self._routeur = patch('config.tenant_routing.router.ensure_connection_alias',
                              side_effect=lambda t: 'default' if str(t) == ETABLISSEMENT_TEST else 1 / 0)
        self._routeur.start()
        self._jeton = set_tenant_context(ETABLISSEMENT_TEST)

    def tearDown(self):
        reset_tenant_context(self._jeton)
        self._routeur.stop()


@patch.dict('os.environ', {'CONFIRMATION_PAIEMENT_SERVEUR': '1'})
class QuittanceActesTests(DansUnEtablissement):
    def donnees(self, **kw):
        d = dict(montant='23000', motif='Consultation et NFS', type_recette='consultation', mode_paiement='especes',
                 est_validee=True, patient_id='p1', prestations=[f'visite-{VISITE}', f'examen-{EXAMEN}'])
        d.update(kw)
        return d

    def test_la_visite_payee_est_deduite_des_actes(self):
        s = QuittanceSerializer(data=self.donnees())
        self.assertTrue(s.is_valid(), s.errors)
        q = s.save()
        self.assertEqual((q.visite_id, q.couvre_consultation), (VISITE, True))

    def test_acte_mal_forme_refuse(self):
        s = QuittanceSerializer(data=self.donnees(prestations=['examen-pas-un-uuid']))
        self.assertFalse(s.is_valid())

    def test_un_message_actes_payes(self):
        q = QuittanceSerializer(data=self.donnees())
        q.is_valid(raise_exception=True)
        q = q.save()
        with patch.object(relais, '_poster', return_value=200) as poster:
            with self.captureOnCommitCallbacks(execute=True):
                relais.enfiler_paiements(q)
        m = MessageSortant.objects.get()
        self.assertEqual((m.type, m.statut), (relais.TYPE_PAIEMENT_ACTES, MessageSortant.ENVOYE))
        url, corps, etablissement = poster.call_args.args
        self.assertIn('/internal/actes/paiement-confirme/', url)
        self.assertEqual(corps['prestations'], [f'visite-{VISITE}', f'examen-{EXAMEN}'])
        self.assertEqual(etablissement, ETABLISSEMENT_TEST)


class EtatDesPaiementsTests(DansUnEtablissement):
    def actes(self):
        return [
            {'id': f'visite-{VISITE}', 'montant': 15000, 'date_tri': '2026-12-14T08:00'},
            {'id': f'examen-{EXAMEN}', 'montant': 8000, 'date_tri': '2026-12-14T09:00'},
        ]

    def test_seul_l_acte_nomme_est_paye(self):
        Quittance.objects.create(montant=Decimal('15000'), motif='Consultation', type_recette='consultation',
                                 mode_paiement='especes', est_validee=True, patient_id='p1',
                                 prestations=[f'visite-{VISITE}'])
        classes, a_payer, reste = mc._etat_paiements('p1', self.actes())
        self.assertEqual([a['id'] for a in a_payer], [f'examen-{EXAMEN}'])
        self.assertEqual(reste, 8000)

    def test_ancienne_quittance_sans_liste_garde_l_ancien_calcul(self):
        Quittance.objects.create(montant=Decimal('15000'), motif='Ancienne', type_recette='consultation',
                                 mode_paiement='especes', est_validee=True, patient_id='p1')
        _, a_payer, reste = mc._etat_paiements('p1', self.actes())
        self.assertEqual(reste, 8000)


class CaissePerimeeTests(DansUnEtablissement):
    def test_caisse_de_la_veille_perimee(self):
        hier = CaisseJournaliere(date=date.today() - timedelta(days=1))
        aujourd_hui = CaisseJournaliere(date=date.today())
        self.assertTrue(hier.est_perimee())
        self.assertFalse(aujourd_hui.est_perimee())


@patch('apps.integration.medical_client._tarif_consultation', return_value=10000)
class EntretienDesUrgencesTests(DansUnEtablissement):
    """Réglage « urgences.entretien_facture » (document de l'Axe 1), lu dans la copie de la visite."""

    def prestations(self, reglages, urgence=True):
        visite = {'id': 'v1', 'patient': 'p1', 'statut': 'EN_COURS', 'mode_urgence': urgence,
                  'motif_visite': 'Accident', 'reglages': reglages, 'date_heure': '2026-12-15T08:00:00Z'}
        snapshot = {'consultation_to_patient': {}, 'consultation_meta': {}, 'visite_dates': {}, 'examens': [],
                    'visites': [visite], 'hospitalisations': [], 'medicaments': [], 'prescriptions': []}
        return [p for p in mc._collect_patient_prestations('p1', snapshot) if p['type'] == 'visite']

    def test_entretien_facture_par_defaut(self, _t):
        self.assertEqual(self.prestations({})[0]['montant'], 10000)
        self.assertEqual(self.prestations({'urgences.entretien_facture': True})[0]['montant'], 10000)

    def test_entretien_non_facture_si_l_etablissement_le_regle(self, _t):
        p = self.prestations({'urgences.entretien_facture': False})[0]
        self.assertEqual(p['montant'], 0)
        self.assertIn('non facturé', p['libelle'])

    def test_hors_urgence_la_consultation_reste_due(self, _t):
        self.assertEqual(self.prestations({'urgences.entretien_facture': False}, urgence=False)[0]['montant'], 10000)
