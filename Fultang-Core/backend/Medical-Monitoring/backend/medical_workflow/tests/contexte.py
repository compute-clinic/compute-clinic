"""Établissement de test : chaque test tourne DANS un établissement, comme en réalité.

Tout agent est rattaché à un établissement (besoin BF-33, règle RG-PI-01) :
le cas « aucun établissement » n'est qu'un état technique hérité du
développement. Ici, l'établissement de test est un vrai identifiant porté
par le contexte et par l'en-tête X-Tenant-ID (comme le fait la passerelle) ;
seule la base est simulée : le routeur envoie cet établissement vers la base
de test au lieu d'interroger le registre des établissements.
"""
from unittest.mock import patch

from core.interne import routes
from core.tenant_routing.context import reset_tenant_context, set_tenant_context

ETABLISSEMENT_TEST = "5e7a1c00-0000-4000-8000-00000000e7ab"


SERVICE_ARRETE = "http://127.0.0.1:9"  # refusé tout de suite, sans attendre le réseau


def _base_de_test(tenant_id):
    if str(tenant_id) != ETABLISSEMENT_TEST:
        raise AssertionError(f"Établissement inattendu dans un test : {tenant_id}")
    return "default"


class DansUnEtablissementMixin:
    """Contexte = l'établissement de test ; ses données vont dans la base de test.

    Le contexte entoure le test entier (setUp, test, nettoyage) : chaque test réussit seul ou
    dans n'importe quel ordre, et n'en laisse rien au suivant. Aucun autre service n'est
    appelé pour de vrai : un appel non simulé échoue tout de suite, comme si le service était
    arrêté.
    """

    def run(self, result=None):
        jeton = set_tenant_context(ETABLISSEMENT_TEST)
        try:
            with patch("core.tenant_routing.router.ensure_connection_alias", side_effect=_base_de_test), \
                    patch.dict(routes.SERVICES, {nom: SERVICE_ARRETE for nom in routes.SERVICES}):
                return super().run(result)
        finally:
            reset_tenant_context(jeton)
