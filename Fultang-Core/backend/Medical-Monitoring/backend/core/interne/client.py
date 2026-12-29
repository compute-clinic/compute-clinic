"""Client unique pour appeler un autre service depuis le suivi médical.

Règles (voir le rapport sur la communication interservices) :
- l'établissement (X-Tenant-ID), l'utilisateur (X-User-ID, X-User-Roles) et le
  jeton interne accompagnent CHAQUE appel ;
- les valeurs accentuées sont encodées comme le fait la passerelle ;
- une erreur est SIGNALÉE (ReponseInterne.ok = False, avec la raison) :
  l'appelant ne doit jamais inventer une valeur de remplacement.
"""
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import quote, urlencode

from django.conf import settings

from . import routes

logger = logging.getLogger(__name__)


@dataclass
class ReponseInterne:
    ok: bool
    statut: Optional[int] = None
    donnees: Any = None
    erreur: str = ""
    entetes: dict = field(default_factory=dict)


def _tenant_courant():
    try:
        from core.tenant_routing.context import get_current_tenant_context
        ctx = get_current_tenant_context()
        return getattr(ctx, "tenant_id", None) if ctx else None
    except Exception:
        return None


def entetes_internes(request=None, tenant_id=None):
    """En-têtes d'un appel interne : établissement, utilisateur, jeton."""
    h = {"Accept": "application/json"}
    jeton = getattr(settings, "TENANT_SERVICE_INTERNAL_TOKEN", "") or ""
    if jeton:
        h["X-Internal-Service-Token"] = jeton
    meta = getattr(request, "META", {}) if request is not None else {}
    tenant = tenant_id or meta.get("HTTP_X_TENANT_ID") or _tenant_courant()
    if tenant:
        h["X-Tenant-ID"] = str(tenant)
    for cle_meta, nom in (("HTTP_X_USER_ID", "X-User-ID"), ("HTTP_X_USER_ROLES", "X-User-Roles"),
                          ("HTTP_AUTHORIZATION", "Authorization")):
        if meta.get(cle_meta):
            h[nom] = meta[cle_meta]
    for nom in ("X-User-Nom", "X-User-Prenom", "X-User-Service-Nom"):
        cle = "HTTP_" + nom.upper().replace("-", "_")
        if meta.get(cle + "_ENC"):
            h[nom + "-Enc"] = meta[cle + "_ENC"]
        elif meta.get(cle):
            h[nom + "-Enc"] = quote(meta[cle], safe="")
    return h


def appeler(service, chemin, *, request=None, tenant_id=None, methode="GET", donnees=None,
            params=None, delai=None, entetes=None) -> ReponseInterne:
    """Appelle routes.url(service, chemin) et renvoie une ReponseInterne (jamais d'exception réseau)."""
    adresse = routes.url(service, chemin)
    if params:
        adresse += ("&" if "?" in adresse else "?") + urlencode(params)
    h = entetes_internes(request, tenant_id)
    if entetes:
        h.update(entetes)
    corps = None
    if donnees is not None:
        corps = json.dumps(donnees).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(adresse, data=corps, method=methode, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=delai or routes.DELAI_COURT) as rep:
            brut = rep.read().decode("utf-8") or "null"
            return ReponseInterne(True, rep.status, json.loads(brut), entetes=dict(rep.headers))
    except urllib.error.HTTPError as exc:
        texte = ""
        try:
            texte = exc.read().decode("utf-8")
        except Exception:
            pass
        logger.warning("Appel interne %s %s refusé : HTTP %s %s", methode, adresse, exc.code, texte[:300])
        # Le corps de la réponse (souvent {"detail": …, "code": …}) est rendu à l'appelant,
        # qui peut ainsi montrer le vrai motif du refus.
        try:
            corps_erreur = json.loads(texte) if texte else None
        except (ValueError, json.JSONDecodeError):
            corps_erreur = None
        return ReponseInterne(False, exc.code, donnees=corps_erreur,
                              erreur=f"Le service {service} a répondu {exc.code}.")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("Appel interne %s %s impossible : %s", methode, adresse, exc)
        return ReponseInterne(False, None, erreur=f"Le service {service} est injoignable.")
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("Appel interne %s %s : réponse illisible (%s)", methode, adresse, exc)
        return ReponseInterne(False, None, erreur=f"Réponse illisible du service {service}.")
