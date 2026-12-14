"""Contexte « aucun établissement » pour les tests (base par défaut, sans registre)."""
from core.tenant_routing.context import reset_tenant_context, set_tenant_context


class SansEtablissementMixin:
    """Les modèles routés par établissement exigent un contexte : on fixe « aucun »
    (base par défaut), comme le font les tests de routage."""

    def setUp(self):
        self._jeton_contexte = set_tenant_context(None)
        super().setUp()

    def tearDown(self):
        super().tearDown()
        reset_tenant_context(self._jeton_contexte)


def contexte_sans_etablissement(_tenant_id):
    """Remplace set_tenant_context dans une vue interne : même effet, sans registre."""
    return set_tenant_context(None)
