from rest_framework import viewsets, filters, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from core.permissions import HasFunctionalServiceEnabled
from .pagination import PatientPagePagination
from .models import (
    Patient, Adresse, Contact, Nationalite,
    PersonneAPrevenir, LienParente, PatientAccessLog,
)
from .access_log_serializers import PatientAccessLogSerializer
from .serializers import (
    PatientSerializer, PatientListSerializer, AdresseSerializer, 
    ContactSerializer, NationaliteSerializer, PersonneAPrevenirSerializer,
    LienParenteSerializer
)

class PatientViewSet(viewsets.ModelViewSet):
    """ViewSet pour gérer le CRUD complet des Patients."""
    queryset = Patient.objects.select_related('adresse').prefetch_related('contacts')
    serializer_class = PatientSerializer
    pagination_class = PatientPagePagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    # Rapport de Serena, § 4.4.2 : le patient se retrouve aussi par son téléphone
    # (le champ de recherche de l'accueil l'annonce). Les numéros sont dans Contact.
    search_fields = ['nom', 'prenom', 'matricule', 'code_identifiant', 'contacts__numero']

    def filter_queryset(self, queryset):
        """Recherche par téléphone insensible aux espaces et à l'indicatif +237."""
        import re
        from django.db.models import F, Func, Value
        resultat = super().filter_queryset(queryset)
        search = (self.request.query_params.get('search') or '').strip()
        chiffres = re.sub(r'\D', '', search)
        if len(chiffres) < 6 or re.search(r'[^\d\s+().-]', search):
            return resultat
        if chiffres.startswith('237') and len(chiffres) > 9:
            chiffres = chiffres[3:]
        par_numero = Contact.objects.filter(patient__isnull=False).annotate(
            chiffres=Func(F('numero'), Value(r'\D'), Value(''), Value('g'), function='REGEXP_REPLACE'),
        ).filter(chiffres__contains=chiffres).values('patient_id')
        return resultat.distinct() | queryset.filter(id__in=par_numero).distinct()
    ordering_fields = ['nom', 'prenom', 'date_naissance', 'created_at']
    ordering = ['nom', 'prenom']

    def get_queryset(self):
        qs = super().get_queryset()
        from medical_workflow.models import Visite
        from medical_workflow.scope import appliquer_portee_service, est_isole_par_service, request_roles
        if est_isole_par_service(request_roles(self.request)):
            visites = appliquer_portee_service(Visite.objects.all(), self.request)
            qs = qs.filter(id__in=visites.values_list('patient_id', flat=True))
        params = self.request.query_params

        birth_year = params.get('birth_year')
        birth_month = params.get('birth_month')
        birth_day = params.get('birth_day')
        if birth_year:
            qs = qs.filter(date_naissance__year=birth_year)
        if birth_month:
            qs = qs.filter(date_naissance__month=birth_month)
        if birth_day:
            qs = qs.filter(date_naissance__day=birth_day)

        created_year = params.get('created_year')
        created_month = params.get('created_month')
        created_day = params.get('created_day')
        if created_year:
            qs = qs.filter(created_at__year=created_year)
        if created_month:
            qs = qs.filter(created_at__month=created_month)
        if created_day:
            qs = qs.filter(created_at__day=created_day)

        return qs

    def get_serializer_class(self):
        """Utilise un serializer allégé pour la liste complète."""
        if self.action == 'list':
            return PatientListSerializer
        return super().get_serializer_class()

    def get_permissions(self):
        """
        Cycle de vie du tenant, Phase 3 (§12-15, cas "Infirmerie") : ce
        ViewSet est partagé par plusieurs rôles (médecins, infirmiers...)
        pour des opérations générales (lecture/écriture d'un Patient) —
        le gater dans son ensemble avec SOINS_INFIRMIERS bloquerait aussi
        les médecins, ce qui serait une erreur. Seule l'action
        `enregistrer_soin` (POST .../soins/) est un geste métier
        RÉELLEMENT propre au rôle infirmier (elle crée un
        `SoinAdministre`) — c'est la seule à porter ce contrôle
        supplémentaire, via l'architecture générique déjà en place
        (`HasFunctionalServiceEnabled.for_service`), jamais une règle
        codée en dur spécifique à ce ViewSet.

        Limite documentée honnêtement : les endpoints généraux partagés
        de ce ViewSet (liste/lecture d'un patient, dossier, examens...)
        restent accessibles même si SOINS_INFIRMIERS est désactivé pour
        le tenant, faute d'un moyen propre de distinguer "un infirmier
        les utilise" de "un médecin les utilise" au niveau actuel du
        modèle de données.
        """
        permissions = super().get_permissions()
        if self.action == 'enregistrer_soin' and self.request.method == 'POST':
            permissions = list(permissions) + [HasFunctionalServiceEnabled.for_service('SOINS_INFIRMIERS')()]
        return permissions

    def _log_access(self, action, patient=None, resource=""):
        PatientAccessLog.record(self.request, action, patient=patient, resource=resource)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        search = request.query_params.get("search", "")
        resource = "patients/"
        if search:
            resource = f"patients/?search={search[:120]}"
        self._log_access(PatientAccessLog.Action.LIST, resource=resource)
        return response

    def retrieve(self, request, *args, **kwargs):
        patient = self.get_object()
        response = super().retrieve(request, *args, **kwargs)
        self._log_access(
            PatientAccessLog.Action.READ,
            patient=patient,
            resource=f"patients/{patient.pk}/",
        )
        return response

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        patient_id = response.data.get("id")
        patient = Patient.objects.filter(pk=patient_id).first() if patient_id else None
        self._log_access(
            PatientAccessLog.Action.CREATE,
            patient=patient,
            resource="patients/",
        )
        return response

    def update(self, request, *args, **kwargs):
        patient = self.get_object()
        response = super().update(request, *args, **kwargs)
        self._log_access(
            PatientAccessLog.Action.UPDATE,
            patient=patient,
            resource=f"patients/{patient.pk}/",
        )
        return response

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True  # sans cela, modifier un seul champ (l'adresse) était refusé
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        patient = self.get_object()
        pk = patient.pk
        self._log_access(
            PatientAccessLog.Action.DELETE,
            patient=patient,
            resource=f"patients/{pk}/",
        )
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=['get'], url_path='prochain-matricule')
    def prochain_matricule(self, request):
        """Retourne le prochain matricule disponible pour un nouveau patient."""
        next_matricule = Patient.generate_next_matricule()
        return Response({"prochain_matricule": next_matricule})

    @action(detail=True, methods=['get'])
    def dossier(self, request, pk=None):
        """Retourne une vue agrégée du dossier médical complet."""
        from patient_informations.serializers import PatientDossierSerializer
        patient = self.get_object()
        serializer = PatientDossierSerializer(patient)
        self._log_access(
            PatientAccessLog.Action.READ_DOSSIER,
            patient=patient,
            resource=f"patients/{patient.pk}/dossier/",
        )
        return Response(serializer.data)

    @action(detail=True, methods=['get', 'post'], url_path='soins')
    def enregistrer_soin(self, request, pk=None):
        """GET : soins administrés à ce patient, du plus récent au plus ancien (dossier, séjour).
        POST : enregistre un soin administré à ce patient."""
        from django.db.models import F
        from medical_workflow.serializers import SoinAdministreSerializer
        patient = self.get_object()
        if request.method == 'GET':
            from medical_workflow.models import SoinAdministre
            soins = SoinAdministre.objects.filter(patient=patient).order_by(F('date_heure').desc(nulls_last=True))
            self._log_access(PatientAccessLog.Action.READ_DOSSIER, patient=patient,
                             resource=f"patients/{patient.pk}/soins/")
            return Response(SoinAdministreSerializer(soins, many=True).data)
        data = request.data.copy()
        data['patient'] = patient.id
        from medical_workflow.models import Visite
        from medical_workflow.models.choices import StatutVisite
        if not data.get('visite'):
            # Un soin se rattache à la visite en cours du patient (facturation, reste dû).
            ouverte = Visite.objects.filter(patient=patient, statut=StatutVisite.EN_COURS).order_by('-date_heure').first()
            if ouverte is not None:
                data['visite'] = ouverte.id

        serializer = SoinAdministreSerializer(data=data)
        if serializer.is_valid():
            visite = serializer.validated_data.get('visite')
            # Réglage « soins.actes_factures », tel que copié dans la visite à son ouverture.
            serializer.save(facture=bool(visite is not None and visite.regle('soins.actes_factures')))
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'], url_path='examens')
    def obtenir_examens(self, request, pk=None):
        """Retourne la liste des examens prescrits à ce patient."""
        from medical_workflow.models import Examen
        from medical_workflow.serializers import ExamenSerializer

        patient = self.get_object()
        statut = request.query_params.get('statut')
        examens = Examen.objects.filter(consultation__patient=patient).select_related(
            'consultation'
        ).prefetch_related('prelevements', 'resultat')

        if statut:
            examens = examens.filter(statut=statut)

        serializer = ExamenSerializer(
            examens,
            many=True,
            context={'request': request},
        )
        self._log_access(
            PatientAccessLog.Action.READ_EXAMENS,
            patient=patient,
            resource=f"patients/{patient.pk}/examens/",
        )
        return Response(serializer.data)

    @action(detail=False, methods=['get'], url_path='exporter-medical')
    def exporter_donnees_medicales(self, request):
        """
        Exporte les cas cliniques anonymisés depuis la BD tampon (via le Clinical Agent).
        Cette approche isole le système central des requêtes d'export massif :
        les données sont lues depuis la BD tampon sans impacter la BD principale.

        Paramètres de filtre supportés (transmis à l'agent) :
          ?skip=0&limit=100&sexe=M&groupe_sanguin=A&age_min=18&age_max=65
        """
        import os
        from core.interne import routes
        from core.interne.client import appeler

        # L'export exige la clé API de l'agent clinique et ne doit porter que
        # sur l'établissement de l'utilisateur (X-Tenant-ID transmis).
        cle_api = os.getenv("CLINICAL_AGENT_API_KEY", "")
        rep = appeler(
            routes.AGENT_CLINIQUE, routes.ROUTES_AGENT_CLINIQUE["export"], request=request,
            params=request.query_params.dict() or None, delai=routes.DELAI_LONG,
            entetes={"X-API-Key": cle_api} if cle_api else None,
        )
        if rep.ok:
            response = Response(rep.donnees)
            response["Content-Disposition"] = 'attachment; filename="export_medical_tampon.json"'
            return response
        if rep.statut in (401, 403):
            return Response(
                {"error": "L'agent clinique a refusé l'export (clé API absente ou export non autorisé "
                          "pour cet établissement).", "detail": rep.erreur},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            {"error": "Agent clinique indisponible. Veuillez réessayer dans quelques instants.",
             "detail": rep.erreur},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @action(detail=True, methods=['post'], url_path='rendez-vous')
    def fixer_rendez_vous(self, request, pk=None):
        """Fixe un rendez-vous pour ce patient."""
        from patient_informations.serializers import RendezVousSerializer
        patient = self.get_object()
        data = request.data.copy()
        data['patient'] = patient.id
        
        serializer = RendezVousSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class PatientAccessLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Journal de traçabilité — consultations et modifications dossier patient."""

    queryset = PatientAccessLog.objects.all()
    serializer_class = PatientAccessLogSerializer
    filter_backends = [filters.OrderingFilter]
    ordering = ["-created_at"]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("patient_code"):
            qs = qs.filter(patient_code__icontains=params["patient_code"])
        if params.get("patient_id"):
            qs = qs.filter(patient_id=params["patient_id"])
        if params.get("user_id"):
            qs = qs.filter(user_id=params["user_id"])
        if params.get("action"):
            qs = qs.filter(action=params["action"])
        return qs


class AdresseViewSet(viewsets.ModelViewSet):
    """Gestion des adresses physiques."""
    queryset = Adresse.objects.all()
    serializer_class = AdresseSerializer

class ContactViewSet(viewsets.ModelViewSet):
    """Gestion des moyens de contact (WhatsApp/Téléphone)."""
    queryset = Contact.objects.all()
    serializer_class = ContactSerializer

class NationaliteViewSet(viewsets.ModelViewSet):
    """Gestion des nationalités."""
    queryset = Nationalite.objects.all()
    serializer_class = NationaliteSerializer

class PersonneAPrevenirViewSet(viewsets.ModelViewSet):
    """Gestion des contacts d'urgence."""
    queryset = PersonneAPrevenir.objects.all()
    serializer_class = PersonneAPrevenirSerializer

class LienParenteViewSet(viewsets.ModelViewSet):
    """Gestion des liens de parenté entre Patients et Personnes à Prévenir."""
    queryset = LienParente.objects.all()
    serializer_class = LienParenteSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['patient', 'personne_a_prevenir']
