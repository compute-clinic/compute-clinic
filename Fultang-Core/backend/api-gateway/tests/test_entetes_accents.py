"""
tests/test_entetes_accents.py — Noms et services accentués transmis sans erreur.

Avant : un prénom « Hélène » ou un service « Maternité » faisait échouer
httpx (valeur d'en-tête non ASCII) et la passerelle répondait 500.
"""
from urllib.parse import unquote

import httpx

from app.main import _build_user_headers, _strip_client_identity_headers

PAYLOAD = {
    "sub": "99999999-9999-9999-9999-999999999999",
    "roles": ["Medecin"],
    "tenant_id": "11111111-1111-1111-1111-111111111111",
    "email": "helene@fultang.local",
    "nom": "Ngoué",
    "prenom": "Hélène",
    "service_id": 6,
    "service_nom": "Maternité",
}


def test_valeurs_accentuees_encodees_sans_perte():
    h = _build_user_headers({}, PAYLOAD)
    assert unquote(h["X-User-Prenom-Enc"]) == "Hélène"
    assert unquote(h["X-User-Nom-Enc"]) == "Ngoué"
    assert unquote(h["X-User-Service-Nom-Enc"]) == "Maternité"
    # en-tête d'origine en latin-1, relu tel quel par Django
    assert h["X-User-Service-Nom"].decode("latin-1") == "Maternité"


def test_httpx_accepte_les_entetes_construits():
    h = _build_user_headers({}, PAYLOAD)
    requete = httpx.Request("GET", "http://service.local/api/", headers=h)
    assert requete.headers["x-user-service-nom-enc"] == "Maternit%C3%A9"


def test_caractere_hors_latin1_ne_casse_pas_la_requete():
    h = _build_user_headers({}, dict(PAYLOAD, prenom="Chlœ"))
    httpx.Request("GET", "http://service.local/api/", headers=h)
    assert unquote(h["X-User-Prenom-Enc"]) == "Chlœ"


def test_un_client_ne_peut_pas_fixer_les_entetes_encodes():
    entrants = {"X-User-Nom-Enc": "Pirate", "X-User-Service-Nom-Enc": "Direction", "Accept": "*/*"}
    assert _strip_client_identity_headers(entrants) == {"Accept": "*/*"}
