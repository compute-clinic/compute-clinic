import uuid
from unittest.mock import MagicMock, patch

from django.contrib.auth.hashers import make_password
from django.test import RequestFactory, TestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .authentication import GatewayHeaderAuthentication
from .models import Admin, Medecin, ResponsableRH
from .tenant_routing.context import set_tenant_context

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()


def _create_medecin(email, password, tenant_id):
    """
    Utilisé par les tests Phase 3/4/5 (scoping par colonne tenant_id,
    pas encore le routing physique de base introduit en Phase 6).
    `.using('default')` contourne délibérément le Database Router : ces
    tests emploient des tenant_id aléatoires (uuid4()) non enregistrés
    dans le Tenant Registry, donc non routables réellement. Le VRAI
    routing, avec de vrais tenants enregistrés, est couvert séparément
    par TenantDatabaseRoutingTests plus bas dans ce fichier.
    """
    return Medecin.objects.using('default').create(
        nom="Dupont",
        prenom="Jean",
        date_naissance="1980-01-01",
        adresse="Yaoundé",
        email=email,
        contact="+237600000000",
        matricule=f"MED-{uuid.uuid4().hex[:8]}",
        date_embauche="2020-01-01",
        mot_de_passe=make_password(password),
        specialite="Cardiologie",
        numero_ordre="ONMC-0001",
        tenant_id=tenant_id,
    )


def _create_responsable_rh(email, password, tenant_id):
    return ResponsableRH.objects.using('default').create(
        nom="Ngono",
        prenom="Alice",
        date_naissance="1985-01-01",
        adresse="Yaoundé",
        email=email,
        contact="+237600000001",
        matricule=f"RH-{uuid.uuid4().hex[:8]}",
        date_embauche="2020-01-01",
        mot_de_passe=make_password(password),
        tenant_id=tenant_id,
    )


