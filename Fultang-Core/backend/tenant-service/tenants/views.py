"""
views.py — Endpoints HTTP du Tenant Registry.

Ces vues sont volontairement fines : elles valident/sérialisent la requête
puis délèguent au TenantService. Aucune règle métier ne doit être ajoutée
ici (elle irait dans services.py).

Endpoints exposés (Phase 1) :
    POST   /api/tenants/             → créer un tenant
    GET    /api/tenants/             → lister les tenants
    GET    /api/tenants/{id}/        → consulter un tenant
    PATCH  /api/tenants/{id}/status/ → activer / désactiver un tenant

Endpoint exposé (Phase 2.1) :
    GET    /api/tenants/resolve/?identifier=<identifier> → résoudre un
           identifier vers {id, identifier, status}, réservé à la
           communication interne Gateway → Tenant Service.

Endpoint exposé (Phase 6) :
    GET    /api/tenant-databases/resolve/?tenant=<uuid>&service=<code> →
           résoudre (tenant, service) vers {database_name, host, port,
           status}, réservé à la communication interne (n'importe quel
           microservice FullTang faisant du Dynamic Database Routing —
           pas seulement la Gateway).

Volontairement absents à ce stade : suppression, mise à jour libre du
nom/identifier, pagination avancée, filtres au-delà du statut — ils
pourront être ajoutés sans remise en cause de cette structure.

Autorisation : le Tenant Management (CRUD) est une opération de PLATFORM
SCOPE. Tous ces endpoints exigent le rôle PLATFORM_ADMIN (voir
permissions.py) — le rôle métier "ADMIN", local à un établissement, n'y
donne pas accès.

`resolve` suit une règle différente : la résolution hostname → tenant a
lieu dans la Gateway AVANT toute authentification utilisateur (un
visiteur anonyme de hopital-central.fulltang.com doit pouvoir être
routé) — elle ne peut donc pas exiger PLATFORM_ADMIN. Elle n'est pour
autant PAS publique : elle exige le jeton de service interne partagé
Gateway ↔ Tenant Service (IsInternalService, voir permissions.py),
c'est-à-dire une preuve que l'appelant est bien la Gateway.
"""
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ValidationError
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .internal_clients import (
    AdminProvisioningError, create_first_admin, get_primary_tenant_admin, update_primary_tenant_admin,
    get_tenant_admin_emails, resend_admin_activation,
)
from .emails import (
    send_tenant_admin_welcome_email,
    send_tenant_suspended_email,
    send_tenant_reactivated_email,
    send_service_disabled_email,
    send_service_enabled_email,
)
from .models import (
    AdminAction,
    FunctionalService,
    PlatformAdmin,
    PlatformService,
    Tenant,
    TenantDatabase,
    TenantDatabaseStatus,
    TenantStatus,
)
from .permissions import IsInternalService, IsPlatformAdmin
from .provisioning import (
    ProvisioningOrchestrator,
    ServiceNotActiveError,
    TenantNotActiveForProvisioningError,
    TenantNotFoundForProvisioningError,
    UnknownServiceError,
    invalidate_functional_service_cache,
)
from .serializers import (
    AdminActionLogSerializer,
    FunctionalServiceSerializer,
    PlatformServiceSerializer,
    TenantDatabaseResolutionSerializer,
    TenantDatabaseSerializer,
    TenantDatabaseStatusUpdateSerializer,
    TenantDatabaseUpdateSerializer,
    TenantFunctionalServiceBulkSerializer,
    TenantFunctionalServiceSerializer,
    TenantFunctionalServiceToggleSerializer,
    TenantProvisionAdminRequestSerializer,
    TenantProvisionRequestSerializer,
    TenantPublicInfoSerializer,
    TenantResolutionSerializer,
    TenantSerializer,
    TenantStatusUpdateSerializer,
    TenantUpdateSerializer,
)
from .services import (
    AdminActionLogService,
    ImmutableFunctionalServiceError,
    PlatformServiceCatalog,
    TenantAlreadyBeingDeletedError,
    TenantDatabaseService,
    TenantDeletionService,
    TenantFunctionalServiceService,
    TenantService,
    UnknownFunctionalServiceError,
)


