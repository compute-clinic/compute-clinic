"""
personnel_client.py — Les services hospitaliers vus depuis les infrastructures (IP-S1-06).

Une salle ne garde que l'identifiant de son service (`Salle.service_id`) : le service lui-même vit dans le
personnel, une autre base. Ce client lit la liste des services de l'établissement de la requête, en
transmettant l'identité reçue de la passerelle (X-User-ID, X-User-Roles, X-Tenant-ID : position D, le
contexte voyage avec chaque appel), avec un délai de 3 s.

- `noms_des_services(request)` : {id: nom}, gardé 60 s par établissement ; ne lève jamais d'erreur
  (affichage : un nom manquant ne doit pas casser une liste de salles).
- `verifier_service(request, service_id)` : contrôle d'une écriture, derrière VALIDATE_SERVICE_ID ; lève
  ServiceInconnu (400) ou PersonnelIndisponible (503).
"""
import json
import logging
import threading
import time
import urllib.error
import urllib.request

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError

logger = logging.getLogger(__name__)

DELAI_SECONDES = 3
DUREE_CACHE_SECONDES = 60
_cache = {}
_verrou = threading.Lock()


class PersonnelIndisponible(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Le service du personnel ne répond pas : impossible de vérifier le service de la salle. Réessayez."
    default_code = "personnel_indisponible"


def validation_service_active():
    """Drapeau VALIDATE_SERVICE_ID, relu à chaque appel (les tests le changent par override_settings)."""
    return bool(getattr(settings, 'VALIDATE_SERVICE_ID', False))


def _entetes(request):
    meta = request.META
    entetes = {"Accept": "application/json"}
    for nom, cle in (("X-User-ID", "HTTP_X_USER_ID"), ("X-User-Roles", "HTTP_X_USER_ROLES"),
                     ("X-Tenant-ID", "HTTP_X_TENANT_ID")):
        if meta.get(cle):
            entetes[nom] = meta[cle]
    return entetes


def _lire_services(request):
    """{id: nom} lus au personnel ; lève PersonnelIndisponible."""
    url = settings.PERSONNEL_SERVICE_URL.rstrip('/') + '/api/services/'
    requete = urllib.request.Request(url, headers=_entetes(request), method='GET')
    try:
        with urllib.request.urlopen(requete, timeout=DELAI_SECONDES) as reponse:
            corps = json.loads(reponse.read() or b'[]')
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        logger.warning("Services du personnel illisibles : %s", exc)
        raise PersonnelIndisponible()
    liste = corps.get('results', corps) if isinstance(corps, dict) else corps
    services = {}
    for service in liste or []:
        identifiant = service.get('id_service', service.get('id'))
        if identifiant is not None:
            services[int(identifiant)] = service.get('nom_service') or f"Service #{identifiant}"
    return services


def _cle(request):
    return request.META.get('HTTP_X_TENANT_ID') or ''


def services_de_l_etablissement(request, frais=False):
    """{id: nom}, du cache si récent (sauf frais=True) ; lève PersonnelIndisponible."""
    cle = _cle(request)
    maintenant = time.monotonic()
    if not frais:
        with _verrou:
            entree = _cache.get(cle)
        if entree and maintenant - entree[0] < DUREE_CACHE_SECONDES:
            return entree[1]
    services = _lire_services(request)
    with _verrou:
        _cache[cle] = (maintenant, services)
    return services


def noms_des_services(request):
    """Pour l'affichage : {id: nom}, ou {} si le personnel ne répond pas."""
    if request is None:
        return {}
    try:
        return services_de_l_etablissement(request)
    except PersonnelIndisponible:
        return {}


def verifier_service(request, service_id):
    """Refuse (400) un service inexistant ; 503 si le personnel ne répond pas. Sans effet si le drapeau est éteint."""
    if service_id is None or not validation_service_active():
        return
    services = services_de_l_etablissement(request)
    if int(service_id) not in services:
        # Le service vient peut-être d'être créé : on relit avant de refuser.
        services = services_de_l_etablissement(request, frais=True)
    if int(service_id) not in services:
        raise ValidationError({"service": [f"Le service n° {service_id} n'existe pas dans cet établissement."]})


def vider_le_cache():
    with _verrou:
        _cache.clear()
