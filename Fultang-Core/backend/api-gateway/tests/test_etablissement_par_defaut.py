"""
tests/test_etablissement_par_defaut.py — Une adresse sans sous-domaine mène à l'hôpital principal.

Tout agent appartient à un établissement : il n'y a plus de connexion
« sans établissement » (localhost, adresse de démonstration).
"""
import asyncio
from unittest.mock import AsyncMock

import httpx

from app.tenant.resolver import TenantResolver

FULTANG = {"id": "00000000-0000-4000-8000-0000000f0174", "identifier": "fultang", "status": "ACTIVE"}


def resolveur(defaut):
    client = AsyncMock()
    client.get = AsyncMock(return_value=httpx.Response(200, json=FULTANG))
    return TenantResolver(client, "http://tenant", "localhost", "jeton", defaut), client


def test_localhost_mene_a_l_hopital_principal():
    r, client = resolveur("fultang")
    contexte = asyncio.run(r.resolve("localhost:8080"))
    assert contexte.tenant_id == FULTANG["id"]
    assert client.get.call_args.kwargs["params"] == {"identifier": "fultang"}


def test_un_sous_domaine_garde_son_etablissement():
    r, client = resolveur("fultang")
    asyncio.run(r.resolve("clinique-paix.localhost"))
    assert client.get.call_args.kwargs["params"] == {"identifier": "clinique-paix"}


def test_sans_reglage_ancien_comportement():
    r, client = resolveur("")
    assert asyncio.run(r.resolve("localhost")) is None
    client.get.assert_not_called()
