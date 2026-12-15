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

# Copie des défauts du catalogue (ceux du terrain, document de l'Axe 1) pour les
# réglages que ce service applique ; utilisée seulement si le service des
# établissements ne répond pas (le fait est journalisé).
DEFAUTS = {
    "parcours.ordre": "paiement_puis_parametres",
    "consultation.validite": 14,
    "consultation.portee": "etablissement",
    "urgences.paiement": "selon_gravite",
    "sortie.solde_exige": False,
    "produits.fournis_par": "famille",
    "parametres.regle": "toujours",
    "planning.jours_medecin": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
    "planning.rdv_obligatoire": False,
    "resultats.remise_externe": "laboratoire_sur_recu",
    "resultats.remise_hospitalise": "medecin_seulement",
    "patient.carnet": 0,
    "soins.actes_factures": True,
    "examens.paiement_differe": False,
    "accueil.ticket_file": False,
    "consultation.orientation_payante": True,
}

# Règles du code avant l'arrivée des réglages (commit cb807a5). Une visite
# ouverte avant cette date n'a pas de copie : elle garde ces règles-là.
REGLES_HISTORIQUES = {
    "parcours.ordre": "parametres_puis_paiement",
    "consultation.validite_heures": 24,
    "consultation.portee": "etablissement",
    "urgences.paiement": "soins_d_abord",
    "sortie.solde_exige": False,
    "produits.fournis_par": "pharmacie",
    "parametres.regle": "toujours",
    "resultats.remise_externe": "laboratoire_sur_recu",
    "resultats.remise_hospitalise": "medecin_seulement",
    "patient.carnet": 0,
    "soins.actes_factures": False,
    "examens.paiement_differe": False,
    "accueil.ticket_file": False,
    "consultation.orientation_payante": True,
}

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
                    "valeurs": dict(DEFAUTS, **rep.donnees["valeurs"]),
                    "surcharges": rep.donnees.get("surcharges") or {}, "source": "etablissement"}
        _CACHE[tenant] = (time.monotonic() + DUREE_CACHE, resultat)
        return resultat
    logger.warning("Réglages de l'établissement %s illisibles (%s) : valeurs par défaut appliquées.",
                   tenant, rep.erreur)
    return {"version": None, "valeurs": dict(DEFAUTS), "source": "defauts-locaux"}


def vider_cache(tenant_id=None):
    """Vide le cache d'un établissement (invalidation poussée par le service des établissements), ou tout."""
    if tenant_id:
        _CACHE.pop(str(tenant_id), None)
    else:
        _CACHE.clear()
