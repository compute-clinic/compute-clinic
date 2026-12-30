"""Vérification du mot de passe de l'agent connecté, auprès du service du personnel.

Sert à signer une opération sensible (décaissement) : une session laissée ouverte ne suffit
pas. Le mot de passe n'est ni enregistré ni écrit dans les journaux.
"""
import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import routes

logger = logging.getLogger(__name__)


class VerificationImpossible(Exception):
    """Le service du personnel ne répond pas : on ne sait pas si le mot de passe est bon."""


def mot_de_passe_correct(utilisateur, mot_de_passe: str) -> bool:
    """Vrai si le mot de passe est celui de `utilisateur` (identité donnée par la passerelle)."""
    corps = json.dumps({'email': utilisateur.email, 'password': mot_de_passe, 'tenant_id': utilisateur.tenant_id})
    requete = Request(routes.url_verification_identite(), data=corps.encode('utf-8'),
                      headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urlopen(requete, timeout=routes.DELAI) as reponse:
            compte = json.loads(reponse.read().decode('utf-8'))
    except HTTPError as exc:
        if exc.code in (400, 401, 403):
            return False
        logger.warning('[Identité] service du personnel : erreur %s', exc.code)
        raise VerificationImpossible from exc
    except (URLError, TimeoutError, ValueError) as exc:
        logger.warning('[Identité] service du personnel injoignable : %s', exc)
        raise VerificationImpossible from exc
    # Le compte vérifié doit être celui de la session, pas un autre de même adresse.
    return isinstance(compte, dict) and str(compte.get('id')) == str(utilisateur.id)
