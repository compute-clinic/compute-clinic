"""
authentication.py — Authentification par confiance envers l'API Gateway.

Les microservices situés derrière la Gateway n'ont pas besoin de vérifier
le JWT eux-mêmes. La Gateway a déjà validé le token et injecte l'identité
de l'utilisateur dans les headers HTTP :
  - X-User-ID    : ID de l'utilisateur
  - X-User-Roles : Rôles de l'utilisateur (séparés par des virgules)
  - X-Tenant-ID  : Tenant associé à l'utilisateur — absent si le compte
                   n'est rattaché à aucun tenant (pool non assigné).

Cette classe lit ces headers et construit un objet "utilisateur" léger
que DRF peut utiliser via request.user. Elle ne revalide pas le JWT : elle
fait confiance à la Gateway, qui est seule responsable de garantir que ces
headers ne reflètent jamais une valeur fournie librement par le client
(voir api-gateway/app/main.py::_strip_client_identity_headers — un
client ne peut jamais injecter X-Tenant-ID lui-même, la Gateway supprime
systématiquement toute tentative avant de reconstruire ces headers
depuis le seul JWT qu'elle a validé).

Chantier Medical-Monitoring tenant-aware : c'est ICI, au moment même où
`tenant_id` est déterminé à partir du header de confiance, que le Tenant
Context est établi (voir tenant_routing/context.py) — jamais ailleurs,
jamais depuis une source moins fiable (même patron que service-personnel).
"""
from rest_framework.authentication import BaseAuthentication

from .tenant_routing.context import set_tenant_context


class GatewayUser:
    """Représentation légère d'un utilisateur authentifié par la Gateway."""
    is_authenticated = True
    is_active = True

    def __init__(self, user_id: str, roles: list, tenant_id: str = None, service_id=None, service_nom=None):
        self.id = user_id
        self.pk = user_id  # Alias attendu par certains composants DRF
        self.roles = roles
        self.tenant_id = tenant_id
        self.service_id = service_id
        self.service_nom = service_nom

    def __str__(self):
        return f"GatewayUser(id={self.id}, roles={self.roles}, tenant_id={self.tenant_id})"

    # Méthodes factices requises par Django/DRF pour la compatibilité
    def has_perm(self, perm, obj=None):
        return True

    def has_module_perms(self, app_label):
        return True


class GatewayHeaderAuthentication(BaseAuthentication):
    """
    Backend d'authentification basé sur les headers injectés par l'API Gateway.

    Utilisation dans settings.py :
        REST_FRAMEWORK = {
            'DEFAULT_AUTHENTICATION_CLASSES': (
                'core.authentication.GatewayHeaderAuthentication',
            ),
        }
    """

    def authenticate(self, request):
        # Django transforme 'X-User-ID' en 'HTTP_X_USER_ID'
        user_id = request.META.get("HTTP_X_USER_ID")
        user_roles_raw = request.META.get("HTTP_X_USER_ROLES", "")
        tenant_id = request.META.get("HTTP_X_TENANT_ID") or None
        service_id = request.META.get("HTTP_X_USER_SERVICE_ID") or None
        from core.interne.entetes import entete
        service_nom = entete(request, "X-User-Service-Nom") or None

        if not user_id:
            # Pas de header → on laisse DRF gérer (renverra 401 si IsAuthenticated)
            return None

        roles = [r.strip() for r in user_roles_raw.split(",") if r.strip()]
        user = GatewayUser(
            user_id=user_id,
            roles=roles,
            tenant_id=tenant_id,
            service_id=service_id,
            service_nom=service_nom,
        )

        # Établit le Tenant Context pour le Database Router. Le token
        # n'a pas besoin d'être conservé ici : le nettoyage en fin de
        # requête est garanti par TenantContextCleanupMiddleware.
        set_tenant_context(tenant_id)

        return (user, None)  # (user, auth_token)

    def authenticate_header(self, request):
        return 'X-User-ID (injected by API Gateway)'
