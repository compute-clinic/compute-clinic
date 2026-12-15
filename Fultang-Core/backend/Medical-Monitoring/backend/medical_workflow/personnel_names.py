"""Identité d'un agent (nom, prénom, service), lue au service du personnel.

Passe par le client interne unique (core.interne) : l'établissement et
l'utilisateur accompagnent l'appel, et un échec est signalé (None) au lieu
d'être remplacé par une valeur inventée.
"""
import time

from core.interne import routes
from core.interne.client import appeler, entetes_internes
from core.interne.entetes import entete

# Cache court, propre à chaque établissement : (établissement, id) -> (expiration, fiche)
_CACHE = {}
DUREE_CACHE = 300


def _cle(personnel_id, request):
    tenant = entetes_internes(request).get("X-Tenant-ID", "")
    return (tenant, str(personnel_id))


def agent(personnel_id, request=None):
    """Fiche de l'agent {id, nom, prenom, service, service_nom} ou None si introuvable ou injoignable."""
    if not personnel_id:
        return None
    cle = _cle(personnel_id, request)
    trouve = _CACHE.get(cle)
    if trouve and trouve[0] > time.monotonic():
        return trouve[1]
    rep = appeler(routes.PERSONNEL, routes.ROUTES_PERSONNEL["agent"].format(id=personnel_id), request=request)
    if not rep.ok or not isinstance(rep.donnees, dict):
        return None
    d = rep.donnees
    fiche = {
        "id": str(personnel_id),
        "nom": d.get("nom") or "",
        "prenom": d.get("prenom") or "",
        "service": d.get("service") or d.get("service_id"),
        "service_nom": d.get("service_nom") or "",
        "poste": d.get("poste") or "",
        "specialite": d.get("specialite") or "",
    }
    _CACHE[cle] = (time.monotonic() + DUREE_CACHE, fiche)
    return fiche


def nom_depuis_requete(request):
    """Nom du soignant connecté (en-têtes de la passerelle)."""
    if not request:
        return ""
    nom = entete(request, "X-User-Nom").strip()
    prenom = entete(request, "X-User-Prenom").strip()
    if nom or prenom:
        return f"Dr. {nom} {prenom}".strip()
    return ""


def nom_personnel(personnel_id, request=None):
    """« Dr. Nom Prénom » pour un agent, ou "" si on ne peut pas le savoir."""
    if not personnel_id:
        return ""
    user_id = request.META.get("HTTP_X_USER_ID") if request is not None else None
    if user_id and str(user_id) == str(personnel_id):
        depuis_jeton = nom_depuis_requete(request)
        if depuis_jeton:
            return depuis_jeton
    fiche = agent(personnel_id, request)
    if not fiche:
        return ""
    label = f"Dr. {fiche['nom']} {fiche['prenom']}".strip()
    return "" if label == "Dr." else label
