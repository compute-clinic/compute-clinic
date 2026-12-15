"""Réglage « accueil.encaissement » : qui peut encaisser (quittances, caisse journalière)."""
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from config.permissions import PeutEncaisser


def requete(methode, *roles):
    r = MagicMock()
    r.method = methode
    r.user.roles = list(roles)
    return r


class QuiEncaisseTests(SimpleTestCase):
    def autorise(self, methode, roles, reglages=None):
        with patch('apps.integration.reglages.en_vigueur', return_value=reglages):
            return PeutEncaisser().has_permission(requete(methode, *roles), None)

    def test_la_caisse_encaisse(self):
        for role in ('Caissier', 'ComptableFinancier', 'Admin'):
            self.assertTrue(self.autorise('POST', [role], {'accueil.encaissement': 'caisse'}), role)

    def test_l_accueil_seulement_si_l_etablissement_le_fait_encaisser(self):
        self.assertFalse(self.autorise('POST', ['Receptionniste'], {'accueil.encaissement': 'caisse'}))
        self.assertTrue(self.autorise('POST', ['Receptionniste'], {'accueil.encaissement': 'accueil'}))
        self.assertTrue(self.autorise('POST', ['Receptionniste'], None))  # réglages illisibles : comme avant

    def test_un_soignant_n_encaisse_pas(self):
        self.assertFalse(self.autorise('POST', ['Medecin']))
        self.assertFalse(self.autorise('PATCH', ['Infirmiere']))

    def test_la_lecture_reste_ouverte(self):
        self.assertTrue(self.autorise('GET', ['Medecin']))