class AuthVerifyTenantScopingTests(APITestCase):
    """
    AuthVerifyView doit chercher l'utilisateur strictement dans le tenant
    fourni par la Gateway (jamais un pool global d'utilisateurs).

    Phase 6 : AuthVerifyView interroge désormais la base via le Database
    Router (comme toute vue tenant-scopée). Ces tests utilisent des
    tenant_id aléatoires non enregistrés dans le Tenant Registry — on
    neutralise donc la résolution physique de base (`ensure_connection_alias`
    → toujours 'default', comme avant Phase 6) pour rester focalisés sur
    ce qu'ils testent réellement : le filtrage (email, tenant_id). Le
    VRAI routing multi-bases est testé séparément (TenantDatabaseRoutingTests).
    """

    def setUp(self):
        patcher = patch('api.tenant_routing.router.ensure_connection_alias', return_value='default')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_login_succeeds_for_user_in_requested_tenant(self):
        _create_medecin("jean.dupont@fultang.local", "secret123", TENANT_A)

        response = self.client.post(
            "/api/auth/verify/",
            {"email": "jean.dupont@fultang.local", "password": "secret123", "tenant_id": str(TENANT_A)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "jean.dupont@fultang.local")

    def test_responsable_rh_can_login_by_email_in_its_tenant(self):
        _create_responsable_rh("rh@fultang.local", "secret123", TENANT_A)

        response = self.client.post(
            "/api/auth/verify/",
            {"email": "rh@fultang.local", "password": "secret123", "tenant_id": str(TENANT_A)},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["roles"], ["ResponsableRH"])

    def test_login_fails_when_user_exists_only_in_a_different_tenant(self):
        """CAS 5/9 : le même email existe dans le Tenant A ; une requête sur le Tenant B doit échouer."""
        _create_medecin("jean.dupont@fultang.local", "secret123", TENANT_A)

        response = self.client.post(
            "/api/auth/verify/",
            {"email": "jean.dupont@fultang.local", "password": "secret123", "tenant_id": str(TENANT_B)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_same_email_in_two_tenants_are_two_distinct_accounts(self):
        """CAS 9 : une même personne dans 2 établissements = 2 comptes, avec des mots de passe indépendants."""
        _create_medecin("jean.dupont@fultang.local", "password-tenant-a", TENANT_A)
        _create_medecin("jean.dupont@fultang.local", "password-tenant-b", TENANT_B)

        response_a = self.client.post(
            "/api/auth/verify/",
            {"email": "jean.dupont@fultang.local", "password": "password-tenant-a", "tenant_id": str(TENANT_A)},
            format="json",
        )
        self.assertEqual(response_a.status_code, status.HTTP_200_OK)

        # Le mot de passe du compte Tenant A ne doit jamais authentifier le compte Tenant B.
        response_wrong_password = self.client.post(
            "/api/auth/verify/",
            {"email": "jean.dupont@fultang.local", "password": "password-tenant-a", "tenant_id": str(TENANT_B)},
            format="json",
        )
        self.assertEqual(response_wrong_password.status_code, status.HTTP_401_UNAUTHORIZED)

        response_b = self.client.post(
            "/api/auth/verify/",
            {"email": "jean.dupont@fultang.local", "password": "password-tenant-b", "tenant_id": str(TENANT_B)},
            format="json",
        )
        self.assertEqual(response_b.status_code, status.HTTP_200_OK)

    def test_connexion_sans_etablissement_refusee(self):
        """Tout agent appartient à un établissement : plus de connexion « pool non assigné »."""
        _create_medecin("agent.a@fultang.local", "secret123", tenant_id=TENANT_A)

        response = self.client.post(
            "/api/auth/verify/",
            {"email": "agent.a@fultang.local", "password": "secret123"},  # pas de tenant_id
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_la_base_refuse_un_agent_sans_etablissement(self):
        """La colonne tenant_id est obligatoire : la base elle-même refuse un compte sans établissement."""
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            _create_medecin("sans.etablissement@fultang.local", "secret123", tenant_id=None)

    def test_missing_credentials_returns_400(self):
        response = self.client.post("/api/auth/verify/", {"tenant_id": str(TENANT_A)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_succeeds_with_admin_username(self):
        Admin.objects.using('default').create(
            nom='Dupont',
            prenom='Jean',
            date_naissance='1980-01-01',
            adresse='Yaoundé',
            email='jean.dupont@fultang.local',
            contact='+237600000000',
            matricule='ADM-0001',
            date_embauche='2020-01-01',
            mot_de_passe=make_password('secret123'),
            statut='Actif',
            tenant_id=TENANT_A,
            username='jeandup',
            compte_active=True,
        )

        response = self.client.post(
            "/api/auth/verify/",
            {"username": "jeandup", "password": "secret123", "tenant_id": str(TENANT_A)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "jean.dupont@fultang.local")


class PersonnelTenantUniquenessTests(TestCase):
    """L'unicité email/matricule est désormais scopée par tenant (Meta.constraints)."""

    def test_same_email_allowed_across_two_tenants(self):
        _create_medecin("dup@fultang.local", "pw1", TENANT_A)
        _create_medecin("dup@fultang.local", "pw2", TENANT_B)  # ne doit pas lever IntegrityError
        self.assertEqual(Medecin.objects.filter(email="dup@fultang.local").count(), 2)

    def test_duplicate_email_within_same_tenant_is_rejected(self):
        from django.db import IntegrityError

        _create_medecin("dup@fultang.local", "pw1", TENANT_A)
        with self.assertRaises(IntegrityError):
            _create_medecin("dup@fultang.local", "pw2", TENANT_A)


class GatewayHeaderAuthenticationTenantTests(TestCase):
    """
    8 : le service reçoit bien user_id + roles + tenant_id, extraits des
    headers injectés par la Gateway (X-User-ID, X-User-Roles, X-Tenant-ID).
    """

    def setUp(self):
        self.factory = RequestFactory()
        self.auth = GatewayHeaderAuthentication()
        # authenticate() établit désormais le Tenant Context (Phase 6) —
        # neutralisé après chaque test pour ne jamais fuiter vers le test
        # suivant (hors du cycle middleware normal ici, RequestFactory pur).
        self.addCleanup(lambda: set_tenant_context(None))

    def test_authenticate_extracts_user_id_roles_and_tenant_id(self):
        request = self.factory.get(
            "/api/medecins/",
            HTTP_X_USER_ID="9b914558-975f-4b3a-bdaa-d67e95740837",
            HTTP_X_USER_ROLES="Medecin,Directeur",
            HTTP_X_TENANT_ID=str(TENANT_A),
        )

        user, auth = self.auth.authenticate(request)

        self.assertEqual(user.id, "9b914558-975f-4b3a-bdaa-d67e95740837")
        self.assertEqual(user.roles, ["Medecin", "Directeur"])
        self.assertEqual(user.tenant_id, str(TENANT_A))
        self.assertIsNone(auth)

    def test_authenticate_without_tenant_header_leaves_tenant_id_none(self):
        """Pool non assigné : pas de X-Tenant-ID → GatewayUser.tenant_id = None."""
        request = self.factory.get(
            "/api/medecins/",
            HTTP_X_USER_ID="9b914558-975f-4b3a-bdaa-d67e95740837",
            HTTP_X_USER_ROLES="Medecin",
        )

        user, _ = self.auth.authenticate(request)

        self.assertIsNone(user.tenant_id)

    def test_authenticate_without_user_id_header_returns_none(self):
        """Comportement inchangé : sans X-User-ID, pas d'authentification (401 en amont via IsAuthenticated)."""
        request = self.factory.get("/api/medecins/")
        self.assertIsNone(self.auth.authenticate(request))


# =============================================================================
# Phase 6 — Dynamic Database Routing
# =============================================================================

import threading
import time

from .tenant_routing import cache as cache_module
from .tenant_routing import pool_registry as pool_registry_module
from .tenant_routing.context import (
    TenantContextMissingError,
    get_current_tenant_context,
    reset_tenant_context,
    require_tenant_context,
)
from .tenant_routing.pool_registry import TenantDatabaseInactiveError, ensure_connection_alias
from .tenant_routing.registry_client import (
    TenantDatabaseInfo,
    TenantDatabaseNotFoundError,
    TenantRegistryUnavailableError,
)
from .tenant_routing.router import TenantDatabaseRouter

ROUTE_TENANT_A = str(uuid.uuid4())
ROUTE_TENANT_B = str(uuid.uuid4())


class TenantContextTests(TestCase):
    """
    §4 : le Tenant Context est isolé, précis, et refuse l'absence totale de décision.

    Note d'implémentation des tests : `contextvars.ContextVar` ne revient
    JAMAIS à son état "jamais initialisé" une fois `.set()` appelé sur un
    thread donné — seul un `.reset(token)` avec le token d'origine (ou un
    tout nouveau thread, qui démarre avec un Context vierge, vérifié
    empiriquement) le permet. Chaque test ci-dessous restaure donc
    explicitement l'état qu'il a lui-même modifié (setUp/tearDown
    symétriques), et la vérification "jamais établi" s'exécute dans un
    thread neuf plutôt que de supposer un état vierge sur le thread de
    test partagé par toute la suite.
    """

    def setUp(self):
        self._token = set_tenant_context(None)

    def tearDown(self):
        reset_tenant_context(self._token)

    def test_require_tenant_context_raises_when_never_established(self):
        """Un thread neuf n'a jamais vu set_tenant_context() — Context vierge, vérifié empiriquement."""
        result = {}

        def check():
            try:
                require_tenant_context()
                result["raised"] = False
            except TenantContextMissingError:
                result["raised"] = True

        thread = threading.Thread(target=check)
        thread.start()
        thread.join()
        self.assertTrue(result["raised"])

    def test_set_and_get_tenant_context(self):
        set_tenant_context(ROUTE_TENANT_A)
        self.assertEqual(require_tenant_context().tenant_id, ROUTE_TENANT_A)

    def test_none_tenant_id_is_a_valid_explicit_context(self):
        """tenant_id=None (pool non assigné) est un contexte VALIDE, pas une absence de contexte."""
        set_tenant_context(None)
        ctx = require_tenant_context()  # ne lève PAS
        self.assertIsNone(ctx.tenant_id)

    def test_reset_restores_prior_state(self):
        before = get_current_tenant_context()
        token = set_tenant_context(ROUTE_TENANT_A)
        self.assertEqual(get_current_tenant_context().tenant_id, ROUTE_TENANT_A)
        reset_tenant_context(token)
        self.assertEqual(get_current_tenant_context(), before)

    def test_sequential_requests_do_not_leak_context(self):
        """Simule deux requêtes successives sur le même thread : la seconde ne doit jamais hériter du tenant de la première."""
        from .tenant_routing.middleware import TenantContextCleanupMiddleware

        captured = []
        middleware = TenantContextCleanupMiddleware(get_response=lambda request: "ok")
        state_before_both_requests = get_current_tenant_context()

        # Requête 1 : Tenant A (établi "pendant" get_response, comme le ferait authenticate())
        def view_a(request):
            set_tenant_context(ROUTE_TENANT_A)
            captured.append(require_tenant_context().tenant_id)
            return "ok"

        middleware.get_response = view_a
        middleware(request=object())
        # Nettoyé après la requête : retour exact à l'état d'avant la requête 1.
        self.assertEqual(get_current_tenant_context(), state_before_both_requests)

        # Requête 2 : le middleware repart d'un contexte neutre (tenant_id=None)
        # à chaque requête — elle ne doit voir NI Tenant A, ni l'état antérieur.
        def view_b(request):
            ctx = require_tenant_context()
            captured.append(ctx.tenant_id)
            return "ok"

        middleware.get_response = view_b
        middleware(request=object())

        self.assertEqual(captured, [ROUTE_TENANT_A, None])


class TenantDatabaseCacheTests(TestCase):
    """§8 : cache TTL du mapping tenant → base, dégradation gracieuse si le Registry est indisponible."""

    def setUp(self):
        self.cache = cache_module.TenantDatabaseCache()
        self.info = TenantDatabaseInfo(database_name="db_a", host="h", port=5432, status="ACTIVE")

    def test_first_access_calls_registry_once_and_caches(self):
        with patch.object(cache_module, "resolve_tenant_database", return_value=self.info) as mock_resolve:
            result1 = self.cache.get(ROUTE_TENANT_A)
            result2 = self.cache.get(ROUTE_TENANT_A)

        self.assertEqual(result1, self.info)
        self.assertEqual(result2, self.info)
        mock_resolve.assert_called_once_with(ROUTE_TENANT_A)

    @override_settings(TENANT_DB_CACHE_TTL_SECONDS=0)
    def test_expired_entry_triggers_a_new_registry_call(self):
        with patch.object(cache_module, "resolve_tenant_database", return_value=self.info) as mock_resolve:
            self.cache.get(ROUTE_TENANT_A)
            time.sleep(0.01)
            self.cache.get(ROUTE_TENANT_A)

        self.assertEqual(mock_resolve.call_count, 2)

    @override_settings(TENANT_DB_CACHE_TTL_SECONDS=0)
    def test_stale_cache_reused_when_registry_becomes_unavailable(self):
        with patch.object(cache_module, "resolve_tenant_database", return_value=self.info):
            self.cache.get(ROUTE_TENANT_A)

        with patch.object(
            cache_module, "resolve_tenant_database", side_effect=TenantRegistryUnavailableError("down")
        ):
            result = self.cache.get(ROUTE_TENANT_A)  # ne lève pas : réutilise le cache expiré

        self.assertEqual(result, self.info)

    def test_no_cache_and_registry_unavailable_propagates_error(self):
        with patch.object(
            cache_module, "resolve_tenant_database", side_effect=TenantRegistryUnavailableError("down")
        ):
            with self.assertRaises(TenantRegistryUnavailableError):
                self.cache.get(ROUTE_TENANT_B)

    def test_not_found_is_not_cached_and_propagates(self):
        with patch.object(
            cache_module, "resolve_tenant_database", side_effect=TenantDatabaseNotFoundError("nope")
        ):
            with self.assertRaises(TenantDatabaseNotFoundError):
                self.cache.get(ROUTE_TENANT_B)

    def test_invalidate_forces_a_fresh_lookup(self):
        with patch.object(cache_module, "resolve_tenant_database", return_value=self.info) as mock_resolve:
            self.cache.get(ROUTE_TENANT_A)
            self.cache.invalidate(ROUTE_TENANT_A)
            self.cache.get(ROUTE_TENANT_A)

        self.assertEqual(mock_resolve.call_count, 2)


class PoolRegistryTests(TestCase):
    """§9/§10 : enregistrement de connexion par tenant + verrouillage de création concurrente."""

    def setUp(self):
        self.tenant_id = str(uuid.uuid4())
        self.alias = pool_registry_module._alias_for(self.tenant_id)
        self.addCleanup(self._cleanup_alias)

    def _cleanup_alias(self):
        from django.db import connections
        connections.databases.pop(self.alias, None)
        pool_registry_module._creation_locks.pop(self.tenant_id, None)

    def test_ensure_connection_alias_registers_active_database(self):
        info = TenantDatabaseInfo(database_name="db_x", host="h", port=5432, status="ACTIVE")
        with patch.object(cache_module.tenant_database_cache, "get", return_value=info):
            alias = ensure_connection_alias(self.tenant_id)

        from django.db import connections
        self.assertEqual(alias, self.alias)
        self.assertIn(alias, connections.databases)
        self.assertEqual(connections.databases[alias]["NAME"], "db_x")
        self.assertEqual(connections.databases[alias]["ENGINE"], "django.db.backends.postgresql")

    def test_inactive_database_is_refused_and_not_registered(self):
        info = TenantDatabaseInfo(database_name="db_x", host="h", port=5432, status="PENDING")
        with patch.object(cache_module.tenant_database_cache, "get", return_value=info):
            with self.assertRaises(TenantDatabaseInactiveError):
                ensure_connection_alias(self.tenant_id)

        from django.db import connections
        self.assertNotIn(self.alias, connections.databases)

    def test_already_registered_alias_skips_cache_lookup(self):
        info = TenantDatabaseInfo(database_name="db_x", host="h", port=5432, status="ACTIVE")
        with patch.object(cache_module.tenant_database_cache, "get", return_value=info) as mock_get:
            ensure_connection_alias(self.tenant_id)
            ensure_connection_alias(self.tenant_id)

        mock_get.assert_called_once()

    def test_concurrent_first_access_creates_pool_only_once(self):
        """
        §10 : N requêtes simultanées pour un tenant dont le pool n'existe
        pas encore ne doivent déclencher qu'UNE seule résolution/
        enregistrement — pas une par thread.
        """
        info = TenantDatabaseInfo(database_name="db_x", host="h", port=5432, status="ACTIVE")
        call_count = {"n": 0}
        count_lock = threading.Lock()
        barrier = threading.Barrier(10)

        def slow_get(tenant_id):
            with count_lock:
                call_count["n"] += 1
            time.sleep(0.05)  # élargit la fenêtre de course
            return info

        results = []
        errors = []

        def worker():
            barrier.wait()  # synchronise le départ de tous les threads
            try:
                results.append(ensure_connection_alias(self.tenant_id))
            except Exception as exc:  # pragma: no cover - diagnostic
                errors.append(exc)

        with patch.object(cache_module.tenant_database_cache, "get", side_effect=slow_get):
            threads = [threading.Thread(target=worker) for _ in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 10)
        self.assertTrue(all(r == self.alias for r in results))
        self.assertEqual(call_count["n"], 1, "le pool ne doit être créé qu'une seule fois malgré 10 requêtes concurrentes")


class TenantDatabaseRouterTests(TestCase):
    """§11/§18 : décisions du Database Router — aucune logique métier, refus explicite si le contexte est invalide/absent."""

    def setUp(self):
        self.router = TenantDatabaseRouter()
        self.addCleanup(lambda: set_tenant_context(None))

    def test_system_app_model_returns_none(self):
        from django.contrib.auth.models import User
        self.assertIsNone(self.router.db_for_read(User))
        self.assertIsNone(self.router.db_for_write(User))

    def test_raises_when_no_context_established(self):
        """Le contextvar ne revient jamais à son état vierge sur le thread de test partagé
        par toute la suite (voir TenantContextTests) — on vérifie donc dans un thread neuf."""
        result = {}

        def check():
            try:
                self.router.db_for_read(Medecin)
                result["raised"] = False
            except TenantContextMissingError:
                result["raised"] = True

        thread = threading.Thread(target=check)
        thread.start()
        thread.join()
        self.assertTrue(result["raised"])

    def test_none_tenant_routes_to_default(self):
        set_tenant_context(None)
        self.assertEqual(self.router.db_for_read(Medecin), "default")
        self.assertEqual(self.router.db_for_write(Medecin), "default")

    def test_real_tenant_routes_to_resolved_alias(self):
        set_tenant_context(ROUTE_TENANT_A)
        with patch("api.tenant_routing.router.ensure_connection_alias", return_value="tenant_a_alias") as mock_ensure:
            self.assertEqual(self.router.db_for_read(Medecin), "tenant_a_alias")
        mock_ensure.assert_called_once_with(ROUTE_TENANT_A)

    def test_different_tenants_resolve_to_different_aliases(self):
        """12 : isolation absolue — Tenant A et Tenant B ne doivent jamais résoudre au même alias."""

        set_tenant_context(ROUTE_TENANT_A)
        with patch("api.tenant_routing.router.ensure_connection_alias", side_effect=lambda t: f"alias_{t}"):
            alias_a = self.router.db_for_read(Medecin)

        set_tenant_context(ROUTE_TENANT_B)
        with patch("api.tenant_routing.router.ensure_connection_alias", side_effect=lambda t: f"alias_{t}"):
            alias_b = self.router.db_for_read(Medecin)

        self.assertNotEqual(alias_a, alias_b)

    def test_inactive_tenant_database_is_refused_not_redirected(self):
        set_tenant_context(ROUTE_TENANT_A)
        with patch("api.tenant_routing.router.ensure_connection_alias", side_effect=TenantDatabaseInactiveError(ROUTE_TENANT_A, "INACTIVE")):
            with self.assertRaises(TenantDatabaseInactiveError):
                self.router.db_for_read(Medecin)

    def test_unregistered_tenant_database_is_refused_not_redirected(self):
        set_tenant_context(ROUTE_TENANT_A)
        with patch("api.tenant_routing.router.ensure_connection_alias", side_effect=TenantDatabaseNotFoundError("nope")):
            with self.assertRaises(TenantDatabaseNotFoundError):
                self.router.db_for_read(Medecin)

    def test_allow_relation_same_database(self):
        class FakeState:
            def __init__(self, db):
                self.db = db

        class FakeObj:
            def __init__(self, db):
                self._state = FakeState(db)

        self.assertTrue(self.router.allow_relation(FakeObj("tenant_a"), FakeObj("tenant_a")))
        self.assertFalse(self.router.allow_relation(FakeObj("tenant_a"), FakeObj("tenant_b")))

    def test_allow_migrate_api_app_everywhere(self):
        self.assertTrue(self.router.allow_migrate("default", "api"))
        self.assertTrue(self.router.allow_migrate("tenant_a_alias", "api"))

    def test_allow_migrate_migrations_bookkeeping_everywhere(self):
        self.assertTrue(self.router.allow_migrate("tenant_a_alias", "migrations"))

    def test_allow_migrate_system_apps_only_on_default(self):
        self.assertIsNone(self.router.allow_migrate("default", "auth"))
        self.assertFalse(self.router.allow_migrate("tenant_a_alias", "auth"))
        self.assertFalse(self.router.allow_migrate("tenant_a_alias", "admin"))


# =============================================================================
# Phase 7 — Tenant Provisioning
# =============================================================================

from .permissions import IsInternalService
from .tenant_routing.pool_registry import DatabaseProvisioningError, provision_database

PROVISION_TENANT = str(uuid.uuid4())


class IsInternalServicePermissionTests(TestCase):
    """§14 : le endpoint interne de provisioning n'est accessible qu'avec le jeton partagé."""

    def setUp(self):
        self.factory = RequestFactory()
        self.permission = IsInternalService()

    def test_correct_token_is_authorized(self):
        request = self.factory.post('/internal/provision-database/', HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token')
        with override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token'):
            self.assertTrue(self.permission.has_permission(request, None))

    def test_wrong_token_is_refused(self):
        request = self.factory.post('/internal/provision-database/', HTTP_X_INTERNAL_SERVICE_TOKEN='wrong')
        with override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token'):
            self.assertFalse(self.permission.has_permission(request, None))

    def test_missing_token_is_refused(self):
        request = self.factory.post('/internal/provision-database/')
        with override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token'):
            self.assertFalse(self.permission.has_permission(request, None))

    def test_unconfigured_server_side_token_refuses_everything(self):
        """Un jeton serveur vide refuse TOUT accès plutôt que de l'accepter silencieusement."""
        request = self.factory.post('/internal/provision-database/', HTTP_X_INTERNAL_SERVICE_TOKEN='anything')
        with override_settings(TENANT_SERVICE_INTERNAL_TOKEN=''):
            self.assertFalse(self.permission.has_permission(request, None))


class ProvisionDatabaseEndpointTests(APITestCase):
    """
    Vue HTTP POST /api/internal/provision-database/ — permissions et
    délégation à `provision_database`. La création physique réelle
    (psycopg2 + migrate) est mockée ici : elle est vérifiée séparément,
    en conditions réelles, dans DatabaseProvisioningUnitTests et par la
    validation pilote Docker (voir rapport final Phase 7).
    """

    def setUp(self):
        self.url = '/api/internal/provision-database/'

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_missing_token_is_rejected(self):
        response = self.client.post(self.url, {'tenant_id': PROVISION_TENANT}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_wrong_token_is_rejected(self):
        response = self.client.post(
            self.url, {'tenant_id': PROVISION_TENANT}, format='json',
            HTTP_X_INTERNAL_SERVICE_TOKEN='wrong',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_missing_tenant_id_returns_400(self):
        response = self.client.post(
            self.url, {}, format='json', HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_valid_request_delegates_to_provision_database_and_returns_its_result(self):
        with patch('api.views.provision_database', return_value={
            'database_name': 'tenant_x_personnel', 'host': 'postgres', 'port': 5432,
        }) as mock_provision:
            response = self.client.post(
                self.url, {'tenant_id': PROVISION_TENANT}, format='json',
                HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['database_name'], 'tenant_x_personnel')
        mock_provision.assert_called_once_with(PROVISION_TENANT)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_provisioning_failure_returns_502_not_500(self):
        """Un échec de provisioning est une erreur d'infrastructure identifiée (502), jamais un 500 générique opaque."""
        with patch('api.views.provision_database', side_effect=DatabaseProvisioningError("Migration échouée : OperationalError")):
            response = self.client.post(
                self.url, {'tenant_id': PROVISION_TENANT}, format='json',
                HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
            )

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn('error', response.data)


class DatabaseProvisioningUnitTests(TestCase):
    """
    §5/§7/§10 : création physique déterministe/idempotente, et nettoyage
    de l'alias en cas d'échec de migration (jamais d'alias enregistré
    pointant vers un schéma non confirmé).

    N'ouvre AUCUNE vraie connexion PostgreSQL admin ici (psycopg2.connect
    est mocké) — la preuve avec un vrai serveur PostgreSQL est faite
    séparément (validation pilote Docker, voir rapport final Phase 7).
    """

    def setUp(self):
        self.tenant_id = str(uuid.uuid4())
        self.alias = pool_registry_module._alias_for(self.tenant_id)
        self.addCleanup(self._cleanup_alias)

    def _cleanup_alias(self):
        from django.db import connections
        connections.databases.pop(self.alias, None)
        pool_registry_module._creation_locks.pop(self.tenant_id, None)

    def test_database_name_is_deterministic_and_derived_only_from_uuid(self):
        """Aucune entrée utilisateur libre n'intervient jamais dans le nom physique de la base."""
        name = pool_registry_module._alias_for(self.tenant_id)
        self.assertTrue(name.startswith("tenant_"))
        self.assertTrue(name.endswith("_personnel"))
        self.assertNotIn("-", name)  # tirets de l'UUID retirés — identifiant SQL sûr

    def test_create_database_if_missing_is_idempotent(self):
        """Un appel répété ne recrée pas la base : vérifiée existante avant toute tentative de CREATE."""
        mock_conn = MagicMock()
        mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
        mock_cursor.fetchone.return_value = (1,)  # la base existe déjà

        with patch('api.tenant_routing.pool_registry.psycopg2.connect', return_value=mock_conn):
            created = pool_registry_module._create_database_if_missing("tenant_x_personnel")

        self.assertFalse(created)
        mock_cursor.execute.assert_called_once()  # seulement le SELECT d'existence, jamais CREATE DATABASE
        mock_conn.close.assert_called_once()

    def test_provision_database_registers_alias_and_migrates(self):
        mock_conn = MagicMock()
        mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
        mock_cursor.fetchone.return_value = None  # la base n'existe pas encore

        with patch('api.tenant_routing.pool_registry.psycopg2.connect', return_value=mock_conn), \
             patch('api.tenant_routing.pool_registry.call_command') as mock_migrate:
            result = provision_database(self.tenant_id)

        from django.db import connections
        self.assertIn(self.alias, connections.databases)
        mock_migrate.assert_called_once_with('migrate', 'api', database=self.alias, interactive=False, verbosity=0)
        self.assertEqual(result['database_name'], self.alias)

    def test_migration_failure_unregisters_the_alias(self):
        """
        §10 : un échec APRÈS création physique de la base ne doit jamais
        laisser un alias enregistré utilisable par une requête ordinaire
        sur ce même processus — le nettoyage est explicite, pas un
        DROP DATABASE automatique (voir MULTITENANT_ARCHITECTURE.md
        §Phase 7 "Échecs partiels").
        """
        mock_conn = MagicMock()
        mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
        mock_cursor.fetchone.return_value = None

        with patch('api.tenant_routing.pool_registry.psycopg2.connect', return_value=mock_conn), \
             patch('api.tenant_routing.pool_registry.call_command', side_effect=Exception("boom")), \
             patch('api.tenant_routing.pool_registry.connections') as mock_connections:
            mock_connections.databases = {}
            with self.assertRaises(DatabaseProvisioningError):
                provision_database(self.tenant_id)

        # L'alias a bien été retiré après l'échec (jamais laissé en place).
        self.assertNotIn(self.alias, mock_connections.databases)


# =============================================================================
# Cycle de vie complet du tenant (Phase 2) — compte administrateur initial,
# activation/désactivation de service réellement effective.
# =============================================================================

from .models import Admin, Infirmiere, Pharmacien  # noqa: E402
from rest_framework.exceptions import NotFound  # noqa: E402
from .permissions import HasFunctionalServiceEnabled  # noqa: E402
from .tenant_routing.functional_service_client import (  # noqa: E402
    FunctionalServiceRegistryUnavailableError,
    functional_service_cache,
)
from .views import generate_temporary_password  # noqa: E402

CREATE_ADMIN_TENANT = str(uuid.uuid4())


class CreateFirstAdminEndpointTests(APITestCase):
    """
    POST /api/internal/create-first-admin/ — création du compte
    administrateur initial d'un tenant (Cycle de vie du tenant, Phase 2,
    §2/§4). Même protection `IsInternalService` que
    ProvisionDatabaseView ; le routage réel vers une base tenant est
    contourné ici via `ensure_connection_alias` mocké (même technique
    déjà utilisée ailleurs dans FullTang pour tester du code tenant-scopé
    sans registre réel — voir fultang-compta-financiere/apps/messaging/tests.py).
    """

    def setUp(self):
        self.url = '/api/internal/create-first-admin/'
        self.token_patch = override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
        self.token_patch.enable()
        self.addCleanup(self.token_patch.disable)
        self.alias_patch = patch('api.tenant_routing.router.ensure_connection_alias', return_value='default')
        self.alias_patch.start()
        self.addCleanup(self.alias_patch.stop)

    def _post(self, payload, token='test-internal-token'):
        headers = {'HTTP_X_INTERNAL_SERVICE_TOKEN': token} if token is not None else {}
        return self.client.post(self.url, payload, format='json', **headers)

    def test_missing_token_is_rejected(self):
        response = self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'email': 'a@b.test'}, token=None)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_missing_required_fields_returns_400(self):
        response = self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_successful_creation_returns_activation_token(self):
        """Onboarding admin sécurisé : plus de mot de passe en clair, un token d'activation à la place."""
        response = self._post({
            'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'prenom': 'Jean', 'email': 'jean.dupont@example.test',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['email'], 'jean.dupont@example.test')
        self.assertTrue(response.data['activation_token'])
        self.assertTrue(response.data['activation_expires_at'])
        self.assertNotIn('temporary_password', response.data)

        created = Admin.objects.using('default').get(email='jean.dupont@example.test')
        self.assertEqual(str(created.tenant_id), CREATE_ADMIN_TENANT)
        self.assertFalse(created.compte_active)  # en attente d'activation, pas immédiatement utilisable

    def test_created_admin_cannot_authenticate_before_activation(self):
        """Le compte créé (compte_active=False) ne doit permettre AUCUNE connexion avant activation."""
        response = self._post({
            'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'prenom': 'Jean', 'email': 'not-yet-active@example.test',
        })
        activation_token = response.data['activation_token']

        activate_response = self.client.post(
            '/api/activate-admin/activate/',
            {
                'tenant_id': CREATE_ADMIN_TENANT, 'token': activation_token, 'username': 'j.dupont',
                'password': 'MonMotDePasse2026!', 'password_confirm': 'WRONG-not-matching',
            },
            format='json',
        )
        self.assertEqual(activate_response.status_code, status.HTTP_400_BAD_REQUEST)

        login_response = self.client.post(
            '/api/auth/verify/',
            {'email': 'not-yet-active@example.test', 'password': 'anything', 'tenant_id': CREATE_ADMIN_TENANT},
            format='json',
        )
        self.assertEqual(login_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_can_authenticate_after_completing_activation(self):
        """Parcours complet : création -> activation -> authentification normale avec le mot de passe choisi."""
        response = self._post({
            'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'prenom': 'Jean', 'email': 'activates-ok@example.test',
        })
        activation_token = response.data['activation_token']

        activate_response = self.client.post(
            '/api/activate-admin/activate/',
            {
                'tenant_id': CREATE_ADMIN_TENANT, 'token': activation_token, 'username': 'j.dupont.ok',
                'password': 'MonMotDePasse2026!', 'password_confirm': 'MonMotDePasse2026!',
            },
            format='json',
        )
        self.assertEqual(activate_response.status_code, status.HTTP_200_OK)

        created = Admin.objects.using('default').get(email='activates-ok@example.test')
        self.assertTrue(created.compte_active)
        self.assertEqual(created.username, 'j.dupont.ok')

        login_response = self.client.post(
            '/api/auth/verify/',
            {
                'email': 'activates-ok@example.test', 'password': 'MonMotDePasse2026!',
                'tenant_id': CREATE_ADMIN_TENANT,
            },
            format='json',
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)

        # Le token est désormais invalidé : une seconde activation doit être refusée.
        second_attempt = self.client.post(
            '/api/activate-admin/activate/',
            {
                'tenant_id': CREATE_ADMIN_TENANT, 'token': activation_token, 'username': 'j.dupont.ok2',
                'password': 'AutreMotDePasse2026!', 'password_confirm': 'AutreMotDePasse2026!',
            },
            format='json',
        )
        self.assertEqual(second_attempt.status_code, status.HTTP_409_CONFLICT)

    def test_activation_requires_a_valid_username_format(self):
        response = self._post({
            'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'prenom': 'Jean', 'email': 'bad-username@example.test',
        })
        activation_token = response.data['activation_token']
        activate_response = self.client.post(
            '/api/activate-admin/activate/',
            {
                'tenant_id': CREATE_ADMIN_TENANT, 'token': activation_token, 'username': 'x',  # trop court
                'password': 'MonMotDePasse2026!', 'password_confirm': 'MonMotDePasse2026!',
            },
            format='json',
        )
        self.assertEqual(activate_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_activation_rejects_username_already_used_in_same_tenant(self):
        first = self._post({
            'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'A', 'prenom': 'A', 'email': 'dup-username-a@example.test',
        })
        self.client.post(
            '/api/activate-admin/activate/',
            {
                'tenant_id': CREATE_ADMIN_TENANT, 'token': first.data['activation_token'], 'username': 'shared.name',
                'password': 'MonMotDePasse2026!', 'password_confirm': 'MonMotDePasse2026!',
            },
            format='json',
        )

        second = self._post({
            'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'B', 'prenom': 'B', 'email': 'dup-username-b@example.test',
        })
        second_activate = self.client.post(
            '/api/activate-admin/activate/',
            {
                'tenant_id': CREATE_ADMIN_TENANT, 'token': second.data['activation_token'], 'username': 'shared.name',
                'password': 'MonMotDePasse2026!', 'password_confirm': 'MonMotDePasse2026!',
            },
            format='json',
        )
        self.assertEqual(second_activate.status_code, status.HTTP_409_CONFLICT)

    def test_duplicate_email_in_same_tenant_is_idempotent(self):
        self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'email': 'dup@example.test'})
        response = self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Autre', 'email': 'dup@example.test'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['created'])
        self.assertEqual(Admin.objects.using('default').filter(tenant_id=CREATE_ADMIN_TENANT, email='dup@example.test').count(), 1)

    def test_resend_activation_keeps_account_and_invalidates_old_link(self):
        created = self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'email': 'resend@example.test'})
        old_token = created.data['activation_token']
        response = self.client.post(
            '/api/internal/resend-admin-activation/',
            {'tenant_id': CREATE_ADMIN_TENANT, 'email': 'resend@example.test'}, format='json',
            HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(response.data['activation_token'], old_token)
        self.assertEqual(Admin.objects.using('default').filter(tenant_id=CREATE_ADMIN_TENANT, email='resend@example.test').count(), 1)
        old_attempt = self.client.get('/api/activate-admin/verify/', {'tenant_id': CREATE_ADMIN_TENANT, 'token': old_token})
        self.assertEqual(old_attempt.status_code, status.HTTP_409_CONFLICT)
        new_attempt = self.client.get('/api/activate-admin/verify/', {'tenant_id': CREATE_ADMIN_TENANT, 'token': response.data['activation_token']})
        self.assertEqual(new_attempt.status_code, status.HTTP_200_OK)

    def test_primary_admin_update_persists_without_exposing_secrets(self):
        self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'email': 'edit-admin@example.test'})
        response = self.client.patch(
            '/api/internal/primary-tenant-admin/',
            {'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Durand', 'prenom': 'Jeanne', 'email': 'jeanne@example.test', 'username': 'j.durand'},
            format='json', HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        admin = response.data['admin']
        self.assertEqual(admin['nom'], 'Durand')
        self.assertEqual(admin['username'], 'j.durand')
        self.assertNotIn('mot_de_passe', admin)
        self.assertNotIn('activation_token', admin)
        persisted = Admin.objects.using('default').get(email='jeanne@example.test')
        self.assertEqual(persisted.nom, 'Durand')

    def test_resend_activation_is_refused_after_account_activation(self):
        created = self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'Dupont', 'email': 'activated-no-resend@example.test'})
        self.client.post('/api/activate-admin/activate/', {
            'tenant_id': CREATE_ADMIN_TENANT, 'token': created.data['activation_token'], 'username': 'no.resend',
            'password': 'MotDePasse2026!', 'password_confirm': 'MotDePasse2026!',
        }, format='json')
        response = self.client.post(
            '/api/internal/resend-admin-activation/', {'tenant_id': CREATE_ADMIN_TENANT}, format='json',
            HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_admin_is_correctly_associated_with_its_tenant_never_cross_tenant(self):
        other_tenant = str(uuid.uuid4())
        self._post({'tenant_id': CREATE_ADMIN_TENANT, 'nom': 'A', 'email': 'iso@example.test'})
        response_other = self._post({'tenant_id': other_tenant, 'nom': 'B', 'email': 'iso@example.test'})
        # Même email, deux tenants différents : deux comptes distincts (voir
        # UniqueConstraint(tenant_id, email)), jamais une collision inter-tenant.
        self.assertEqual(response_other.status_code, status.HTTP_201_CREATED)
        admins = list(Admin.objects.using('default').filter(email='iso@example.test'))
        self.assertEqual(len(admins), 2)
        self.assertNotEqual(admins[0].tenant_id, admins[1].tenant_id)


class GenerateTemporaryPasswordTests(TestCase):
    def test_password_has_expected_style_and_is_random(self):
        first = generate_temporary_password()
        second = generate_temporary_password()
        self.assertTrue(first.startswith('Fultang@'))
        # Extrêmement improbable que deux tirages aléatoires coïncident —
        # pas une garantie absolue, mais suffisante pour détecter une
        # régression qui figerait la valeur.
        self.assertNotEqual(first, second)


class HasFunctionalServiceEnabledPermissionTests(TestCase):
    """
    Permission générique d'activation/désactivation de service (Cycle de
    vie du tenant, Phase 2, §12-15) — testée directement, indépendamment
    de toute vue, via `functional_service_cache` mocké.
    """

    def setUp(self):
        self.factory = RequestFactory()
        self.addCleanup(functional_service_cache.clear)

    def _request_with_tenant(self, tenant_id):
        request = self.factory.get('/pharmaciens/')
        set_tenant_context(tenant_id)
        self.addCleanup(lambda: set_tenant_context(None))
        return request

    def test_enabled_service_grants_access(self):
        permission = HasFunctionalServiceEnabled.for_service('PHARMACIE')()
        request = self._request_with_tenant('tenant-a')
        with patch.object(functional_service_cache, 'get', return_value=True):
            self.assertTrue(permission.has_permission(request, None))

    def test_disabled_service_denies_access(self):
        """Phase 3 : un service désactivé lève NotFound (404), plus un simple `return False` (403)."""
        permission = HasFunctionalServiceEnabled.for_service('PHARMACIE')()
        request = self._request_with_tenant('tenant-a')
        with patch.object(functional_service_cache, 'get', return_value=False):
            with self.assertRaises(NotFound) as ctx:
                permission.has_permission(request, None)
        self.assertEqual(ctx.exception.detail['error_type'], 'SERVICE_UNAVAILABLE')

    def test_unassigned_pool_tenant_none_is_always_granted(self):
        """§3 : le pool non assigné n'a aucune configuration de service fonctionnel applicable."""
        permission = HasFunctionalServiceEnabled.for_service('PHARMACIE')()
        request = self._request_with_tenant(None)
        with patch.object(functional_service_cache, 'get', side_effect=AssertionError("ne doit pas être appelé")):
            self.assertTrue(permission.has_permission(request, None))

    def test_registry_unavailable_error_propagates_never_silently_allows(self):
        permission = HasFunctionalServiceEnabled.for_service('PHARMACIE')()
        request = self._request_with_tenant('tenant-a')
        with patch.object(functional_service_cache, 'get', side_effect=FunctionalServiceRegistryUnavailableError("down")):
            with self.assertRaises(FunctionalServiceRegistryUnavailableError):
                permission.has_permission(request, None)

    def test_two_service_instances_are_independent(self):
        """Générique par construction : PHARMACIE désactivé n'affecte jamais LABORATOIRE."""
        pharmacie_permission = HasFunctionalServiceEnabled.for_service('PHARMACIE')()
        labo_permission = HasFunctionalServiceEnabled.for_service('LABORATOIRE')()
        request = self._request_with_tenant('tenant-a')

        def fake_get(tenant_id, code):
            return code != 'PHARMACIE'

        with patch.object(functional_service_cache, 'get', side_effect=fake_get):
            with self.assertRaises(NotFound):
                pharmacie_permission.has_permission(request, None)
            self.assertTrue(labo_permission.has_permission(request, None))


TENANT_A_UUID = str(uuid.uuid4())
TENANT_DISABLED_UUID = str(uuid.uuid4())
TENANT_ENABLED_UUID = str(uuid.uuid4())


class FunctionalServiceEnforcementEndpointTests(APITestCase):
    """
    Application réelle (pas seulement masquage frontend) de
    l'activation/désactivation de service — PharmacienViewSet (contrôle
    de classe) et PersonnelViewSet.create (contrôle générique par poste),
    cycle de vie du tenant Phase 2, §12-15.

    Utilise de vrais UUID pour `tenant_id` (et non des chaînes libres
    comme "tenant-a") : depuis le correctif qui fait persister `tenant_id`
    sur chaque personnel créé (voir PersonnelViewSet.create), une valeur
    non-UUID ferait échouer l'écriture en base (colonne UUIDField).
    """

    def setUp(self):
        self.addCleanup(functional_service_cache.clear)
        self.addCleanup(lambda: set_tenant_context(None))
        # Une requête AUTORISÉE va jusqu'à toucher l'ORM (Pharmacien.objects...),
        # ce qui déclenche le Database Router — mocké vers 'default' ici, car
        # ces tests utilisent des tenant_id fictifs non enregistrés dans le
        # vrai Tenant Registry (même technique que CreateFirstAdminEndpointTests).
        # Une requête BLOQUÉE (403) n'atteint jamais l'ORM : la permission est
        # évaluée avant, donc ce mock n'a alors aucun effet à vérifier.
        self.alias_patch = patch('api.tenant_routing.router.ensure_connection_alias', return_value='default')
        self.alias_patch.start()
        self.addCleanup(self.alias_patch.stop)

    def _authenticated(self, tenant_id):
        set_tenant_context(tenant_id)
        return {'HTTP_X_USER_ID': 'admin-test', 'HTTP_X_USER_ROLES': 'Admin', 'HTTP_X_TENANT_ID': tenant_id or ''}

    def test_pharmacien_listing_blocked_when_pharmacie_disabled(self):
        """Phase 3 : 404 (« n'existe pas »), plus 403 — jamais révéler qu'un mécanisme d'autorisation a bloqué l'accès."""
        headers = self._authenticated(TENANT_A_UUID)
        with patch.object(functional_service_cache, 'get', return_value=False):
            response = self.client.get('/api/pharmaciens/', **headers)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data['error_type'], 'SERVICE_UNAVAILABLE')

    def test_pharmacien_listing_allowed_when_pharmacie_enabled(self):
        headers = self._authenticated(TENANT_A_UUID)
        with patch.object(functional_service_cache, 'get', return_value=True):
            response = self.client.get('/api/pharmaciens/', **headers)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_generic_personnel_create_blocked_for_pharmacien_poste_when_disabled(self):
        headers = self._authenticated(TENANT_A_UUID)
        payload = {
            'poste': 'pharmacien', 'nom': 'Kamga', 'prenom': 'Alice',
            'email': 'alice@example.test', 'date_naissance': '1990-01-01', 'date_embauche': '2026-01-05',
        }
        with patch.object(functional_service_cache, 'get', return_value=False):
            response = self.client.post('/api/personnel/', payload, format='json', **headers)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_generic_personnel_create_allowed_for_pharmacien_poste_when_enabled(self):
        headers = self._authenticated(TENANT_A_UUID)
        payload = {
            'poste': 'pharmacien', 'nom': 'Kamga', 'prenom': 'Alice',
            'email': 'alice2@example.test', 'date_naissance': '1990-01-01', 'date_embauche': '2026-01-05',
        }
        with patch.object(functional_service_cache, 'get', return_value=True):
            response = self.client.post('/api/personnel/', payload, format='json', **headers)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_generic_personnel_create_unaffected_for_poste_without_functional_mapping(self):
        """Un poste absent de POSTE_TO_FUNCTIONAL_SERVICE (ex: 'directeur') n'est soumis à aucun contrôle."""
        headers = self._authenticated(TENANT_A_UUID)
        payload = {
            'poste': 'directeur', 'nom': 'Mballa', 'prenom': 'Paul',
            'email': 'paul@example.test', 'date_naissance': '1975-01-01', 'date_embauche': '2026-01-05',
        }
        with patch.object(functional_service_cache, 'get', side_effect=AssertionError("ne doit pas être appelé")):
            response = self.client.post('/api/personnel/', payload, format='json', **headers)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_isolation_between_tenants_disabling_for_one_never_affects_the_other(self):
        """§21 de la mission : l'isolation entre tenants doit être maintenue."""
        def fake_get(tenant_id, code):
            return tenant_id != TENANT_DISABLED_UUID

        headers_disabled = self._authenticated(TENANT_DISABLED_UUID)
        with patch.object(functional_service_cache, 'get', side_effect=fake_get):
            response_disabled = self.client.get('/api/pharmaciens/', **headers_disabled)

        headers_enabled = self._authenticated(TENANT_ENABLED_UUID)
        with patch.object(functional_service_cache, 'get', side_effect=fake_get):
            response_enabled = self.client.get('/api/pharmaciens/', **headers_enabled)

        self.assertEqual(response_disabled.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response_enabled.status_code, status.HTTP_200_OK)


# =============================================================================
# Mot de passe des comptes créés — correctif : avant ce correctif,
# BasePersonnelSerializer ne hashait jamais mot_de_passe (compte créé via
# MedecinViewSet/PharmacienViewSet/etc. avec un mot de passe en clair ou
# vide, donc inutilisable), et PersonnelViewSet.create() attribuait la
# même valeur fixe ('Fultang@123') à tout le monde sans jamais la
# communiquer à l'administrateur.
# =============================================================================

from django.contrib.auth.hashers import check_password, is_password_usable  # noqa: E402


class PersonnelPasswordHashingTests(APITestCase):
    """ModelViewSet génériques (Medecin, Pharmacien...) — via BasePersonnelSerializer."""

    def setUp(self):
        # Tout agent appartient à un établissement : la requête porte l'établissement de test,
        # que le routeur envoie vers la base de test.
        routeur = patch('api.tenant_routing.router.ensure_connection_alias', return_value='default')
        routeur.start()
        self.addCleanup(routeur.stop)
        self.addCleanup(lambda: set_tenant_context(None))
        self.client.credentials(**{'HTTP_X_USER_ID': 'admin-test', 'HTTP_X_USER_ROLES': 'Admin',
                                   'HTTP_X_TENANT_ID': str(TENANT_A)})

    def _medecin_payload(self, **overrides):
        payload = {
            'nom': 'Dupont', 'prenom': 'Jean', 'date_naissance': '1980-01-01',
            'adresse': 'Yaoundé', 'email': 'jean.dupont.hash@example.test',
            'contact': '+237600000000', 'matricule': f'MED-{uuid.uuid4().hex[:8]}',
            'date_embauche': '2020-01-01', 'specialite': 'Cardiologie', 'numero_ordre': 'ONMC-0001',
        }
        payload.update(overrides)
        return payload

    def test_create_without_password_generates_a_real_usable_one(self):
        response = self.client.post('/api/medecins/', self._medecin_payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('temporary_password', response.data)
        self.assertTrue(response.data['temporary_password'])

        created = Medecin.objects.using('default').get(email='jean.dupont.hash@example.test')
        self.assertTrue(is_password_usable(created.mot_de_passe))
        self.assertTrue(check_password(response.data['temporary_password'], created.mot_de_passe))

    def test_temporary_password_is_never_returned_on_list_or_retrieve(self):
        create_response = self.client.post('/api/medecins/', self._medecin_payload(email='no-leak@example.test'), format='json')
        personnel_id = create_response.data['id_personnel']

        list_response = self.client.get('/api/medecins/')
        for item in list_response.data.get('results', list_response.data):
            self.assertNotIn('temporary_password', item)

        retrieve_response = self.client.get(f'/api/medecins/{personnel_id}/')
        self.assertNotIn('temporary_password', retrieve_response.data)

    def test_explicit_password_is_still_hashed_not_stored_in_clear(self):
        response = self.client.post(
            '/api/medecins/', self._medecin_payload(email='explicit-pw@example.test', mot_de_passe='MonMotDePasse!'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = Medecin.objects.using('default').get(email='explicit-pw@example.test')
        self.assertNotEqual(created.mot_de_passe, 'MonMotDePasse!')
        self.assertTrue(check_password('MonMotDePasse!', created.mot_de_passe))


class PersonnelViewSetPasswordTests(APITestCase):
    """Endpoint générique polymorphe /api/personnel/ (PersonnelViewSet.create)."""

    def setUp(self):
        # Tout agent appartient à un établissement : la requête porte l'établissement de test,
        # que le routeur envoie vers la base de test.
        routeur = patch('api.tenant_routing.router.ensure_connection_alias', return_value='default')
        routeur.start()
        self.addCleanup(routeur.stop)
        # Les services fonctionnels (dont SOINS_INFIRMIERS) sont activés pour l'établissement de test :
        # sans cela, le résultat dépendait du cache laissé par les autres tests (404 seul, 400 en suite).
        services = patch('api.permissions.functional_service_cache.get', return_value=True)
        services.start()
        self.addCleanup(services.stop)
        self.addCleanup(lambda: set_tenant_context(None))
        self.client.credentials(**{'HTTP_X_USER_ID': 'admin-test', 'HTTP_X_USER_ROLES': 'Admin',
                                   'HTTP_X_TENANT_ID': str(TENANT_A)})

    def _personnel_payload(self, **overrides):
        payload = {
            'poste': 'infirmier', 'nom': 'Ateba', 'prenom': 'Marie', 'date_naissance': '1990-01-01', 'date_embauche': '2026-01-05',
            'email': 'marie.ateba.hash@example.test', 'contact': '+237611111111',
        }
        payload.update(overrides)
        return payload

    def test_two_created_accounts_never_share_the_same_password(self):
        """§ régression directe du bug 'Fultang@123' fixe pour tout le monde."""
        response_a = self.client.post('/api/personnel/', self._personnel_payload(email='a@example.test'), format='json')
        response_b = self.client.post('/api/personnel/', self._personnel_payload(email='b@example.test'), format='json')

        self.assertEqual(response_a.status_code, status.HTTP_201_CREATED, response_a.data)
        self.assertEqual(response_b.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(response_a.data['temporary_password'], response_b.data['temporary_password'])

    def test_created_account_can_authenticate_with_the_returned_password(self):
        response = self.client.post('/api/personnel/', self._personnel_payload(email='auth-check@example.test'), format='json')
        created = Infirmiere.objects.using('default').get(email='auth-check@example.test')
        self.assertTrue(check_password(response.data['temporary_password'], created.mot_de_passe))


# =============================================================================
# Invalidation active du cache FunctionalService (Cycle de vie du tenant,
# Phase 3) — endpoint interne poussé par tenant-service après un
# toggle/bulk-set réussi, pour ne plus dépendre uniquement du TTL.
# =============================================================================

class FunctionalServiceInvalidateEndpointTests(APITestCase):

    def setUp(self):
        self.url = '/api/internal/functional-services/invalidate/'
        self.addCleanup(functional_service_cache.clear)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_missing_token_is_rejected(self):
        response = self.client.post(self.url, {'tenant_id': 'x', 'code': 'PHARMACIE'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_missing_fields_returns_400(self):
        response = self.client.post(
            self.url, {'tenant_id': 'x'}, format='json', HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_invalidate_actually_clears_the_cache_entry(self):
        """Le cœur du correctif : une entrée en cache doit disparaître immédiatement, sans attendre le TTL."""
        with patch.object(functional_service_cache, 'get', return_value=True):
            self.assertTrue(functional_service_cache.get(TENANT_A_UUID, 'PHARMACIE'))  # peuple le cache

        # Sans invalidation, la valeur EN CACHE (True) serait réutilisée même
        # si le Registry répond maintenant False — c'est justement ce que
        # l'invalidation doit court-circuiter.
        response = self.client.post(
            self.url, {'tenant_id': TENANT_A_UUID, 'code': 'PHARMACIE'}, format='json',
            HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        with patch('api.tenant_routing.functional_service_client.resolve_functional_service_enabled', return_value=False):
            self.assertFalse(functional_service_cache.get(TENANT_A_UUID, 'PHARMACIE'))

    @override_settings(TENANT_SERVICE_INTERNAL_TOKEN='test-internal-token')
    def test_invalidate_unknown_entry_is_a_harmless_noop(self):
        response = self.client.post(
            self.url, {'tenant_id': 'never-cached', 'code': 'PHARMACIE'}, format='json',
            HTTP_X_INTERNAL_SERVICE_TOKEN='test-internal-token',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)


def _creer_agent(modele, email, tenant_id, mot_de_passe='Secret#2026', **extra):
    return modele.objects.using('default').create(
        nom="Test", prenom="Agent", date_naissance="1985-01-01", adresse="Yaoundé",
        email=email, contact="+237600000009", matricule=f"T-{uuid.uuid4().hex[:8]}",
        date_embauche="2020-01-01", mot_de_passe=make_password(mot_de_passe),
        tenant_id=tenant_id, **extra,
    )


class DroitsParRoleTests(APITestCase):
    """IP-S1-04 (AH-29) : qui peut écrire dans le personnel, drapeau RH_PERMISSIONS_ENFORCED allumé ou éteint."""

    def setUp(self):
        for cible, valeur in (('api.tenant_routing.router.ensure_connection_alias', 'default'),
                              ('api.permissions.functional_service_cache.get', True)):
            patcher = patch(cible, return_value=valeur)
            patcher.start()
            self.addCleanup(patcher.stop)
        set_tenant_context(TENANT_A)
        self.addCleanup(lambda: set_tenant_context(None))
        self.medecin = _creer_agent(Medecin, 'medecin.droits@example.test', TENANT_A, specialite='Cardiologie')
        self.admin = _creer_agent(Admin, 'admin.droits@example.test', TENANT_A)
        self.rh = _create_responsable_rh('rh.droits@example.test', 'Secret#2026', TENANT_A)

    def _en_tant_que(self, role, user_id=None):
        self.client.credentials(HTTP_X_USER_ID=str(user_id or uuid.uuid4()), HTTP_X_USER_ROLES=role,
                                HTTP_X_TENANT_ID=str(TENANT_A))

    def _medecin_a_creer(self, email):
        return {'poste': 'medecin', 'nom': 'Nouveau', 'prenom': 'Docteur', 'date_naissance': '1990-01-01',
                'date_embauche': '2026-01-05', 'email': email, 'contact': '+237611111112',
                'specialite': 'Pédiatrie'}

    # --- drapeau éteint : rien ne change ---
    @override_settings(RH_PERMISSIONS_ENFORCED=False)
    def test_drapeau_eteint_la_reception_modifie_encore_un_agent(self):
        self._en_tant_que('Receptionniste')
        reponse = self.client.patch(f'/api/personnel/{self.medecin.id_personnel}/', {'nom': 'Modifie'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)

    # --- création ---
    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_administrateur_ne_cree_plus_un_medecin(self):
        self._en_tant_que('Admin')
        reponse = self.client.post('/api/personnel/', self._medecin_a_creer('refuse@example.test'), format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN, reponse.data)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_rh_cree_un_medecin(self):
        self._en_tant_que('ResponsableRH')
        reponse = self.client.post('/api/personnel/', self._medecin_a_creer('accepte@example.test'), format='json')
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_rh_ne_cree_pas_un_administrateur(self):
        self._en_tant_que('ResponsableRH')
        donnees = {**self._medecin_a_creer('nouvel.admin@example.test'), 'poste': 'admin'}
        reponse = self.client.post('/api/personnel/', donnees, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN, reponse.data)

    # --- modification et suppression ---
    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_reception_refusee_avant_meme_de_savoir_si_l_agent_existe(self):
        self._en_tant_que('Receptionniste')
        reponse = self.client.patch(f'/api/personnel/{uuid.uuid4()}/', {'nom': 'x'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        reponse = self.client.delete(f'/api/personnel/{self.medecin.id_personnel}/')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Medecin.objects.using('default').filter(pk=self.medecin.pk).exists())

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_rh_modifie_un_medecin_mais_pas_un_administrateur(self):
        self._en_tant_que('ResponsableRH')
        reponse = self.client.patch(f'/api/personnel/{self.medecin.id_personnel}/', {'nom': 'Modifie'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        reponse = self.client.patch(f'/api/personnel/{self.admin.id_personnel}/', {'nom': 'Modifie'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_rh_ne_definit_pas_le_mot_de_passe_d_un_autre(self):
        self._en_tant_que('ResponsableRH')
        reponse = self.client.patch(f'/api/personnel/{self.medecin.id_personnel}/',
                                    {'mot_de_passe': 'Pirate#2026'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self.medecin.refresh_from_db()
        self.assertTrue(check_password('Secret#2026', self.medecin.mot_de_passe))

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_personne_ne_supprime_son_propre_compte(self):
        self._en_tant_que('Admin', user_id=self.admin.id_personnel)
        reponse = self.client.delete(f'/api/personnel/{self.admin.id_personnel}/')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Admin.objects.using('default').filter(pk=self.admin.pk).exists())

    # --- mots de passe ---
    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_reinitialisation_reservee_a_la_direction(self):
        self._en_tant_que('Receptionniste')
        reponse = self.client.post('/api/personnel/reset-password/', {'email': self.medecin.email}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self.assertNotIn('new_password', reponse.data)
        self._en_tant_que('Admin')
        reponse = self.client.post('/api/personnel/reset-password/', {'email': self.medecin.email}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_changer_son_mot_de_passe_vise_toujours_le_compte_connecte(self):
        # Le médecin connecté envoie l'e-mail du RH : c'est son propre mot de passe qui change.
        self._en_tant_que('Medecin', user_id=self.medecin.id_personnel)
        reponse = self.client.post('/api/personnel/change-password/', {
            'email': self.rh.email, 'old_password': 'Secret#2026', 'new_password': 'Nouveau#2026',
        }, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.medecin.refresh_from_db()
        self.rh.refresh_from_db()
        self.assertTrue(check_password('Nouveau#2026', self.medecin.mot_de_passe))
        self.assertTrue(check_password('Secret#2026', self.rh.mot_de_passe))

    # --- routes par poste, services, primes ---
    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_routes_par_poste_lecture_libre_ecriture_reservee(self):
        self._en_tant_que('Receptionniste')
        self.assertEqual(self.client.get('/api/medecins/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(f'/api/medecins/{self.medecin.id_personnel}/').status_code,
                         status.HTTP_403_FORBIDDEN)
        self._en_tant_que('ResponsableRH')
        self.assertEqual(self.client.delete(f'/api/admins/{self.admin.id_personnel}/').status_code,
                         status.HTTP_403_FORBIDDEN)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_services_et_primes(self):
        from .models import Service
        service = Service.objects.using('default').create(nom_service='Cardiologie Test', code_analytique='CARD-T')
        self._en_tant_que('ResponsableRH')
        reponse = self.client.patch(f'/api/services/{service.pk}/', {'desc_service': 'x'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self._en_tant_que('Receptionniste')
        reponse = self.client.post('/api/primes/', {'personnel_id': str(self.medecin.id_personnel),
                                                    'service': service.pk, 'montant_fcfa': '1000',
                                                    'date_debut': '2026-01-01'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# IP-S1-05 : données de démonstration non destructives
# ---------------------------------------------------------------------------
from django.contrib.auth.hashers import check_password  # noqa: E402

from .models import Infirmiere as _Infirmiere, Service as _Service  # noqa: E402


@patch('seed_data.seed_papiers')  # pas de fichiers écrits pendant les tests
class DonneesDemoNonDestructivesTests(TestCase):
    """Relancer le chargement de démonstration ne défait pas le travail fait à l'écran."""

    def setUp(self):
        import seed_data
        self.seed = seed_data
        from .tenant_routing.context import reset_tenant_context
        jeton = set_tenant_context(None)
        self.addCleanup(reset_tenant_context, jeton)

    def _charger(self, reinitialiser=False):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            services = self.seed.get_service_map(reinitialiser)
            self.seed.seed_personnel(services, reinitialiser)

    def test_premier_chargement_cree_les_comptes_avec_le_mot_de_passe_de_demonstration(self, _papiers):
        self._charger()
        marie = _Infirmiere.objects.get(email='marie.ateba@fultang.local')
        self.assertTrue(check_password('Fultang@123', marie.mot_de_passe))
        from django.conf import settings
        self.assertEqual(str(marie.tenant_id), str(settings.HOPITAL_PRINCIPAL_TENANT_ID))

    def test_relance_garde_mot_de_passe_nom_et_statut_changes_a_l_ecran(self, _papiers):
        self._charger()
        marie = _Infirmiere.objects.get(email='marie.ateba@fultang.local')
        marie.mot_de_passe = make_password('Nouveau@2026')
        marie.nom = 'Ateba-Essomba'
        marie.statut = 'Suspendu'
        marie.save()

        self._charger()

        marie.refresh_from_db()
        self.assertTrue(check_password('Nouveau@2026', marie.mot_de_passe))
        self.assertEqual(marie.nom, 'Ateba-Essomba')
        self.assertEqual(marie.statut, 'Suspendu')
        self.assertEqual(_Infirmiere.objects.filter(email='marie.ateba@fultang.local').count(), 1)

    def test_relance_garde_le_nom_d_un_service_renomme(self, _papiers):
        self._charger()
        _Service.objects.filter(code_analytique='MAT-006').update(nom_service='Maternité et néonatalogie')
        self._charger()
        self.assertEqual(_Service.objects.get(code_analytique='MAT-006').nom_service, 'Maternité et néonatalogie')

    def test_relance_complete_seulement_un_service_manquant(self, _papiers):
        self._charger()
        _Infirmiere.objects.filter(email='marie.ateba@fultang.local').update(service=None, nom='Gardé')
        self._charger()
        marie = _Infirmiere.objects.get(email='marie.ateba@fultang.local')
        self.assertEqual(marie.service.code_analytique, 'MAT-006')
        self.assertEqual(marie.nom, 'Gardé')

    def test_reinitialiser_remet_le_mot_de_passe_et_le_nom_de_demonstration(self, _papiers):
        self._charger()
        _Infirmiere.objects.filter(email='marie.ateba@fultang.local').update(
            mot_de_passe=make_password('Nouveau@2026'), nom='Autre')
        self._charger(reinitialiser=True)
        marie = _Infirmiere.objects.get(email='marie.ateba@fultang.local')
        self.assertTrue(check_password('Fultang@123', marie.mot_de_passe))
        self.assertEqual(marie.nom, 'Ateba')

    def test_changement_de_table_garde_le_mot_de_passe_et_l_identifiant(self, _papiers):
        from .models import Caissier, Receptionniste
        self._charger()
        caissier = Caissier.objects.get(email='paul.talla@fultang.local')
        identifiant = caissier.id_personnel
        # Ancien chargement : le caissier était rangé chez les réceptionnistes.
        caissier.delete()
        Receptionniste.objects.create(
            id_personnel=identifiant, email='paul.talla@fultang.local', matricule='CAI001',
            nom='Talla', prenom='Paul', mot_de_passe=make_password('Perso@2026'),
            date_naissance='1985-06-15', adresse='x', contact='690000000', date_embauche='2020-01-01',
            tenant_id=caissier.tenant_id,
        )
        self._charger()
        caissier = Caissier.objects.get(email='paul.talla@fultang.local')
        self.assertEqual(caissier.id_personnel, identifiant)
        self.assertTrue(check_password('Perso@2026', caissier.mot_de_passe))
        self.assertFalse(Receptionniste.objects.filter(email='paul.talla@fultang.local').exists())


class PapiersDemoTests(TestCase):
    """Les faux papiers de démonstration ne vont qu'aux comptes de démonstration."""

    def test_un_agent_cree_a_l_ecran_ne_recoit_pas_de_papiers(self):
        import contextlib
        import io
        import seed_data
        from .models import DocumentPersonnel
        from .tenant_routing.context import reset_tenant_context
        jeton = set_tenant_context(None)
        self.addCleanup(reset_tenant_context, jeton)
        agent = _create_medecin('recrue@fultang.local', 'Recrue@2026', uuid.uuid4())
        with patch('django.db.models.fields.files.FieldFile.save') as enregistrer, \
                contextlib.redirect_stdout(io.StringIO()):
            seed_data.seed_papiers()
        self.assertFalse(enregistrer.called)
        self.assertFalse(DocumentPersonnel.objects.filter(personnel_id=agent.id_personnel).exists())



# ---------------------------------------------------------------------------
# IP-S1-03 : statuts fiables, compte non actif refusé, mot de passe à changer
# ---------------------------------------------------------------------------
class ConnexionRenforceeTests(APITestCase):
    """Statuts toujours écrits comme le modèle, compte non actif refusé à la connexion
    (drapeau RH allumé), et mot de passe à changer après création ou réinitialisation."""

    def setUp(self):
        for cible, valeur in (('api.tenant_routing.router.ensure_connection_alias', 'default'),
                              ('api.permissions.functional_service_cache.get', True)):
            patcher = patch(cible, return_value=valeur)
            patcher.start()
            self.addCleanup(patcher.stop)
        set_tenant_context(TENANT_A)
        self.addCleanup(lambda: set_tenant_context(None))
        self.medecin = _creer_agent(Medecin, 'medecin.connexion@example.test', TENANT_A, specialite='Cardiologie')

    def _en_tant_que(self, role, user_id=None):
        self.client.credentials(HTTP_X_USER_ID=str(user_id or uuid.uuid4()), HTTP_X_USER_ROLES=role,
                                HTTP_X_TENANT_ID=str(TENANT_A))

    def _connexion(self, email='medecin.connexion@example.test', mot_de_passe='Secret#2026'):
        self.client.credentials()
        return self.client.post('/api/auth/verify/', {'email': email, 'password': mot_de_passe,
                                                      'tenant_id': str(TENANT_A)}, format='json')

    # --- statuts ---
    def test_statut_ecrit_en_minuscules_est_remis_a_la_valeur_du_modele(self):
        self._en_tant_que('ResponsableRH')
        for envoye, attendu in (('actif', 'Actif'), ('licencie', 'Licencié'), ('RETRAITE', 'Retraité'),
                                ('conge', 'Congé')):
            reponse = self.client.patch(f'/api/personnel/{self.medecin.id_personnel}/', {'statut': envoye}, format='json')
            self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
            self.medecin.refresh_from_db()
            self.assertEqual(self.medecin.statut, attendu)

    def test_statut_inconnu_refuse(self):
        self._en_tant_que('ResponsableRH')
        reponse = self.client.patch(f'/api/personnel/{self.medecin.id_personnel}/', {'statut': 'en vacances'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('statut', reponse.data)
        self.medecin.refresh_from_db()
        self.assertEqual(self.medecin.statut, 'Actif')

    def test_route_par_poste_accepte_aussi_le_statut_en_minuscules(self):
        self._en_tant_que('ResponsableRH')
        reponse = self.client.patch(f'/api/medecins/{self.medecin.id_personnel}/', {'statut': 'suspendu'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        self.medecin.refresh_from_db()
        self.assertEqual(self.medecin.statut, 'Suspendu')

    def test_reprise_des_statuts_mal_ecrits(self):
        import importlib
        from django.apps import apps
        from types import SimpleNamespace
        migration = importlib.import_module('api.migrations.0013_statuts_et_mot_de_passe_a_changer')
        Medecin.objects.filter(pk=self.medecin.pk).update(statut='actif')
        autre = _creer_agent(Medecin, 'medecin.bizarre@example.test', TENANT_A, specialite='X')
        Medecin.objects.filter(pk=autre.pk).update(statut='n importe quoi')
        migration.remettre_les_statuts(apps, SimpleNamespace(connection=SimpleNamespace(alias='default')))
        self.assertEqual(Medecin.objects.get(pk=self.medecin.pk).statut, 'Actif')
        self.assertEqual(Medecin.objects.get(pk=autre.pk).statut, 'Autre')

    # --- connexion ---
    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_compte_suspendu_refuse_avec_un_message_clair(self):
        Medecin.objects.filter(pk=self.medecin.pk).update(statut='Suspendu')
        reponse = self._connexion()
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(reponse.data['code'], 'compte_non_actif')
        self.assertIn('Suspendu', reponse.data['detail'])

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_mauvais_mot_de_passe_d_un_compte_suspendu_reste_401(self):
        Medecin.objects.filter(pk=self.medecin.pk).update(statut='Suspendu')
        reponse = self._connexion(mot_de_passe='faux')
        self.assertEqual(reponse.status_code, status.HTTP_401_UNAUTHORIZED)

    @override_settings(RH_PERMISSIONS_ENFORCED=False)
    def test_drapeau_eteint_le_compte_suspendu_se_connecte_encore(self):
        Medecin.objects.filter(pk=self.medecin.pk).update(statut='Suspendu')
        self.assertEqual(self._connexion().status_code, status.HTTP_200_OK)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_reponse_de_connexion_inchangee_plus_le_drapeau(self):
        reponse = self._connexion()
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        for champ in ('id', 'email', 'roles', 'nom', 'prenom', 'service_id', 'service_nom'):
            self.assertIn(champ, reponse.data)
        self.assertIs(reponse.data['doit_changer_mot_de_passe'], False)

    # --- mot de passe à changer ---
    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_agent_cree_par_le_rh_doit_changer_son_mot_de_passe_puis_plus(self):
        self._en_tant_que('ResponsableRH')
        reponse = self.client.post('/api/personnel/', {
            'poste': 'infirmier', 'nom': 'Nouvelle', 'prenom': 'Infirmiere', 'date_naissance': '1992-03-04',
            'date_embauche': '2026-01-05', 'email': 'recrue.ide@example.test', 'contact': '+237611111113',
        }, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.data)
        temporaire = reponse.data['temporary_password']
        connexion = self._connexion('recrue.ide@example.test', temporaire)
        self.assertIs(connexion.data['doit_changer_mot_de_passe'], True)

        self._en_tant_que('Infirmiere', user_id=connexion.data['id'])
        changement = self.client.post('/api/personnel/change-password/', {
            'old_password': temporaire, 'new_password': 'Choisi#2026'}, format='json')
        self.assertEqual(changement.status_code, status.HTTP_200_OK, changement.data)
        self.assertIs(self._connexion('recrue.ide@example.test', 'Choisi#2026').data['doit_changer_mot_de_passe'], False)

    @override_settings(RH_PERMISSIONS_ENFORCED=True)
    def test_reinitialisation_impose_un_nouveau_changement(self):
        self._en_tant_que('Admin')
        reponse = self.client.post('/api/personnel/reset-password/', {'email': 'medecin.connexion@example.test'}, format='json')
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.data)
        connexion = self._connexion(mot_de_passe=reponse.data['new_password'])
        self.assertIs(connexion.data['doit_changer_mot_de_passe'], True)

    def test_un_client_ne_peut_pas_effacer_le_drapeau(self):
        Medecin.objects.filter(pk=self.medecin.pk).update(doit_changer_mot_de_passe=True)
        self._en_tant_que('ResponsableRH')
        self.client.patch(f'/api/medecins/{self.medecin.id_personnel}/', {'doit_changer_mot_de_passe': False}, format='json')
        self.medecin.refresh_from_db()
        self.assertTrue(self.medecin.doit_changer_mot_de_passe)


# ---------------------------------------------------------------------------
# IP-S1-02 : compte RH d'un établissement, créé une seule fois
# ---------------------------------------------------------------------------
class EnsureRhAccountTests(TestCase):
    def setUp(self):
        patcher = patch('api.tenant_routing.router.ensure_connection_alias', return_value='default')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tenant = str(uuid.uuid4())
        from api.tenant_routing.context import reset_tenant_context
        jeton = set_tenant_context(self.tenant)
        self.addCleanup(reset_tenant_context, jeton)

    def _lancer(self, *extra, email='rh.nouveau@hopital.test', tenant=None):
        import io
        import json
        from django.core.management import call_command
        sortie = io.StringIO()
        code = 0
        try:
            call_command('ensure_rh_account', tenant or self.tenant, '--email', email, '--nom', 'Mvondo',
                         '--prenom', 'Sandrine', '--date-naissance', '1985-04-12', *extra, stdout=sortie)
        except SystemExit as exc:
            code = exc.code
        return code, json.loads(sortie.getvalue().strip().splitlines()[-1])

    def test_cree_puis_ne_change_rien_a_la_relance(self):
        code, premier = self._lancer()
        self.assertEqual((code, premier['statut']), (0, 'cree'))
        rh = ResponsableRH.objects.get(id_personnel=premier['id'])
        self.assertTrue(rh.doit_changer_mot_de_passe)
        self.assertEqual(str(rh.tenant_id), self.tenant)
        from django.contrib.auth.hashers import check_password
        self.assertTrue(check_password(premier['mot_de_passe_temporaire'], rh.mot_de_passe))
        empreinte = rh.mot_de_passe

        code, second = self._lancer()
        self.assertEqual((code, second['statut'], second['id']), (0, 'existant', premier['id']))
        self.assertNotIn('mot_de_passe_temporaire', second)
        rh.refresh_from_db()
        self.assertEqual(rh.mot_de_passe, empreinte)
        self.assertEqual(ResponsableRH.objects.filter(tenant_id=self.tenant).count(), 1)

    def test_un_seul_rh_par_etablissement_sauf_demande_explicite(self):
        self._lancer()
        code, resultat = self._lancer(email='rh.second@hopital.test')
        self.assertEqual((code, resultat['statut']), (0, 'deja_un_rh'))
        self.assertEqual(ResponsableRH.objects.filter(tenant_id=self.tenant).count(), 1)
        code, resultat = self._lancer('--autre-rh', email='rh.second@hopital.test')
        self.assertEqual(resultat['statut'], 'cree')
        self.assertEqual(ResponsableRH.objects.filter(tenant_id=self.tenant).count(), 2)

    def test_email_d_un_autre_agent_refuse(self):
        _creer_agent(Medecin, 'docteur@hopital.test', self.tenant, specialite='X')
        code, resultat = self._lancer(email='docteur@hopital.test')
        self.assertEqual((code, resultat['statut']), (1, 'conflit'))
        self.assertFalse(ResponsableRH.objects.filter(email='docteur@hopital.test').exists())

    def test_meme_email_dans_un_autre_etablissement_est_un_autre_compte(self):
        self._lancer()
        code, resultat = self._lancer(tenant=str(uuid.uuid4()))
        self.assertEqual(resultat['statut'], 'cree')

    def test_entrees_invalides(self):
        code, resultat = self._lancer(tenant='pas-un-uuid')
        self.assertEqual((code, resultat['statut']), (1, 'erreur'))
        code, resultat = self._lancer('--date-embauche', '05/01/2026')
        self.assertEqual((code, resultat['statut']), (1, 'erreur'))
        self.assertFalse(ResponsableRH.objects.exists())


class MotDePasseTemporaireRobusteTests(TestCase):
    def test_assez_long_et_conforme_aux_regles_de_la_fenetre(self):
        import re
        tirages = {generate_temporary_password() for _ in range(200)}
        self.assertEqual(len(tirages), 200)
        for mdp in tirages:
            self.assertGreaterEqual(len(mdp), 15)
            for motif in (r'[A-Z]', r'[a-z]', r'[0-9]', r'[@]'):
                self.assertRegex(mdp, motif)
            self.assertTrue(re.fullmatch(r'Fultang@[A-Za-z0-9]{6}[0-9]', mdp))
