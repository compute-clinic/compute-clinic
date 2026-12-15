"""Réglages métier de l'établissement, lus au service des établissements (document de l'Axe 1).

Deux sources, dans cet ordre :
- la copie gardée par la visite à son ouverture (champ « reglages » de la visite, fourni
  par le suivi médical) : les actes d'une visite suivent les règles de son ouverture ;
- les réglages en vigueur de l'établissement, pour ce qui ne dépend d'aucune visite
  (par exemple accepter un paiement par assurance).

Si le service des établissements ne répond pas, en_vigueur() renvoie None : l'appelant
garde alors le comportement en place, jamais une valeur devinée.
"""
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

_CACHE: dict[str, tuple[float, dict]] = {}
DUREE_CACHE = 60


def _tenant_courant() -> str:
    from config.tenant_routing.context import get_current_tenant_context
    ctx = get_current_tenant_context()
    return (ctx.tenant_id or '') if ctx else ''


def en_vigueur(tenant_id: str | None = None) -> dict | None:
    """Valeurs en vigueur de l'établissement, ou None si elles ne peuvent pas être lues."""
    tenant = str(tenant_id or _tenant_courant() or '')
    if not tenant:
        return None
    trouve = _CACHE.get(tenant)
    if trouve and trouve[0] > time.monotonic():
        return trouve[1]
    base = settings.TENANT_SERVICE_URL.rstrip('/')
    url = f"{base}/api/tenants/parametres/resolve/?{urllib.parse.urlencode({'tenant': tenant})}"
    requete = urllib.request.Request(
        url, headers={'X-Internal-Service-Token': settings.TENANT_SERVICE_INTERNAL_TOKEN}, method='GET')
    try:
        with urllib.request.urlopen(requete, timeout=getattr(settings, 'TENANT_SERVICE_TIMEOUT_SECONDS', 3)) as rep:
            valeurs = json.loads(rep.read().decode('utf-8')).get('valeurs') or {}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        logger.warning("Réglages de l'établissement %s illisibles : %s (comportement en place gardé).", tenant, exc)
        return None
    _CACHE[tenant] = (time.monotonic() + DUREE_CACHE, valeurs)
    return valeurs


def vider_cache(tenant_id: str | None = None) -> None:
    if tenant_id:
        _CACHE.pop(str(tenant_id), None)
    else:
        _CACHE.clear()


def de_la_visite(visite: dict | None, cle: str, defaut=None):
    """Réglage tel que copié dans la visite à son ouverture, sinon `defaut` (visite ancienne)."""
    return ((visite or {}).get('reglages') or {}).get(cle, defaut)
