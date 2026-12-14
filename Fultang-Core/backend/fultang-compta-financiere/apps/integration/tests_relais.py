"""Table d'envoi : la validation d'une quittance débloque la visite, sans perte ni doublon."""
import urllib.error
from unittest.mock import patch

from django.test import TestCase

from apps.caisse.models import MessageSortant, Quittance
from apps.integration import relais
from config.tenant_routing.context import reset_tenant_context, set_tenant_context

VISITE = '7b1d2f4e-0000-0000-0000-000000000001'
# Tout agent est rattaché à un établissement : les tests tournent dans un
# établissement de test (seule la base est simulée par le routeur).
ETABLISSEMENT_TEST = '5e7a1c00-0000-4000-8000-00000000e7ab'


def quittance(**kw):
    donnees = dict(montant=15000, motif='Consultation', type_recette='consultation', mode_paiement='especes',
                   est_validee=True, visite_id=VISITE, couvre_consultation=True)
    donnees.update(kw)
    return Quittance.objects.create(**donnees)


@patch.dict('os.environ', {'CONFIRMATION_PAIEMENT_SERVEUR': '1'})
class TableDEnvoiTests(TestCase):
    def setUp(self):
        self._routeur = patch('config.tenant_routing.router.ensure_connection_alias',
                              side_effect=lambda t: 'default' if str(t) == ETABLISSEMENT_TEST else 1 / 0)
        self._routeur.start()
        self._jeton = set_tenant_context(ETABLISSEMENT_TEST)

    def tearDown(self):
        reset_tenant_context(self._jeton)
        self._routeur.stop()

    def test_un_seul_message_par_quittance(self):
        q = quittance()
        with patch.object(relais, '_poster', return_value=200):
            relais.enfiler_paiement_visite(q)
            relais.enfiler_paiement_visite(q)
        self.assertEqual(MessageSortant.objects.count(), 1)
        m = MessageSortant.objects.get()
        self.assertEqual(m.charge['visite_id'], VISITE)
        self.assertEqual(m.charge['quittance_id'], str(q.id))

    def test_envoye_apres_la_validation(self):
        q = quittance()
        with patch.object(relais, '_poster', return_value=200) as poster:
            with self.captureOnCommitCallbacks(execute=True):
                relais.enfiler_paiement_visite(q)
        self.assertEqual(MessageSortant.objects.get().statut, MessageSortant.ENVOYE)
        url, corps, etablissement = poster.call_args.args
        self.assertIn(f'/internal/visites/{VISITE}/paiement-confirme/', url)
        self.assertEqual(etablissement, ETABLISSEMENT_TEST)
        self.assertEqual(corps, {'quittance_id': str(q.id)})

    def test_coupure_puis_rattrapage(self):
        q = quittance()
        with patch.object(relais, '_poster', side_effect=urllib.error.URLError('coupure')):
            with self.captureOnCommitCallbacks(execute=True):
                relais.enfiler_paiement_visite(q)
        m = MessageSortant.objects.get()
        self.assertEqual((m.statut, m.essais), (MessageSortant.EN_ATTENTE, 1))
        with patch.object(relais, '_poster', return_value=200):
            envoyes, restants = relais.relayer_en_attente()
        self.assertEqual((envoyes, restants), (1, 0))
        self.assertEqual(MessageSortant.objects.get().statut, MessageSortant.ENVOYE)

    def test_visite_introuvable_abandonnee(self):
        q = quittance()
        erreur = urllib.error.HTTPError('http://x', 404, 'absente', {}, None)
        with patch.object(relais, '_poster', side_effect=erreur):
            with self.captureOnCommitCallbacks(execute=True):
                relais.enfiler_paiement_visite(q)
        self.assertEqual(MessageSortant.objects.get().statut, MessageSortant.ABANDONNE)

    def test_consultation_et_examen_payes_ensemble_debloquent_la_visite(self):
        # Avant : le type « laboratoire » empêchait la confirmation de la visite.
        q = quittance(type_recette='laboratoire', couvre_consultation=True)
        with patch.object(relais, '_poster', return_value=200):
            self.assertIsNotNone(relais.enfiler_paiement_visite(q))

    def test_rien_a_envoyer(self):
        for q in (quittance(couvre_consultation=False), quittance(visite_id=None), quittance(est_validee=False)):
            self.assertIsNone(relais.enfiler_paiement_visite(q))
        self.assertEqual(MessageSortant.objects.count(), 0)

    @patch.dict('os.environ', {'CONFIRMATION_PAIEMENT_SERVEUR': '0'})
    def test_drapeau_coupe(self):
        self.assertIsNone(relais.enfiler_paiement_visite(quittance()))