class TenantViewSet(mixins.CreateModelMixin,
                     mixins.ListModelMixin,
                     mixins.RetrieveModelMixin,
                     mixins.UpdateModelMixin,
                     viewsets.GenericViewSet):
    """ViewSet du Tenant Registry, adossée à TenantService plutôt qu'à l'ORM directement.

    Réservée au PLATFORM_ADMIN : la gestion des établissements eux-mêmes
    ne relève d'aucun rôle métier local à un tenant.
    """

    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer
    lookup_field = 'id'
    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    @property
    def service(self) -> TenantService:
        return TenantService()

    @property
    def admin_action_log_service(self) -> AdminActionLogService:
        return AdminActionLogService()

    @property
    def deletion_service(self) -> TenantDeletionService:
        return TenantDeletionService()

    def _log(self, action_type: str, tenant: Tenant, description: str, **metadata):
        """Raccourci pour journaliser une action de ce ViewSet (Logs d'administration, Phase 2)."""
        self.admin_action_log_service.record(
            actor=self.request.user, action=action_type, tenant=tenant,
            description=description, metadata=metadata,
        )

    def get_queryset(self):
        status_filter = self.request.query_params.get('status')
        return self.service.list_tenants(status=status_filter)

    def get_serializer_class(self):
        # `name`/`identifier`/`status` restent hors d'une mise à jour
        # générale (status a sa propre action dédiée, voir update_status) —
        # seule l'autorisation d'export clinical-agent est modifiable via
        # PATCH/PUT général, cohérent avec TenantDatabaseUpdateSerializer.
        if self.action in ('update', 'partial_update'):
            return TenantUpdateSerializer
        return TenantSerializer

    def perform_create(self, serializer):
        data = serializer.validated_data
        tenant = self.service.create_tenant(
            name=data['name'],
            identifier=data['identifier'],
            allow_clinical_agent_export=data.get('allow_clinical_agent_export'),
            address=data.get('address'),
            phone=data.get('phone'),
            email=data.get('email'),
            logo_url=data.get('logo_url'),
        )
        serializer.instance = tenant
        self._log(AdminAction.TENANT_CREATED, tenant, f"Établissement « {tenant.name} » créé.")

    def perform_update(self, serializer):
        """
        PATCH/PUT /tenants/{id}/ — met à jour `allow_clinical_agent_export`
        et/ou les champs de profil descriptifs, selon ce que le client a
        effectivement envoyé (PATCH est partiel : `validated_data` ne
        contient que les clés fournies).
        """
        data = dict(serializer.validated_data)
        tenant = serializer.instance

        if 'allow_clinical_agent_export' in data:
            new_value = data.pop('allow_clinical_agent_export')
            policy_accepted = data.pop('clinical_data_sharing_policy_accepted', False)
            tenant = self.service.set_clinical_data_sharing(
                tenant.id, allowed=new_value, policy_accepted=policy_accepted,
            )
            self._log(
                AdminAction.TENANT_TECHNICAL_CONFIG_UPDATED, tenant,
                f"Partage des données cliniques {'autorisé' if new_value else 'désactivé'}.",
                allow_clinical_agent_export=new_value,
            )
        elif 'clinical_data_sharing_policy_accepted' in data:
            # L'acceptation seule n'active jamais le partage.
            data.pop('clinical_data_sharing_policy_accepted')
        if data:
            tenant = self.service.update_profile(tenant.id, **data)
            self._log(
                AdminAction.TENANT_PROFILE_UPDATED, tenant,
                f"Informations générales modifiées ({', '.join(data.keys())}).",
                fields=list(data.keys()),
            )

        serializer.instance = tenant

    @action(detail=True, methods=['patch'], url_path='status')
    def update_status(self, request, id=None):
        """
        PATCH /tenants/{tenant_id}/status/ — active ou désactive un tenant.

        Double confirmation renforcée (mission dédiée) : une SUSPENSION
        (`status=INACTIVE`) exige `{"confirmation": "<nom exact du
        tenant>"}` dans le corps, revérifié ici — jamais une confiance
        dans la seule saisie frontend (voir ConfirmAction.Modal.jsx). Une
        RÉACTIVATION (`status=ACTIVE`) n'exige rien de plus qu'avant :
        action restauratrice, jamais destructive, hors du périmètre de ce
        renforcement (mission, §5).
        """
        tenant = self.get_object()

        serializer = TenantStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data['status']

        if new_status == TenantStatus.INACTIVE and request.data.get('confirmation') != tenant.name:
            return Response(
                {'detail': "Valeur de confirmation incorrecte. Aucune suspension n'a été effectuée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if new_status == TenantStatus.ACTIVE:
            tenant = self.service.activate_tenant(tenant.id)
        else:
            tenant = self.service.deactivate_tenant(tenant.id)

        self._log(
            AdminAction.TENANT_STATUS_CHANGED, tenant,
            f"Statut changé en {new_status}.", status=new_status,
        )

        # Notification email (mission dédiée) — TOUJOURS après que
        # l'opération métier et l'audit ont réussi, jamais avant, jamais à
        # leur place (§8) : best-effort, ne peut jamais faire échouer cette
        # réponse (voir emails.py::_send_notification_email).
        recipient_emails = get_tenant_admin_emails(tenant.id)
        if new_status == TenantStatus.INACTIVE:
            send_tenant_suspended_email(tenant_name=tenant.name, recipient_emails=recipient_emails)
        else:
            send_tenant_reactivated_email(tenant_name=tenant.name, recipient_emails=recipient_emails)

        return Response(TenantSerializer(tenant).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='delete')
    def delete_tenant_permanently(self, request, id=None):
        """
        POST /tenants/{id}/delete/ — Suppression DÉFINITIVE d'un tenant.

        DIFFÉRENT de `update_status` (suspension/réactivation, ci-dessus,
        INCHANGÉ par cette action) : ici, à la fin d'un succès, la ligne
        Tenant elle-même n'existe plus — voir `TenantDeletionService`
        pour le déroulement complet (archivage → validation → nettoyage
        physique → suppression du registre, dans cet ordre précis).

        Même protection que le reste de ce ViewSet (`IsPlatformAdmin`,
        permission de classe) — aucune permission nouvelle.

        Double confirmation renforcée (mission dédiée) : le corps DOIT
        contenir `{"confirmation": "<nom exact du tenant>"}` — la saisie
        manuelle stricte reste imposée côté frontend (voir
        ConfirmAction.Modal.jsx, `requireTypedConfirmation`), mais n'est
        JAMAIS considérée suffisante seule : revérifié ici, car un
        contrôle uniquement frontend ne protège en rien un appel API
        direct. 400 si absent ou incorrect — aucune suppression n'est
        jamais tentée dans ce cas.

        Réponses :
          - 200 : suppression COMPLETED, corps = résumé du
            TenantDeletionRecord (jamais un simple booléen — la tâche
            exige de ne jamais renvoyer un succès masquant un échec
            partiel, donc le statut réel est toujours explicite).
          - 404 : tenant introuvable.
          - 409 : une suppression est déjà en cours pour ce tenant.
          - 502 : échec d'une étape (archivage, validation, ou nettoyage
            physique) — AUCUNE ressource n'a alors été détruite au-delà
            de ce qui est explicitement documenté dans `error_message`
            du `TenantDeletionRecord` (voir son statut FAILED) ; le
            tenant reste présent dans le registre dans ce cas, jamais
            supprimé "à moitié".
        """
        tenant = self.get_object()  # 404 DRF standard si absent — cohérent avec le reste du ViewSet.

        confirmation = request.data.get('confirmation')
        if confirmation != tenant.name:
            return Response(
                {'detail': "Valeur de confirmation incorrecte. Aucune suppression n'a été effectuée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            record = self.deletion_service.delete_tenant(tenant.id, actor=request.user)
        except TenantAlreadyBeingDeletedError:
            return Response(
                {'detail': "Une suppression définitive est déjà en cours pour cet établissement."},
                status=status.HTTP_409_CONFLICT,
            )
        except Exception as exc:  # Archivage/validation/nettoyage échoué — TenantDeletionService a déjà audité le détail.
            return Response(
                {
                    'detail': "Suppression définitive échouée — aucune ressource n'a été détruite au-delà de ce qui est documenté.",
                    'error': str(exc),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {
                'deletion_record_id': str(record.id),
                'tenant_id': str(record.tenant_id),
                'tenant_identifier': record.tenant_identifier,
                'status': record.status,
                'archive_reference': record.archive_reference,
                'completed_at': record.completed_at,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'], url_path='provision')
    def provision(self, request, id=None):
        """
        POST /tenants/{id}/provision/ — Tenant Provisioning (Phase 7).

        Réservé au PLATFORM_ADMIN (permission de classe, comme le reste
        de ce ViewSet) : c'est une opération d'infrastructure, jamais
        accessible à un rôle métier tenant-scope (§14 de la tâche).

        Corps attendu : `{"services": ["PERSONNEL", ...]}`. Toujours
        200 si la demande elle-même est valide (tenant + tous les
        services existent et sont ACTIVE) — le corps de la réponse
        détaille alors le résultat PAR service (ACTIVE/FAILED/SKIPPED),
        un échec physique sur un service n'étant jamais une raison de
        renvoyer une erreur HTTP globale (voir §10 de la tâche).
        400/404/409 uniquement si la demande elle-même est invalide
        (tenant introuvable, tenant inactif, service inconnu/inactif) —
        dans ce cas, AUCUNE ressource n'est créée.
        """
        tenant = self.get_object()

        body_serializer = TenantProvisionRequestSerializer(data=request.data)
        body_serializer.is_valid(raise_exception=True)
        service_codes = body_serializer.validated_data['services']

        orchestrator = ProvisioningOrchestrator()
        try:
            results = orchestrator.provision(tenant.id, service_codes)
        except TenantNotFoundForProvisioningError:
            return Response(status=status.HTTP_404_NOT_FOUND)
        except TenantNotActiveForProvisioningError as exc:
            return Response(
                {'detail': str(exc)}, status=status.HTTP_409_CONFLICT,
            )
        except UnknownServiceError as exc:
            return Response(
                {'detail': str(exc), 'service': exc.service_code}, status=status.HTTP_400_BAD_REQUEST,
            )
        except ServiceNotActiveError as exc:
            return Response(
                {'detail': str(exc), 'service': exc.service_code}, status=status.HTTP_409_CONFLICT,
            )

        self._log(
            AdminAction.TENANT_PROVISIONED, tenant,
            f"Provisioning déclenché pour {', '.join(service_codes)}.",
            results={result.service_code: result.status for result in results},
        )

        return Response(
            {
                'tenant': str(tenant.id),
                'results': [
                    {
                        'service': result.service_code,
                        'status': result.status,
                        'database_name': result.database_name,
                        'detail': result.detail,
                    }
                    for result in results
                ],
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'], url_path='provision-admin')
    def provision_admin(self, request, id=None):
        """
        POST /tenants/{id}/provision-admin/ — Cycle de vie du tenant,
        Phase 2 : crée le compte administrateur initial de l'établissement
        et lui envoie son email d'accès.

        Préalable : la base PERSONNEL du tenant doit être ACTIVE (le
        compte administrateur vit dans cette base — voir
        service-personnel/api/models.py::Admin) — 409 explicite sinon,
        jamais une tentative de création dans le vide.

        Toujours 200 si la requête elle-même est valide : le corps
        détaille le résultat de CHAQUE sous-étape (`admin_created`,
        `email_sent`) — un échec de l'une n'empêche jamais de rapporter
        honnêtement l'état de l'autre (même principe que /provision/,
        jamais un faux succès global).
        """
        tenant = self.get_object()

        body_serializer = TenantProvisionAdminRequestSerializer(data=request.data)
        body_serializer.is_valid(raise_exception=True)
        payload = body_serializer.validated_data

        personnel_db = TenantDatabaseService().get_for_tenant_and_service(tenant.id, 'PERSONNEL')
        if personnel_db is None or personnel_db.status != TenantDatabaseStatus.ACTIVE:
            return Response(
                {'detail': "La base PERSONNEL de cet établissement n'est pas encore provisionnée (ACTIVE)."},
                status=status.HTTP_409_CONFLICT,
            )

        admin_created = False
        admin_detail = None
        email_sent = False
        email_detail = None
        admin_email = payload['email']

        try:
            result = create_first_admin(
                tenant.id, nom=payload['nom'], prenom=payload.get('prenom', ''), email=admin_email,
            )
            admin_created = bool(result.get('created', True))
            admin_exists = not admin_created
            activation_token = result.get('activation_token')
        except AdminProvisioningError as exc:
            admin_detail = str(exc)
            activation_token = None
            admin_exists = False

        if admin_created and activation_token:
            establishment_url = settings.TENANT_ESTABLISHMENT_URL_TEMPLATE.format(identifier=tenant.identifier)
            # Onboarding admin sécurisé : le lien pointe vers l'établissement
            # RÉELLEMENT créé (jamais une URL générique) — voir §4.4 de la
            # mission. `tenant.id` (jamais l'identifier) est le paramètre
            # attendu par AdminActivationVerifyView/CompleteView côté
            # service-personnel, pour le routage multi-base.
            activation_url = f"{establishment_url}/activation-admin?tenant_id={tenant.id}&token={activation_token}"
            try:
                send_tenant_admin_welcome_email(
                    tenant_name=tenant.name, establishment_url=establishment_url,
                    admin_email=admin_email, activation_url=activation_url,
                )
                email_sent = True
            except Exception as exc:  # backend d'email potentiellement mal configuré (SMTP prod)
                email_detail = str(exc)

        self._log(
            AdminAction.TENANT_ADMIN_PROVISIONED, tenant,
            f"Compte administrateur provisionné pour {admin_email}.",
            admin_created=admin_created, email_sent=email_sent,
        )

        return Response({
            'tenant': str(tenant.id),
            'admin_created': admin_created,
            'admin_exists': admin_exists,
            'admin_detail': admin_detail,
            'email_sent': email_sent,
            'email_detail': email_detail,
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get', 'patch'], url_path='primary-admin')
    def primary_admin(self, request, id=None):
        """Expose le profil minimal du premier admin, jamais ses secrets."""
        tenant = self.get_object()
        if request.method == 'PATCH':
            payload = {key: request.data[key] for key in ('nom', 'prenom', 'email', 'username') if key in request.data}
            try:
                return Response(update_primary_tenant_admin(tenant.id, payload))
            except AdminProvisioningError as exc:
                message = str(exc)
                return Response({'detail': message}, status=status.HTTP_409_CONFLICT if '409' in message else status.HTTP_400_BAD_REQUEST)
        try:
            return Response(get_primary_tenant_admin(tenant.id))
        except AdminProvisioningError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    @action(detail=True, methods=['post'], url_path='resend-admin-activation')
    def resend_admin_activation(self, request, id=None):
        tenant = self.get_object()
        try:
            result = resend_admin_activation(tenant.id, email=request.data.get('email'))
        except AdminProvisioningError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_409_CONFLICT)
        if not result.get('activation_token'):
            return Response({'detail': "Ce compte n'est pas en attente d'activation."}, status=status.HTTP_409_CONFLICT)
        establishment_url = settings.TENANT_ESTABLISHMENT_URL_TEMPLATE.format(identifier=tenant.identifier)
        activation_url = f"{establishment_url}/activation-admin?tenant_id={tenant.id}&token={result['activation_token']}"
        try:
            send_tenant_admin_welcome_email(
                tenant_name=tenant.name, establishment_url=establishment_url,
                admin_email=result['email'], activation_url=activation_url,
            )
        except Exception as exc:
            return Response({'detail': "Le nouvel email d'activation n'a pas pu être envoyé.", 'error': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        return Response({'email_sent': True, 'email': result['email']})

    @action(detail=False, methods=['get'], url_path='resolve', permission_classes=[IsInternalService])
    def resolve(self, request):
        """
        GET /tenants/resolve/?identifier=<identifier>  — utilisé par la Gateway
        GET /tenants/resolve/?id=<uuid>                — utilisé par tout appelant
             interne qui connaît déjà le tenant_id mais pas l'identifier (ex:
             clinical-agent, qui reçoit tenant_id via X-Tenant-ID, jamais un
             hostname). Un seul des deux paramètres doit être fourni.

        Réservé à la communication interne (jeton interne requis, IsInternalService).
        """
        identifier = request.query_params.get('identifier')
        tenant_id = request.query_params.get('id')

        if not identifier and not tenant_id:
            return Response(
                {'detail': "Le paramètre 'identifier' ou 'id' est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if identifier:
            tenant = self.service.get_tenant_by_identifier(identifier)
        else:
            try:
                tenant = self.service.get_tenant(tenant_id)
            except (Tenant.DoesNotExist, ValueError, ValidationError):
                tenant = None

        if tenant is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        return Response(TenantResolutionSerializer(tenant).data)

    @action(detail=False, methods=['get'], url_path='public-info', permission_classes=[AllowAny], authentication_classes=[])
    def public_info(self, request):
        """
        GET /tenants/tenants/public-info/?identifier=<identifier>

        SEUL endpoint public (non authentifié) de ce module — accès
        tenant/landing (Cycle de vie du tenant) : permet à la landing et à
        la page de login, servies AVANT toute authentification, de savoir
        si l'`identifier` déduit du hostname correspond à un établissement
        réel, et d'afficher son nom/logo. Réutilise exactement la même
        recherche que `resolve` (`get_tenant_by_identifier`), jamais une
        deuxième logique de résolution parallèle.

        404 si l'identifiant ne correspond à AUCUN tenant — le frontend
        doit alors bloquer l'accès (page "Établissement introuvable"),
        jamais afficher une landing/un login générique à sa place. Ne
        distingue PAS un tenant suspendu d'un tenant actif (les deux
        renvoient 200) : seule l'EXISTENCE est en jeu ici, la suspension
        reste appliquée ailleurs (login, accès applicatif) — un
        établissement suspendu doit pouvoir continuer à afficher sa
        landing/son login, l'utilisateur étant de toute façon bloqué à la
        tentative de connexion.

        N'expose que `name`/`identifier`/`logo_display_url`
        (TenantPublicInfoSerializer) — jamais `id`, `status`, ni aucun
        champ de configuration.
        """
        identifier = request.query_params.get('identifier')
        if not identifier:
            return Response(
                {'detail': "Le paramètre 'identifier' est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tenant = self.service.get_tenant_by_identifier(identifier)
        if tenant is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        return Response(TenantPublicInfoSerializer(tenant).data)

    @property
    def functional_service_service(self) -> TenantFunctionalServiceService:
        return TenantFunctionalServiceService()

    @action(
        detail=False, methods=['get'], url_path='functional-services/resolve',
        permission_classes=[IsInternalService],
    )
    def functional_services_resolve(self, request):
        """
        GET /tenants/functional-services/resolve/?tenant=<uuid>&code=<code>

        Réservé à la communication interne (même jeton partagé que les
        autres actions `resolve` de ce module) — utilisé par
        service-personnel/Medical-Monitoring pour savoir si un service
        fonctionnel est activé pour un tenant AVANT d'autoriser une
        opération métier (Activation/désactivation de service — cycle de
        vie du tenant, Phase 2, §12-15). Retourne `{"enabled": bool}` ;
        404 si le tenant ou le code de service est inconnu — ne devine
        jamais une valeur par défaut à ce niveau (c'est
        `TenantFunctionalServiceService.list_for_tenant`, en aval, qui
        porte la règle "absent = activé par défaut").
        """
        tenant_id = request.query_params.get('tenant')
        code = request.query_params.get('code')
        if not tenant_id or not code:
            return Response(
                {'detail': "Les paramètres 'tenant' et 'code' sont requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            tenant = self.service.get_tenant(tenant_id)
        except (Tenant.DoesNotExist, ValueError, ValidationError):
            return Response(status=status.HTTP_404_NOT_FOUND)

        entries = {item['code']: item['enabled'] for item in self.functional_service_service.list_for_tenant(tenant.id)}
        if code not in entries:
            return Response(status=status.HTTP_404_NOT_FOUND)

        return Response({'enabled': entries[code]})

    @action(
        detail=False, methods=['get'], url_path='functional-services/mine',
        permission_classes=[IsAuthenticated],
    )
    def my_functional_services(self, request):
        """
        GET /tenants/functional-services/mine/ — Cycle de vie du tenant,
        Phase 2 : libre-service, pour n'importe quel utilisateur
        AUTHENTIFIÉ (pas seulement PLATFORM_ADMIN) tenant-scope. Retourne
        la configuration de SON PROPRE tenant (dérivé de `X-Tenant-ID`,
        jamais d'un identifiant fourni par le client) — jamais celle d'un
        autre tenant.

        Sert par exemple à un administrateur d'établissement pour savoir,
        depuis le frontend hospitalier, quels services fonctionnels sont
        réellement disponibles pour lui (ex : ne pas proposer « Pharmacien »
        dans un formulaire de création de personnel si PHARMACIE est
        désactivé pour son établissement) — l'application réelle du
        blocage reste toujours côté backend (voir
        HasFunctionalServiceEnabled) ; ceci n'est qu'un affichage cohérent.

        404 si l'appelant n'a aucun tenant (PLATFORM_ADMIN, ou compte du
        pool non assigné) : il n'y a alors aucune configuration à montrer.
        """
        tenant_id = getattr(request.user, 'tenant_id', None)
        if not tenant_id:
            return Response(status=status.HTTP_404_NOT_FOUND)

        try:
            tenant = self.service.get_tenant(tenant_id)
        except (Tenant.DoesNotExist, ValueError, ValidationError):
            return Response(status=status.HTTP_404_NOT_FOUND)

        data = self.functional_service_service.list_for_tenant(tenant.id)
        return Response(TenantFunctionalServiceSerializer(data, many=True).data)

    @action(
        detail=False, methods=['get'], url_path='mine',
        permission_classes=[IsAuthenticated],
    )
    def mine(self, request):
        """
        GET /tenants/tenants/mine/ — libre-service, même principe que
        `my_functional_services` ci-dessus (tenant dérivé de
        `request.user.tenant_id`, jamais d'un identifiant fourni par le
        client). Sert au branding dynamique du frontend hospitalier
        (nom + logo de l'établissement dans les sidebars) — réutilise
        `TenantSerializer` tel quel, aucun nouveau modèle ni nouvelle
        table : le nom/logo du tenant sont déjà stockés sur `Tenant`
        (voir Platform Admin, `EstablishmentDetailPage`/`LogoUploader`).

        404 si l'appelant n'a aucun tenant (PLATFORM_ADMIN, ou compte du
        pool non assigné).
        """
        tenant_id = getattr(request.user, 'tenant_id', None)
        if not tenant_id:
            return Response(status=status.HTTP_404_NOT_FOUND)

        try:
            tenant = self.service.get_tenant(tenant_id)
        except (Tenant.DoesNotExist, ValueError, ValidationError):
            return Response(status=status.HTTP_404_NOT_FOUND)

        return Response(TenantSerializer(tenant).data)

    # ------------------------------------------------------------------
    # Réglages métier par établissement (versionnés) — voir parametres_catalogue.py.
    # Document de l'Axe 1, section 5.1 : l'administrateur de la plateforme règle à la
    # création, puis l'administrateur de l'établissement en exploitation. Le directeur
    # consulte les réglages et leur historique.
    # ------------------------------------------------------------------
    ROLES_MODIFIER_REGLAGES = ('Admin',)
    ROLES_HISTORIQUE_REGLAGES = ('Admin', 'Directeur')

    def _tenant_courant(self, request):
        tenant_id = getattr(request.user, 'tenant_id', None)
        if not tenant_id:
            return None
        try:
            return self.service.get_tenant(tenant_id)
        except (Tenant.DoesNotExist, ValueError, ValidationError):
            return None

    @staticmethod
    def _a_un_role(request, roles):
        return any(r in (getattr(request.user, 'roles', None) or []) for r in roles)

    @staticmethod
    def _presentation_reglages(tenant, peut_modifier):
        from . import parametres
        autres = Tenant.objects.exclude(id=tenant.id).order_by('name')
        return dict(
            parametres.en_vigueur(tenant),
            catalogue=parametres.catalogue_public(),
            categories=parametres.categories(),
            peut_modifier=peut_modifier,
            etablissements=[{'identifier': t.identifier, 'name': t.name} for t in autres],
        )

    @action(
        detail=False, methods=['get'], url_path='parametres/resolve',
        permission_classes=[IsInternalService],
    )
    def parametres_resolve(self, request):
        """
        GET /tenants/parametres/resolve/?tenant=<uuid>[&version=<n>]

        Appel interne (jeton partagé) : les services métier lisent ici les
        réglages en vigueur, ou ceux d'une version précise (celle d'une
        visite), avec les surcharges par service et par praticien.
        404 si l'établissement ou la version n'existe pas.
        """
        from . import parametres
        tenant_id = request.query_params.get('tenant')
        if not tenant_id:
            return Response({'detail': "Le paramètre 'tenant' est requis."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            tenant = self.service.get_tenant(tenant_id)
        except (Tenant.DoesNotExist, ValueError, ValidationError):
            return Response(status=status.HTTP_404_NOT_FOUND)
        numero = request.query_params.get('version')
        if numero not in (None, ''):
            try:
                resultat = parametres.version(tenant, int(numero))
            except ValueError:
                return Response({'detail': 'Version invalide.'}, status=status.HTTP_400_BAD_REQUEST)
            if resultat is None:
                return Response(status=status.HTTP_404_NOT_FOUND)
            return Response(resultat)
        return Response(parametres.en_vigueur(tenant))

    @action(
        detail=False, methods=['get', 'patch'], url_path='parametres/mine',
        permission_classes=[IsAuthenticated],
    )
    def my_parametres(self, request):
        """
        GET  /tenants/parametres/mine/ : réglages de SON établissement (tout utilisateur connecté).
        PATCH /tenants/parametres/mine/ {"valeurs": {...}, "surcharges": {...}, "motif": "..."} :
        nouvelle version, réservée à l'administrateur de l'établissement.
        """
        tenant = self._tenant_courant(request)
        if tenant is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        peut_modifier = self._a_un_role(request, self.ROLES_MODIFIER_REGLAGES)
        if request.method == 'PATCH':
            if not peut_modifier:
                return Response({'detail': "Seul l'administrateur de l'établissement peut modifier ses "
                                           "réglages."}, status=status.HTTP_403_FORBIDDEN)
            return self._modifier_parametres(request, tenant)
        return Response(self._presentation_reglages(tenant, peut_modifier))

    @action(
        detail=False, methods=['get'], url_path='parametres/mine/historique',
        permission_classes=[IsAuthenticated],
    )
    def my_parametres_historique(self, request):
        """
        GET /tenants/parametres/mine/historique/ : versions des réglages de SON établissement
        (qui, quand, pourquoi, ce qui a changé), pour l'administrateur ou le directeur.
        """
        from . import parametres
        tenant = self._tenant_courant(request)
        if tenant is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if not self._a_un_role(request, self.ROLES_HISTORIQUE_REGLAGES):
            return Response({'detail': "Seul l'administrateur ou le directeur de l'établissement peut "
                                       "consulter l'historique des réglages."}, status=status.HTTP_403_FORBIDDEN)
        return Response(parametres.historique(tenant))

    @action(detail=True, methods=['get', 'patch'], url_path='parametres')
    def parametres_etablissement(self, request, id=None):
        """GET/PATCH /tenants/{id}/parametres/ : réglages d'un établissement (administrateur de la plateforme)."""
        tenant = self.get_object()
        if request.method == 'PATCH':
            return self._modifier_parametres(request, tenant)
        return Response(self._presentation_reglages(tenant, True))

    @action(detail=True, methods=['get'], url_path='parametres/historique')
    def parametres_etablissement_historique(self, request, id=None):
        """GET /tenants/{id}/parametres/historique/ (administrateur de la plateforme)."""
        from . import parametres
        return Response(parametres.historique(self.get_object()))

    @action(detail=True, methods=['post'], url_path='parametres/initialiser')
    def parametres_initialiser(self, request, id=None):
        """
        POST /tenants/{id}/parametres/initialiser/ {"modele": "<uuid>", "valeurs": {...}} :
        étape « Fonctionnement » de l'assistant de création (section 5.3) — première
        version, préremplie par le modèle d'établissement choisi.
        """
        from . import parametres
        from .models import ModeleEtablissement
        tenant = self.get_object()
        modele = None
        if request.data.get('modele'):
            modele = ModeleEtablissement.objects.filter(id=request.data['modele']).first()
            if modele is None:
                return Response({'detail': "Modèle d'établissement introuvable."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            resultat = parametres.initialiser(
                tenant, modele=modele, valeurs=request.data.get('valeurs') or {},
                auteur=getattr(request.user, 'email', '') or '', acteur=request.user)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultat, status=status.HTTP_201_CREATED)

    def _modifier_parametres(self, request, tenant):
        from . import parametres
        donnees = request.data if isinstance(request.data, dict) else {}
        auteur = getattr(request.user, 'email', '') or str(getattr(request.user, 'id', '') or '')
        try:
            resultat = parametres.modifier(
                tenant, donnees.get('valeurs'), auteur=auteur, motif=donnees.get('motif', ''),
                surcharges=donnees.get('surcharges'), acteur=request.user)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultat, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='functional-services')
    def functional_services(self, request, id=None):
        """
        GET /tenants/{id}/functional-services/ — Tenant Configuration,
        catégorie "Services".

        Retourne CHAQUE service du catalogue produit (`FunctionalService`)
        avec son état activé/désactivé pour ce tenant précis — jamais une
        configuration partagée entre tenants (voir
        `TenantFunctionalServiceService.list_for_tenant`).
        """
        tenant = self.get_object()
        data = self.functional_service_service.list_for_tenant(tenant.id)
        return Response(TenantFunctionalServiceSerializer(data, many=True).data)

    @action(detail=True, methods=['post'], url_path='functional-services/bulk')
    def bulk_set_functional_services(self, request, id=None):
        """
        POST /tenants/{id}/functional-services/bulk/ — Étape 3 du wizard
        de création de tenant : enregistre en un seul appel l'état de
        chaque service fonctionnel coché/décoché.

        Corps attendu : `{"services": [{"code": "PHARMACIE", "enabled": true}, ...]}`.
        400 si un code est absent du catalogue (aucune ligne écrite dans
        ce cas — voir `TenantFunctionalServiceService.bulk_set`).
        """
        tenant = self.get_object()

        body_serializer = TenantFunctionalServiceBulkSerializer(data=request.data)
        body_serializer.is_valid(raise_exception=True)
        pairs = [(item['code'], item['enabled']) for item in body_serializer.validated_data['services']]

        return self._apply_functional_service_pairs(tenant, pairs)  # notify=False : création initiale, jamais un "changement" à signaler

    @action(detail=True, methods=['post'], url_path='functional-services/bulk-confirmed')
    def bulk_set_functional_services_confirmed(self, request, id=None):
        """
        POST /tenants/{id}/functional-services/bulk-confirmed/ — même
        opération que `bulk_set_functional_services` ci-dessus, mais pour
        un établissement DÉJÀ EN PRODUCTION (fiche d'un tenant existant,
        `ServicesConfigSection.jsx`) : double confirmation renforcée
        (mission dédiée).

        Distincte de `bulk_set_functional_services` (wizard de création,
        INCHANGÉ, aucune confirmation exigée — mission, §5.2 exclusion
        explicite de l'étape 3) précisément pour ne jamais imposer cette
        contrainte à la création d'un tenant.

        Si au moins un service est DÉSACTIVÉ dans le corps, `confirmation`
        est obligatoire et doit correspondre exactement aux codes désactivés
        triés et joints par une virgule (ex: un seul service désactivé →
        juste son code, comme dans l'exemple de la mission). Activer un ou
        plusieurs services sans en désactiver aucun n'exige rien de plus
        qu'avant (action non destructive).
        """
        tenant = self.get_object()

        body_serializer = TenantFunctionalServiceBulkSerializer(data=request.data)
        body_serializer.is_valid(raise_exception=True)
        pairs = [(item['code'], item['enabled']) for item in body_serializer.validated_data['services']]

        disabled_codes = sorted(code for code, enabled in pairs if not enabled)
        if disabled_codes:
            expected = ','.join(disabled_codes)
            if request.data.get('confirmation') != expected:
                return Response(
                    {'detail': "Valeur de confirmation incorrecte. Aucune modification n'a été effectuée."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return self._apply_functional_service_pairs(tenant, pairs, notify=True)  # établissement déjà en production : notifier

    def _apply_functional_service_pairs(self, tenant, pairs, *, notify=False):
        """
        Partagé par `bulk_set_functional_services` (wizard) et
        `bulk_set_functional_services_confirmed` (fiche établissement) —
        UNE SEULE implémentation de l'écriture réelle, de l'audit et de
        l'invalidation de cache : la double confirmation renforcée ne
        touche jamais à cette logique métier.

        `notify=True` UNIQUEMENT depuis `bulk_set_functional_services_confirmed`
        (mission dédiée, notifications email) : la sélection initiale des
        services à l'étape 3 du wizard de création n'est jamais un
        "changement" à signaler à un administrateur qui n'a souvent même
        pas encore de compte actif à ce stade.
        """
        try:
            self.functional_service_service.bulk_set(tenant.id, pairs)
        except UnknownFunctionalServiceError as exc:
            return Response(
                {'detail': str(exc), 'service': exc.code}, status=status.HTTP_400_BAD_REQUEST,
            )
        except ImmutableFunctionalServiceError as exc:
            return Response(
                {'detail': str(exc), 'service': exc.code}, status=status.HTTP_400_BAD_REQUEST,
            )

        self._log(
            AdminAction.FUNCTIONAL_SERVICES_BULK_SET, tenant,
            f"{len(pairs)} service(s) configuré(s) en masse.",
            services={code: enabled for code, enabled in pairs},
        )

        # Invalidation active du cache (Cycle de vie du tenant, Phase 3) —
        # ne plus attendre le TTL des services consommateurs pour que le
        # changement soit réellement pris en compte.
        for code, _enabled in pairs:
            invalidate_functional_service_cache(tenant.id, code)

        if notify:
            for code, enabled in pairs:
                self._notify_service_toggle(tenant, code, enabled)

        data = self.functional_service_service.list_for_tenant(tenant.id)
        return Response(TenantFunctionalServiceSerializer(data, many=True).data, status=status.HTTP_200_OK)

    @action(
        detail=True, methods=['patch'],
        url_path=r'functional-services/(?P<service_code>[A-Z0-9_]+)',
    )
    def toggle_functional_service(self, request, id=None, service_code=None):
        """
        PATCH /tenants/{id}/functional-services/{service_code}/ — active
        ou désactive UN service fonctionnel pour ce tenant (page
        Établissement > Configuration > Services, hors wizard de création).
        """
        tenant = self.get_object()

        body_serializer = TenantFunctionalServiceToggleSerializer(data=request.data)
        body_serializer.is_valid(raise_exception=True)
        enabled = body_serializer.validated_data['enabled']

        try:
            self.functional_service_service.set_service(tenant.id, service_code, enabled)
        except UnknownFunctionalServiceError as exc:
            return Response(
                {'detail': str(exc), 'service': exc.code}, status=status.HTTP_400_BAD_REQUEST,
            )
        except ImmutableFunctionalServiceError as exc:
            return Response(
                {'detail': str(exc), 'service': exc.code}, status=status.HTTP_400_BAD_REQUEST,
            )

        self._log(
            AdminAction.FUNCTIONAL_SERVICE_TOGGLED, tenant,
            f"Service {service_code} {'activé' if enabled else 'désactivé'}.",
            service=service_code, enabled=enabled,
        )

        # Invalidation active du cache (Cycle de vie du tenant, Phase 3).
        invalidate_functional_service_cache(tenant.id, service_code)

        self._notify_service_toggle(tenant, service_code, enabled)

        data = self.functional_service_service.list_for_tenant(tenant.id)
        return Response(TenantFunctionalServiceSerializer(data, many=True).data, status=status.HTTP_200_OK)

    def _notify_service_toggle(self, tenant, service_code, enabled):
        """
        Notification email (mission dédiée) partagée par `toggle_functional_service`
        et `_apply_functional_service_pairs` — best-effort, jamais avant que
        l'opération métier et l'invalidation de cache n'aient réussi (§8).
        """
        recipient_emails = get_tenant_admin_emails(tenant.id)
        service_name = FunctionalService.objects.filter(code=service_code).values_list('name', flat=True).first() or service_code
        if enabled:
            send_service_enabled_email(tenant_name=tenant.name, service_name=service_name, recipient_emails=recipient_emails)
        else:
            send_service_disabled_email(tenant_name=tenant.name, service_name=service_name, recipient_emails=recipient_emails)

    @action(
        detail=True, methods=['post', 'delete'], url_path='logo',
        parser_classes=[MultiPartParser, FormParser],
    )
    def logo(self, request, id=None):
        """
        POST /tenants/{id}/logo/   (multipart, champ `file`) — remplace le logo.
        DELETE /tenants/{id}/logo/ — supprime le logo.

        Upload réel (Cycle de vie du tenant, Phase 2) : stockage disque
        local (FileSystemStorage), aucun object storage — voir
        Tenant.logo. Validation de type/taille faite ici plutôt que dans
        un serializer dédié : c'est la seule route qui manipule ce champ.
        """
        tenant = self.get_object()

        if request.method == 'DELETE':
            tenant = self.service.remove_logo(tenant.id)
            self._log(AdminAction.TENANT_LOGO_REMOVED, tenant, "Logo supprimé.")
            return Response(TenantSerializer(tenant, context={'request': request}).data)

        uploaded_file = request.FILES.get('file')
        if uploaded_file is None:
            return Response({'detail': "Le champ 'file' est requis."}, status=status.HTTP_400_BAD_REQUEST)
        if not (uploaded_file.content_type or '').startswith('image/'):
            return Response({'detail': "Le fichier doit être une image."}, status=status.HTTP_400_BAD_REQUEST)
        max_bytes = 2 * 1024 * 1024
        if uploaded_file.size > max_bytes:
            return Response({'detail': "Le fichier dépasse la taille maximale (2 Mo)."}, status=status.HTTP_400_BAD_REQUEST)

        tenant = self.service.set_logo(tenant.id, uploaded_file)
        self._log(AdminAction.TENANT_LOGO_UPDATED, tenant, "Logo mis à jour.")
        return Response(TenantSerializer(tenant, context={'request': request}).data)


class FunctionalServiceViewSet(mixins.ListModelMixin,
                                mixins.RetrieveModelMixin,
                                viewsets.GenericViewSet):
    """
    Catalogue des services fonctionnels de FullTang (Tenant Configuration).

    Endpoints exposés :
        GET /api/functional-services/       → lister le catalogue
        GET /api/functional-services/{code}/ → consulter un service

    Lecture seule dans cette phase : le catalogue est seedé par migration
    (`0009_seed_functional_services.py`) — voir `FunctionalService.__doc__`
    pour la distinction avec `PlatformServiceViewSet` (microservices
    techniques). Réservé au PLATFORM_ADMIN comme le reste du Tenant
    Management.
    """

    queryset = FunctionalService.objects.all()
    serializer_class = FunctionalServiceSerializer
    lookup_field = 'code'
    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    def get_queryset(self):
        status_filter = self.request.query_params.get('status')
        service = TenantFunctionalServiceService()
        return service.list_catalog(status=status_filter)


class PlatformServiceViewSet(mixins.CreateModelMixin,
                              mixins.ListModelMixin,
                              mixins.RetrieveModelMixin,
                              viewsets.GenericViewSet):
    """
    Catalogue des services de la plateforme (Phase 5).

    Endpoints exposés :
        POST   /api/platform-services/       → enregistrer un nouveau service
        GET    /api/platform-services/       → lister les services
        GET    /api/platform-services/{code}/ → consulter un service

    Réservé au PLATFORM_ADMIN : ajouter un service au catalogue est une
    opération de plateforme, jamais une action tenant-scope. Aucune
    suppression ni mise à jour exposées à ce stade — un service, une
    fois créé, n'a pas vocation à être renommé (son `code` doit rester
    stable, voir PlatformService).
    """

    queryset = PlatformService.objects.all()
    serializer_class = PlatformServiceSerializer
    lookup_field = 'code'
    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    @property
    def catalog(self) -> PlatformServiceCatalog:
        return PlatformServiceCatalog()

    def get_queryset(self):
        status_filter = self.request.query_params.get('status')
        return self.catalog.list_services(status=status_filter)

    def perform_create(self, serializer):
        service = self.catalog.register_service(
            code=serializer.validated_data['code'],
            name=serializer.validated_data['name'],
        )
        serializer.instance = service


class TenantDatabaseViewSet(mixins.CreateModelMixin,
                             mixins.ListModelMixin,
                             mixins.RetrieveModelMixin,
                             mixins.UpdateModelMixin,
                             viewsets.GenericViewSet):
    """
    Association Tenant + Service → Database (Phase 5 — Tenant Database
    Management, modèle "Database per Tenant per Service").

    Endpoints exposés :
        POST   /api/tenant-databases/               → déclarer une configuration
        GET    /api/tenant-databases/                → lister (filtrable par
                                                         ?tenant=, ?service=, ?status=)
        GET    /api/tenant-databases/{id}/            → consulter une configuration
        PATCH  /api/tenant-databases/{id}/            → modifier database_name/
                                                         host/port/secret_reference
        PATCH  /api/tenant-databases/{id}/status/     → changer le statut logique

    Réservé au PLATFORM_ADMIN : ce sont des informations d'infrastructure
    sensibles (host, port, secret_reference). Un administrateur
    d'établissement (rôle ADMIN, tenant-scope) n'a accès à aucune
    opération de ce ViewSet — voir permissions.py (IsPlatformAdmin,
    réutilisée telle quelle, aucun nouveau système RBAC introduit).

    Ce que ce ViewSet ne fait PAS : créer/modifier/supprimer une base
    PostgreSQL physique, ni router une requête vers elle. Il ne fait que
    gérer l'enregistrement déclaratif.
    """

    queryset = TenantDatabase.objects.select_related('tenant', 'service').all()
    serializer_class = TenantDatabaseSerializer
    lookup_field = 'id'
    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    @property
    def service(self) -> TenantDatabaseService:
        return TenantDatabaseService()

    def get_serializer_class(self):
        # tenant/service ne sont modifiables qu'à la création — voir
        # TenantDatabaseUpdateSerializer.
        if self.action in ('update', 'partial_update'):
            return TenantDatabaseUpdateSerializer
        return TenantDatabaseSerializer

    def get_queryset(self):
        params = self.request.query_params
        return self.service.list_tenant_databases(
            tenant_id=params.get('tenant'),
            service_code=params.get('service'),
            status=params.get('status'),
        )

    def perform_create(self, serializer):
        data = serializer.validated_data
        instance = self.service.create_tenant_database(
            tenant_id=data['tenant'].id,
            service_code=data['service'].code,
            database_name=data['database_name'],
            host=data['host'],
            port=data.get('port', 5432),
            secret_reference=data['secret_reference'],
        )
        serializer.instance = instance

    def perform_update(self, serializer):
        instance = self.service.update_tenant_database(serializer.instance.id, **serializer.validated_data)
        serializer.instance = instance

    @action(detail=True, methods=['patch'], url_path='status')
    def update_status(self, request, id=None):
        """PATCH /tenant-databases/{id}/status/ — change le statut logique (aucune action physique)."""
        instance = self.get_object()

        serializer = TenantDatabaseStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data['status']

        updated = self.service.set_status(instance.id, new_status)

        return Response(TenantDatabaseSerializer(updated).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='resolve', permission_classes=[IsInternalService])
    def resolve(self, request):
        """
        GET /tenant-databases/resolve/?tenant=<uuid>&service=<code>

        Réservé aux microservices FullTang (Phase 6 : Dynamic Database
        Routing) — même mécanisme que GET /tenants/resolve/ (jeton
        interne partagé). Retourne 404 si aucune configuration n'existe
        pour ce couple ; ne devine jamais une base de repli.
        """
        tenant_id = request.query_params.get('tenant')
        service_code = request.query_params.get('service')
        if not tenant_id or not service_code:
            return Response(
                {'detail': "Les paramètres 'tenant' et 'service' sont requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tenant_database = self.service.get_for_tenant_and_service(tenant_id, service_code)
        if tenant_database is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        return Response(TenantDatabaseResolutionSerializer(tenant_database).data)

    @action(detail=False, methods=['get'], url_path='resolve-active', permission_classes=[IsInternalService])
    def resolve_active(self, request):
        """
        GET /tenant-databases/resolve-active/?service=<code>

        Énumère toutes les configurations ACTIVE pour un service donné —
        nécessaire au rattrapage périodique de clinical-agent
        (`/sync/all`), qui doit savoir explicitement quels tenants ont une
        base MEDICAL active plutôt que de deviner ou de parcourir un
        registre auquel il n'a pas accès directement. Réservé à la
        communication interne (même jeton partagé que `resolve`).

        Ne remplace PAS `resolve` (résolution ponctuelle d'un couple
        tenant+service) : cette action sert uniquement l'énumération
        explicite et contrôlée décrite par la tâche (Phase 10 — jamais un
        parcours implicite de "toutes les bases").
        """
        service_code = request.query_params.get('service')
        if not service_code:
            return Response(
                {'detail': "Le paramètre 'service' est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tenant_databases = self.service.list_tenant_databases(
            service_code=service_code, status=TenantDatabaseStatus.ACTIVE,
        )
        return Response([
            {
                'tenant_id': str(td.tenant_id),
                **TenantDatabaseResolutionSerializer(td).data,
            }
            for td in tenant_databases
        ])


class PlatformAdminAuthVerifyView(APIView):
    """
    POST /api/platform-admin/login/ — vérifie des identifiants PLATFORM_ADMIN.

    Symétrique de `service-personnel/api/views.py::AuthVerifyView` : appelée
    par la Gateway (jamais directement par un client), précède toute
    authentification DRF (pas de jeton à ce stade), ne fait confiance à
    aucun rôle fourni par l'appelant — le rôle `PLATFORM_ADMIN` n'est
    renvoyé QUE si l'email/mot de passe correspondent à un `PlatformAdmin`
    actif. Réponse au même format que `AuthVerifyView` ({id, email, roles,
    nom, prenom}) pour que la Gateway puisse minter le JWT de la même
    façon, sans code spécifique.

    Un PLATFORM_ADMIN n'a et n'aura jamais de `tenant_id` — ce champ est
    absent de la réponse (la Gateway construit alors un JWT sans
    `tenant_id`, exactement comme pour un compte du pool non assigné).
    """
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        email = (request.data.get('email') or '').strip().lower()
        password = request.data.get('password')

        if not email or not password:
            return Response(
                {'detail': "Email et mot de passe requis."}, status=status.HTTP_400_BAD_REQUEST,
            )

        admin = PlatformAdmin.objects.filter(email=email, is_active=True).first()
        if admin is None or not check_password(password, admin.password):
            return Response({'detail': "Identifiants invalides"}, status=status.HTTP_401_UNAUTHORIZED)

        return Response({
            'id': str(admin.id),
            'email': admin.email,
            'roles': ['PLATFORM_ADMIN'],
            'nom': admin.nom,
            'prenom': admin.prenom,
        })


class AdminActionLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    GET /api/admin-logs/ — Logs d'administration (cycle de vie complet du
    tenant, Phase 2).

    Lecture seule : ce journal n'est jamais modifié depuis l'API, chaque
    ligne est écrite exclusivement par `TenantViewSet._log` (voir
    services.py::AdminActionLogService). Filtrable par
    ?tenant=<uuid>&actor=<texte>&action=<code>&date_from=<iso>&date_to=<iso>.
    """

    serializer_class = AdminActionLogSerializer
    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    @property
    def service(self) -> AdminActionLogService:
        return AdminActionLogService()

    def get_queryset(self):
        params = self.request.query_params
        return self.service.list_logs(
            tenant_id=params.get('tenant'),
            actor=params.get('actor'),
            action=params.get('action'),
            date_from=params.get('date_from'),
            date_to=params.get('date_to'),
        )


class ModeleEtablissementViewSet(viewsets.ModelViewSet):
    """
    /tenants/modeles-etablissement/ : modèles d'établissement (document de l'Axe 1,
    section 5.2), réservés à l'administrateur de la plateforme. Un modèle préremplit
    les réglages à la création ; il peut être dupliqué puis adapté.
    """
    permission_classes = [IsAuthenticated, IsPlatformAdmin]
    lookup_field = 'id'

    def get_queryset(self):
        from .models import ModeleEtablissement
        return ModeleEtablissement.objects.all()

    def get_serializer_class(self):
        from .serializers import ModeleEtablissementSerializer
        return ModeleEtablissementSerializer

    @action(detail=False, methods=['get'], url_path='catalogue')
    def catalogue(self, request):
        """Catalogue des réglages pour l'assistant de création et l'édition des modèles."""
        from . import parametres
        from .parametres_catalogue import CREATION
        return Response({'catalogue': parametres.catalogue_public(), 'categories': parametres.categories(),
                         'creation': list(CREATION)})

    @action(detail=True, methods=['post'], url_path='dupliquer')
    def dupliquer(self, request, id=None):
        from .models import ModeleEtablissement
        source = self.get_object()
        nom = (request.data.get('nom') or f"{source.nom} (copie)").strip()[:150]
        if ModeleEtablissement.objects.filter(nom=nom).exists():
            return Response({'detail': f"Un modèle « {nom} » existe déjà."}, status=status.HTTP_400_BAD_REQUEST)
        copie = ModeleEtablissement.objects.create(
            nom=nom, description=source.description, valeurs=dict(source.valeurs),
            a_demander=list(source.a_demander), ordre=source.ordre + 1)
        return Response(self.get_serializer(copie).data, status=status.HTTP_201_CREATED)

