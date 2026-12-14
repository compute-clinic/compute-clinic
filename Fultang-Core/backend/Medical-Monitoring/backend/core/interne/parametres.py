"""Réglages métier de l'établissement, lus au service des établissements.

Le catalogue et les valeurs par défaut vivent dans tenant-service
(tenants/parametres_catalogue.py). Ici, on les lit, on garde un cache court
par établissement, et chaque visite en reçoit une copie à son ouverture
(Visite.reglages) : changer un réglage ne modifie pas les visites en cours.
"""
import logging
import time

from . import routes
from .client import appeler, entetes_internes

logger = logging.getLogger(__name__)

# Copie des défauts du catalogue, utilisée seulement si le service des
# établissements ne répond pas (le fait est journalisé).
DEFAUTS = {
    "parcours.ordre": "paiement_puis_parametres",
    "consultation.validite_heures": 24,
    "urgences.paiement": "soins_d_abord",
    "sortie.solde_exige": False,
    "garant.obligatoire": False,
    "assurance.active": True,
    "remises.actives": False,
    "hospitalisation.caution": 0,
    "produits.fournis_par": "pharmacie",
}

# Règles du code avant l'arrivée des réglages (commit cb807a5). Une visite
# ouverte avant cette date n'a pas de copie : elle garde ces règles-là.
REGLES_HISTORIQUES = dict(DEFAUTS, **{"parcours.ordre": "parametres_puis_paiement"})

_CACHE = {}
DUREE_CACHE = 60


def en_vigueur(request=None, tenant_id=None):
    """{'version': n, 'valeurs': {...}, 'source': 'etablissement' | 'defauts-locaux'}."""
    tenant = tenant_id or entetes_internes(request).get("X-Tenant-ID")
    if not tenant:
        return {"version": 0, "valeurs": dict(DEFAUTS), "source": "defauts-locaux"}
    trouve = _CACHE.get(tenant)
    if trouve and trouve[0] > time.monotonic():
        return trouve[1]
    rep = appeler(routes.ETABLISSEMENTS, routes.ROUTES_ETABLISSEMENTS["parametres"],
                  tenant_id=tenant, params={"tenant": tenant})
    if rep.ok and isinstance(rep.donnees, dict) and isinstance(rep.donnees.get("valeurs"), dict):
        resultat = {"version": rep.donnees.get("version", 0),
                    "valeurs": dict(DEFAUTS, **rep.donnees["valeurs"]), "source": "etablissement"}
        _CACHE[tenant] = (time.monotonic() + DUREE_CACHE, resultat)
        return resultat
    logger.warning("Réglages de l'établissement %s illisibles (%s) : valeurs par défaut appliquées.",
                   tenant, rep.erreur)
    return {"version": None, "valeurs": dict(DEFAUTS), "source": "defauts-locaux"}


def vider_cache():
    _CACHE.clear()
