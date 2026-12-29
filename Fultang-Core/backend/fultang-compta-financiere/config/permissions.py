"""
permissions.py — Frontière d'autorisation service-to-service.

Symétrique de `tenant-service/tenants/permissions.py::IsInternalService`
et des équivalents déjà déployés dans service-personnel et
Medical-Monitoring (même jeton partagé `TENANT_SERVICE_INTERNAL_TOKEN`,
même comparaison en temps constant). Ce service devient ici un
quatrième service exposant un endpoint interne protégé par ce mécanisme
déjà établi — aucun nouveau protocole d'authentification introduit :

  - `POST /api/internal/provision-database/` : appelé par tenant-service
    (Phase 7 étendue) pour déclencher le provisioning physique.
"""
import hmac

from django.conf import settings
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission

from .tenant_routing.context import require_tenant_context
from .tenant_routing.functional_service_client import (
    FunctionalServiceUnknownError,
    functional_service_cache,
)

INTERNAL_SERVICE_TOKEN_HEADER = 'X-Internal-Service-Token'


class IsInternalService(BasePermission):
    """
    Autorise uniquement les appels porteurs du jeton interne partagé
    entre tenant-service et les microservices FullTang.

    Si aucun jeton n'est configuré (TENANT_SERVICE_INTERNAL_TOKEN vide),
    l'accès est refusé par défaut plutôt qu'accepté silencieusement —
    même principe que côté tenant-service/service-personnel/Medical-Monitoring.
    """

    message = "Jeton de service interne manquant ou invalide."

    def has_permission(self, request, view):
        expected = getattr(settings, 'TENANT_SERVICE_INTERNAL_TOKEN', '') or ''
        provided = request.headers.get(INTERNAL_SERVICE_TOKEN_HEADER, '') or ''

        if not expected:
            return False

        return hmac.compare_digest(provided, expected)


class HasFunctionalServiceEnabled(BasePermission):
    """
    Autorise l'opération uniquement si un `FunctionalService` du
    catalogue FullTang (ex: CAISSE, COMPTA_FINANCIERE) est activé pour
    le tenant COURANT — même mécanisme générique déjà déployé dans
    service-personnel et Medical-Monitoring (Cycle de vie du tenant,
    finalisation de la désactivation effective).

    `.for_service(code)` produit une sous-classe paramétrée par un code
    — un seul mécanisme réutilisable, jamais une règle spéciale par
    service. Renvoie 404 (pas 403) quand le service est désactivé : un
    service désactivé doit apparaître comme INEXISTANT pour ce tenant,
    jamais comme "existant mais interdit".
    """

    service_code: str = None

    @classmethod
    def for_service(cls, code: str):
        return type(f'HasFunctionalServiceEnabled_{code}', (cls,), {'service_code': code})

    def has_permission(self, request, view):
        tenant_id = require_tenant_context().tenant_id
        if tenant_id is None:
            return True
        try:
            enabled = functional_service_cache.get(tenant_id, self.service_code)
        except FunctionalServiceUnknownError:
            enabled = False

        if not enabled:
            raise NotFound(detail={
                'error_type': 'SERVICE_UNAVAILABLE',
                'message': "Ce service n'existe pas pour cet établissement.",
            })
        return True


class PeutEncaisser(BasePermission):
    """
    Qui encaisse (réglage « accueil.encaissement » du document de l'Axe 1).

    La lecture reste ouverte comme avant. Créer, modifier ou annuler une quittance, ouvrir
    ou clôturer la caisse : le caissier, le comptable financier et l'administrateur ;
    l'accueil seulement si l'établissement le fait encaisser (« accueil »). Avant, aucun
    rôle n'était contrôlé : n'importe quel agent connecté pouvait encaisser.
    Réglages illisibles : l'accueil garde la possibilité qu'il avait.
    """
    message = "Vous n'encaissez pas dans cet établissement : le paiement se fait à la caisse."
    ROLES_CAISSE = {'Caissier', 'ComptableFinancier', 'Admin'}

    def has_permission(self, request, view):
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return True
        roles = set(getattr(request.user, 'roles', None) or [])
        if roles & self.ROLES_CAISSE:
            return True
        if 'Receptionniste' in roles:
            from apps.integration.reglages import en_vigueur
            valeurs = en_vigueur()
            return valeurs is None or valeurs.get('accueil.encaissement') == 'accueil'
        return False


class PeutDecaisser(BasePermission):
    """Exécuter un ordre de paiement : jamais le caissier, qui encaisse seulement."""
    message = "Le caissier ne fait pas de décaissement : l'ordre de paiement est exécuté par le comptable financier."

    def has_permission(self, request, view):
        roles = set(getattr(request.user, 'roles', None) or [])
        return 'Caissier' not in roles or bool(roles & {'ComptableFinancier', 'Admin'})


class PeutEnregistrerDepense(PeutDecaisser):
    """Dépense menue : une sortie d'argent, donc pas pour le caissier ; il peut la consulter."""
    message = "Le caissier n'enregistre que des entrées d'argent : la dépense est saisie par le comptable financier."

    def has_permission(self, request, view):
        return request.method in ('GET', 'HEAD', 'OPTIONS') or super().has_permission(request, view)


class PeutGererExercice(BasePermission):
    """Ouvrir, clôturer un exercice ou en transférer les soldes : le comptable financier et l'administrateur."""
    message = "L'ouverture et la clôture d'un exercice sont réservées au comptable financier ou à l'administrateur."
    ROLES = {'ComptableFinancier', 'Admin'}

    def has_permission(self, request, view):
        return (request.method in ('GET', 'HEAD', 'OPTIONS')
                or bool(set(getattr(request.user, 'roles', None) or []) & self.ROLES))


class PeutDefinirBudget(PeutGererExercice):
    message = "Le budget est défini par le comptable financier ou l'administrateur."


class PeutCreerDecaissement(PeutGererExercice):
    message = "Un décaissement est préparé par le comptable financier ou l'administrateur."


class PeutApprouverDecaissement(PeutGererExercice):
    """Une deuxième personne donne son accord : jamais le comptable qui a préparé la dépense."""
    message = "Ce décaissement doit être approuvé par le directeur."
    ROLES = {'Directeur', 'Admin'}


class PeutCloturerExercice(BasePermission):
    """Seul le comptable financier clôture, une fois l'accord du directeur donné."""
    message = "La clôture d'un exercice est faite par le comptable financier, après l'accord du directeur."

    def has_permission(self, request, view):
        return 'ComptableFinancier' in (getattr(request.user, 'roles', None) or [])


class EstDirecteur(BasePermission):
    message = "L'accord pour la clôture d'un exercice est donné par le directeur."

    def has_permission(self, request, view):
        return 'Directeur' in (getattr(request.user, 'roles', None) or [])


class PeutCorrigerEncaissement(BasePermission):
    """
    Annuler un reçu validé ou émettre un avoir : le comptable financier et l'administrateur.

    Séparation des responsabilités (feuille de route, principes de conception) : celui qui
    tient la caisse n'efface pas seul une recette, sinon l'argent peut sortir sans contrôle.
    """
    message = ("L'annulation d'un reçu et l'avoir sont réservés au comptable financier ou à l'administrateur : "
               "demandez-lui la correction.")
    ROLES = {'ComptableFinancier', 'Admin'}

    def has_permission(self, request, view):
        return bool(set(getattr(request.user, 'roles', None) or []) & self.ROLES)
