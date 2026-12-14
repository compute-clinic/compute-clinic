"""
tests/test_refresh_relit_agent.py — La prolongation de session relit l'agent au personnel.

Avant : nom, prénom et service étaient recopiés de l'ancien jeton pendant
7 jours (un agent muté gardait la vue de son ancien service).
"""
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.auth.jwt_handler import create_refresh_token, decode_token
from app.main import app, client

CLAIMS = {
    "sub": "99999999-9999-9999-9999-999999999999",
    "tenant_id": "11111111-1111-1111-1111-111111111111",
    "roles": ["Medecin"],
    "email": "medecin@fultang.local",
    "nom": "Ancien",
    "prenom": "Nom",
    "service_id": 1,
    "service_nom": "Chirurgie",
}


def rafraichir(reponse_personnel=None, erreur=None):
    get = AsyncMock(side_effect=erreur) if erreur else AsyncMock(return_value=reponse_personnel)
    with patch.object(client, "get", get):
        r = TestClient(app).post("/auth/refresh", json={"refresh_token": create_refresh_token(data=dict(CLAIMS))})
    return r, get


def test_service_et_nom_relus():
    agent = {"nom": "Ngoué", "prenom": "Hélène", "statut": "Actif", "service": 6, "service_nom": "Maternité"}
    r, get = rafraichir(httpx.Response(200, json=agent))
    assert r.status_code == 200
    jeton = decode_token(r.json()["access_token"])
    assert (jeton["service_id"], jeton["service_nom"], jeton["prenom"]) == (6, "Maternité", "Hélène")
    assert jeton["roles"] == ["Medecin"]
    entetes = get.call_args.kwargs["headers"]
    assert entetes["X-Tenant-ID"] == CLAIMS["tenant_id"]


def test_compte_supprime_refuse():
    r, _ = rafraichir(httpx.Response(404, json={"detail": "Personnel introuvable"}))
    assert r.status_code == 401


def test_compte_suspendu_refuse():
    r, _ = rafraichir(httpx.Response(200, json={"nom": "X", "statut": "Suspendu"}))
    assert r.status_code == 401


def test_personnel_injoignable_ancien_comportement():
    r, _ = rafraichir(erreur=httpx.ConnectError("refus"))
    assert r.status_code == 200
    assert decode_token(r.json()["access_token"])["service_nom"] == "Chirurgie"
