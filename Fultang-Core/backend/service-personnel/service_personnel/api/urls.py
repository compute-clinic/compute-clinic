from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ServiceViewSet, MedecinViewSet, MedecinGeneralisteViewSet, InfirmiereViewSet, ReceptionnisteViewSet,
    ComptableFinancierViewSet, ComptableMatiereViewSet, CaissierViewSet, LaborantinViewSet,
    PharmacienViewSet, DirecteurViewSet, AdminViewSet, AuthVerifyView, PersonnelViewSet, PostesView,
    PrimeViewSet, ProvisionDatabaseView, CreateFirstAdminView, FunctionalServiceInvalidateView,
    ArchiveTenantDataView, DeprovisionTenantDataView,
    AdminActivationVerifyView, AdminActivationCompleteView, TenantAdminEmailsView,
    PrimaryTenantAdminView, ResendAdminActivationView,
)
from .demande_service_views import DemandeServiceViewSet
from .rh_views import (
    CongeViewSet, ContratViewSet, CreneauPlanningViewSet, FichePaieViewSet, TableauDeBordRhViewSet,
)

router = DefaultRouter()
router.register(r'services', ServiceViewSet)
router.register(r'medecins', MedecinViewSet)
router.register(r'medecins-generalistes', MedecinGeneralisteViewSet)
router.register(r'infirmieres', InfirmiereViewSet)
router.register(r'receptionnistes', ReceptionnisteViewSet)
router.register(r'comptables-financiers', ComptableFinancierViewSet)
router.register(r'comptables-matieres', ComptableMatiereViewSet)
router.register(r'caissiers', CaissierViewSet)
router.register(r'laborantins', LaborantinViewSet)
router.register(r'pharmaciens', PharmacienViewSet)
router.register(r'directeurs', DirecteurViewSet)
router.register(r'admins', AdminViewSet)
router.register(r'personnel', PersonnelViewSet, basename='personnel')
router.register(r'primes', PrimeViewSet)
router.register(r'demandes-services', DemandeServiceViewSet, basename='demande-service')
# Gestion RH (Sprint 2) : contrats, congés, planning, paie, chiffres de l'accueil RH.
router.register(r'contrats', ContratViewSet, basename='contrat')
router.register(r'conges', CongeViewSet, basename='conge')
router.register(r'planning', CreneauPlanningViewSet, basename='planning')
router.register(r'paie', FichePaieViewSet, basename='paie')
router.register(r'tableau-rh', TableauDeBordRhViewSet, basename='tableau-rh')

urlpatterns = [
    path('auth/verify/', AuthVerifyView.as_view(), name='auth-verify'),
    path('postes/', PostesView.as_view(), name='postes'),
    path('internal/provision-database/', ProvisionDatabaseView.as_view(), name='internal-provision-database'),
    path('internal/create-first-admin/', CreateFirstAdminView.as_view(), name='internal-create-first-admin'),
    path('internal/primary-tenant-admin/', PrimaryTenantAdminView.as_view(), name='internal-primary-tenant-admin'),
    path('internal/resend-admin-activation/', ResendAdminActivationView.as_view(), name='internal-resend-admin-activation'),
    path('activate-admin/verify/', AdminActivationVerifyView.as_view(), name='activate-admin-verify'),
    path('activate-admin/activate/', AdminActivationCompleteView.as_view(), name='activate-admin-complete'),
    path(
        'internal/functional-services/invalidate/', FunctionalServiceInvalidateView.as_view(),
        name='internal-functional-services-invalidate',
    ),
    path('internal/tenant-admin-emails/', TenantAdminEmailsView.as_view(), name='internal-tenant-admin-emails'),
    path('internal/archive-tenant-data/', ArchiveTenantDataView.as_view(), name='internal-archive-tenant-data'),
    path(
        'internal/deprovision-tenant-data/', DeprovisionTenantDataView.as_view(),
        name='internal-deprovision-tenant-data',
    ),
    path('', include(router.urls)),
]
