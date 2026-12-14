"""Établissement de test : chaque test tourne DANS un établissement, comme en réalité.

Tout agent est rattaché à un établissement (besoin BF-33, règle RG-PI-01) :
le cas « aucun établissement » n'est qu'un état technique hérité du
développement. Ici, l'établissement de test est un vrai identifiant porté
par le contexte et par l'en-tête X-Tenant-ID (comme le fait la passerelle) ;
seule la base est simulée : le routeur envoie cet établissement vers la base
de test au lieu d'interroger le registre des établissements.
"""
from unittest.mock import patch

from core.tenant_routing.context import reset_tenant_context, set_tenant_context

ETABLISSEMENT_TEST = "5e7a1c00-0000-4000-8000-00000000e7ab"


def _base_de_test(tenant_id):
    if str(tenant_id) != ETABLISSEMENT_TEST:
        raise AssertionError(f"Établissement inattendu dans un test : {tenant_id}")
    return "default"


class DansUnEtablissementMixin:
    """Contexte = l'établissement de test ; ses données vont dans la base de test."""

    def setUp(self):
        self._routeur = patch("core.tenant_routing.router.ensure_connection_alias", side_effect=_base_de_test)
        self._routeur.start()
        self._jeton_contexte = set_tenant_context(ETABLISSEMENT_TEST)
        super().setUp()

    def tearDown(self):
        super().tearDown()
        reset_tenant_context(self._jeton_contexte)
        self._routeur.stop()
