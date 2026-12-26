"""
tests/test_login_compte_non_actif.py — Un compte refusé par le personnel garde son message (IP-S1-03).

Avant : toute réponse autre que 200 devenait « Identifiants invalides » (401),
même pour un bon mot de passe sur un compte suspendu ou en attente d'activation.
"""
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app, client, limiter
from tests.test_login_tenant_context import _fake_tenant_resolve_get

MESSAGE = "Ce compte n'est pas actif (statut : Suspendu). Adressez-vous au responsable RH."


def _connexion(reponse_personnel):
    limiter.reset()
    with patch.object(client, "get", new=AsyncMock(side_effect=_fake_tenant_resolve_get)), \
         patch.object(client, "post", new=AsyncMock(return_value=reponse_personnel)):
        return TestClient(app).post(
            "/auth/login",
            json={"email": "agent@fultang.local", "password": "bon"},
            headers={"Host": "hopital-central.fulltang.com"},
        )


def test_compte_non_actif_refuse_avec_son_message():
    r = _connexion(httpx.Response(403, json={"detail": MESSAGE, "code": "compte_non_actif"}))
    assert r.status_code == 403
    assert r.json()["detail"] == MESSAGE


def test_mauvais_mot_de_passe_reste_identifiants_invalides():
    r = _connexion(httpx.Response(401, json={"detail": "Identifiants invalides"}))
    assert r.status_code == 401
    assert r.json()["detail"] == "Identifiants invalides"


def test_drapeau_mot_de_passe_a_changer_transmis_au_front():
    utilisateur = {"id": "99999999-9999-9999-9999-999999999999", "email": "agent@fultang.local",
                   "roles": ["Infirmiere"], "nom": "A", "prenom": "B", "doit_changer_mot_de_passe": True}
    r = _connexion(httpx.Response(200, json=utilisateur))
    assert r.status_code == 200
    assert r.json()["user"]["doit_changer_mot_de_passe"] is True
