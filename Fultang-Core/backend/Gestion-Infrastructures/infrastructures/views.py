from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.permissions import (
    EcritureReservee, HasFunctionalServiceEnabled, droits_infra_actifs, roles_de,
)
from config.personnel_client import noms_des_services
from .lits import LitIndisponible, atomique, liberer, occuper, recalculer_disponibilite
from .models import Batiment, Etage, EtatLit, Lit, Salle, StatutBatiment, StatutSalle, TypeBatiment, TypeSalle
from .serializers import (
    BatimentSerializer, EtageSerializer, LitSerializer, SalleSerializer, TypeBatimentSerializer,
    TypeSalleSerializer, creer_etages_manquants,
)

# Le directeur décide des bâtiments (ressource critique) ; l'administrateur les demande.
ROLES_DECISION_BATIMENT = frozenset({'Directeur', 'PLATFORM_ADMIN'})
# Ceux qui affectent un lit ou le remettent en service après nettoyage.
ROLES_SOINS = frozenset({'Infirmiere', 'Medecin', 'MedecinGeneraliste', 'Receptionniste',
                         'Admin', 'Directeur', 'PLATFORM_ADMIN'})


def identifiant_appelant(request):
    valeur = str(getattr(request.user, 'id', '') or '')
    import uuid
    try:
        return uuid.UUID(valeur)
    except ValueError:
        return None


def refus(message, code=status.HTTP_403_FORBIDDEN):
    return Response({'detail': message}, status=code)


def peut(request, roles):
    return not droits_infra_actifs() or bool(roles_de(request) & roles)


# IP-S1-04 : lecture libre, écriture réservée à la direction (drapeau INFRA_PERMISSIONS_ENFORCED).
PERMISSIONS_INFRASTRUCTURES = [
    IsAuthenticated,
    HasFunctionalServiceEnabled.for_service('GESTION_INFRASTRUCTURES'),
    EcritureReservee,
]


class TypeBatimentViewSet(viewsets.ModelViewSet):
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = TypeBatiment.objects.all()
    serializer_class = TypeBatimentSerializer


class TypeSalleViewSet(viewsets.ModelViewSet):
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = TypeSalle.objects.all()
    serializer_class = TypeSalleSerializer


class BatimentViewSet(viewsets.ModelViewSet):
    """Bâtiments : l'administrateur dépose une demande, le directeur la valide (étages créés) ou la rejette."""
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = Batiment.objects.select_related('type').all()
    serializer_class = BatimentSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        statut_demande = self.request.query_params.get('statut')
        if statut_demande:
            qs = qs.filter(statut=statut_demande)
        return qs

    def perform_create(self, serializer):
        serializer.save(statut=StatutBatiment.DEMANDE, demande_par_id=identifiant_appelant(self.request),
                        date_demande=timezone.now())

    def destroy(self, request, *args, **kwargs):
        batiment = self.get_object()
        if batiment.statut not in (StatutBatiment.DEMANDE, StatutBatiment.REJETE):
            return refus("Un bâtiment validé ne se supprime pas : le directeur le met hors service.",
                         status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)

    def _decision(self, request):
        if not peut(request, ROLES_DECISION_BATIMENT):
            return None, refus("Seul le directeur valide, rejette ou ferme un bâtiment.")
        return self.get_object(), None

    @action(detail=True, methods=['post'])
    def valider(self, request, pk=None):
        with atomique():
            return self._valider(request)

    def _valider(self, request):
        batiment, erreur = self._decision(request)
        if erreur:
            return erreur
        if batiment.statut != StatutBatiment.DEMANDE:
            return refus(f"Ce bâtiment n'est pas en attente ({batiment.get_statut_display().lower()}).",
                         status.HTTP_400_BAD_REQUEST)
        batiment.statut = StatutBatiment.VALIDE
        batiment.decide_par_id = identifiant_appelant(request)
        batiment.date_decision = timezone.now()
        batiment.save(update_fields=['statut', 'decide_par_id', 'date_decision'])
        creer_etages_manquants(batiment)
        return Response(self.get_serializer(batiment).data)

    @action(detail=True, methods=['post'])
    def rejeter(self, request, pk=None):
        batiment, erreur = self._decision(request)
        if erreur:
            return erreur
        if batiment.statut != StatutBatiment.DEMANDE:
            return refus("Seule une demande en attente se rejette.", status.HTTP_400_BAD_REQUEST)
        motif = (request.data.get('motif') or '').strip()
        if not motif:
            return Response({'motif': ["Donnez le motif du rejet : l'administrateur corrigera sa demande."]},
                            status=status.HTTP_400_BAD_REQUEST)
        batiment.statut = StatutBatiment.REJETE
        batiment.motif_rejet = motif
        batiment.decide_par_id = identifiant_appelant(request)
        batiment.date_decision = timezone.now()
        batiment.save(update_fields=['statut', 'motif_rejet', 'decide_par_id', 'date_decision'])
        return Response(self.get_serializer(batiment).data)

    @action(detail=True, methods=['post'], url_path='hors-service')
    def hors_service(self, request, pk=None):
        batiment, erreur = self._decision(request)
        if erreur:
            return erreur
        if batiment.statut != StatutBatiment.VALIDE:
            return refus("Seul un bâtiment validé se met hors service.", status.HTTP_400_BAD_REQUEST)
        if Lit.objects.filter(salle__etage__batiment=batiment, etat=EtatLit.OCCUPE).exists():
            return refus("Des patients occupent encore des lits dans ce bâtiment.", status.HTTP_400_BAD_REQUEST)
        batiment.statut = StatutBatiment.HORS_SERVICE
        batiment.decide_par_id = identifiant_appelant(request)
        batiment.date_decision = timezone.now()
        batiment.save(update_fields=['statut', 'decide_par_id', 'date_decision'])
        Salle.objects.filter(etage__batiment=batiment).update(statut=StatutSalle.HORS_SERVICE)
        return Response(self.get_serializer(batiment).data)


class EtageViewSet(viewsets.ModelViewSet):
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = Etage.objects.select_related('batiment').all()
    serializer_class = EtageSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        batiment_id = self.request.query_params.get('batiment')
        if batiment_id:
            qs = qs.filter(batiment_id=batiment_id)
        return qs

    def destroy(self, request, *args, **kwargs):
        etage = self.get_object()
        if etage.salles.exists():
            return refus("Cet étage a des salles : supprimez-les ou déplacez-les d'abord.",
                         status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)


LITS_ORDONNES = Prefetch('lits', queryset=Lit.objects.order_by('numero'))


class SalleViewSet(viewsets.ModelViewSet):
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = Salle.objects.select_related('type', 'etage', 'etage__batiment').prefetch_related(LITS_ORDONNES)
    serializer_class = SalleSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params

        service_id = params.get('service')
        if service_id:
            qs = qs.filter(service_id=service_id)

        statut_salle = params.get('statut')
        if statut_salle:
            qs = qs.filter(statut=statut_salle)

        if params.get('places_disponibles') == 'true':
            qs = qs.filter(lits__etat=EtatLit.LIBRE).exclude(
                statut__in=[StatutSalle.HORS_SERVICE, StatutSalle.EN_MAINTENANCE, StatutSalle.RESERVEE]).distinct()

        batiment_id = params.get('batiment')
        if batiment_id:
            qs = qs.filter(etage__batiment_id=batiment_id)

        etage_id = params.get('etage')
        if etage_id:
            qs = qs.filter(etage_id=etage_id)

        return qs

    def destroy(self, request, *args, **kwargs):
        salle = self.get_object()
        if salle.lits.filter(etat=EtatLit.OCCUPE).exists():
            return refus("Un patient occupe un lit de cette salle : elle ne peut pas être supprimée.",
                         status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)


class LitViewSet(viewsets.ReadOnlyModelViewSet):
    """Lits réels. Lecture : tout compte connecté. Affectation et libération : soignants et direction.

    - GET  /lits/?salle=&service=&etat=LIBRE
    - POST /lits/occuper/   {salle, numero, hospitalisation_id, patient_id} (409 si le lit n'est pas libre)
    - POST /lits/liberer/   {hospitalisation_id, apres_nettoyage: true}
    - POST /lits/<id>/pret/ : nettoyage fini, le lit redevient libre
    - POST /lits/<id>/hors-service/ et /remettre-en-service/ : direction
    """
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('GESTION_INFRASTRUCTURES')]
    serializer_class = LitSerializer
    queryset = Lit.objects.select_related('salle', 'salle__etage', 'salle__etage__batiment').all()

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get('salle'):
            qs = qs.filter(salle_id=params['salle'])
        if params.get('service'):
            qs = qs.filter(salle__service_id=params['service'])
        if params.get('etat'):
            qs = qs.filter(etat=params['etat'])
        if params.get('hospitalisation_id'):
            qs = qs.filter(hospitalisation_id=params['hospitalisation_id'])
        return qs

    @action(detail=False, methods=['post'])
    def occuper(self, request):
        if not peut(request, ROLES_SOINS):
            return refus("Votre rôle ne permet pas d'affecter un lit.")
        salle_id = request.data.get('salle')
        numero = request.data.get('numero')
        hospitalisation_id = str(request.data.get('hospitalisation_id') or '').strip()
        if not salle_id or not numero or not hospitalisation_id:
            return Response({'detail': "salle, numero et hospitalisation_id sont obligatoires."},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            lit = occuper(int(salle_id), int(numero), hospitalisation_id, request.data.get('patient_id'))
        except (TypeError, ValueError):
            return Response({'detail': "salle et numero sont des nombres."}, status=status.HTTP_400_BAD_REQUEST)
        except LitIndisponible as exc:
            code = status.HTTP_404_NOT_FOUND if exc.code == 'LIT_INCONNU' else status.HTTP_409_CONFLICT
            return Response({'detail': exc.message, 'code': exc.code}, status=code)
        return Response(self.get_serializer(lit).data)

    @action(detail=False, methods=['post'])
    def liberer(self, request):
        if not peut(request, ROLES_SOINS):
            return refus("Votre rôle ne permet pas de libérer un lit.")
        hospitalisation_id = str(request.data.get('hospitalisation_id') or '').strip()
        if not hospitalisation_id:
            return Response({'detail': "hospitalisation_id est obligatoire."}, status=status.HTTP_400_BAD_REQUEST)
        apres_nettoyage = str(request.data.get('apres_nettoyage', 'true')).lower() not in ('0', 'false', 'non')
        lits = liberer(hospitalisation_id, apres_nettoyage=apres_nettoyage)
        return Response({'liberes': self.get_serializer(lits, many=True).data})

    def _changer_etat(self, request, etats_depart, etat_final, roles, message):
        if not peut(request, roles):
            return refus(message)
        lit = self.get_object()
        if lit.etat not in etats_depart:
            return refus(f"Le lit {lit.numero} est {lit.get_etat_display().lower()}.", status.HTTP_400_BAD_REQUEST)
        lit.etat = etat_final
        lit.save(update_fields=['etat', 'date_maj'])
        recalculer_disponibilite(lit.salle)
        return Response(self.get_serializer(lit).data)

    @action(detail=True, methods=['post'])
    def pret(self, request, pk=None):
        return self._changer_etat(request, (EtatLit.NETTOYAGE,), EtatLit.LIBRE, ROLES_SOINS,
                                  "Votre rôle ne permet pas de remettre un lit en service.")

    @action(detail=True, methods=['post'], url_path='hors-service')
    def hors_service(self, request, pk=None):
        return self._changer_etat(request, (EtatLit.LIBRE, EtatLit.NETTOYAGE), EtatLit.HORS_SERVICE,
                                  {'Admin', 'Directeur', 'PLATFORM_ADMIN'},
                                  "Seule la direction met un lit hors service.")

    @action(detail=True, methods=['post'], url_path='remettre-en-service')
    def remettre_en_service(self, request, pk=None):
        return self._changer_etat(request, (EtatLit.HORS_SERVICE,), EtatLit.LIBRE,
                                  {'Admin', 'Directeur', 'PLATFORM_ADMIN'},
                                  "Seule la direction remet un lit en service.")


class ArborescenceView(APIView):
    """GET /api/arborescence/ : bâtiments → étages → salles de l'établissement, en une réponse (IP-S1-06, SAL-2).

    Un établissement sans bâtiment reçoit {"batiments": [], ...} : jamais d'erreur pour une structure vide.
    Les salles portent le nom réel de leur service (lu une fois au personnel).
    """
    permission_classes = PERMISSIONS_INFRASTRUCTURES

    def get(self, request):
        noms = noms_des_services(request)
        batiments = Batiment.objects.select_related('type').prefetch_related(
            'etages__salles__type', 'etages__salles__lits').order_by('code', 'nom', 'id')
        arbre = []
        totaux = {'batiments': 0, 'etages': 0, 'salles': 0, 'places': 0, 'places_disponibles': 0,
                  'lits': 0, 'lits_occupes': 0, 'lits_libres': 0, 'batiments_en_attente': 0}
        for batiment in batiments:
            etages = []
            for etage in sorted(batiment.etages.all(), key=lambda e: (e.numero, e.id)):
                salles = []
                for salle in sorted(etage.salles.all(), key=lambda x: (str(x.numero), x.id)):
                    lits = sorted(salle.lits.all(), key=lambda lit: lit.numero)
                    disponibles = sum(1 for lit in lits if lit.etat == EtatLit.LIBRE) if lits else (
                        salle.nb_places_disponibles if salle.nb_places_disponibles is not None else salle.capacite)
                    occupes = sum(1 for lit in lits if lit.etat == EtatLit.OCCUPE)
                    salles.append({
                        'id': salle.id, 'numero': salle.numero, 'code': f"{batiment.code or 'B' + str(batiment.id)}-{salle.numero}",
                        'nom': salle.nom,
                        'lits': [{'id': lit.id, 'numero': lit.numero, 'etat': lit.etat} for lit in lits],
                        'nb_lits_occupes': occupes,
                        'type': salle.type_id, 'type_nom': salle.type.nom, 'statut': salle.statut,
                        'nb_places_total': salle.capacite, 'nb_places_disponibles': disponibles,
                        'nb_lits': salle.nb_lits,
                        'accueil': salle.type.accueil, 'unite_capacite': salle.unite_capacite,
                        'service': salle.service_id,
                        'service_nom': (noms.get(int(salle.service_id)) or f"Service #{salle.service_id}")
                        if salle.service_id else "Non affecté",
                    })
                    totaux['salles'] += 1
                    # Places : salles qui accueillent des places (attente, consultation…) ; une chambre compte ses lits.
                    if salle.type.accueil == 'PLACES':
                        totaux['places'] += salle.capacite or 0
                        totaux['places_disponibles'] += salle.capacite or 0
                    totaux['lits'] += len(lits)
                    totaux['lits_occupes'] += occupes
                    totaux['lits_libres'] += sum(1 for lit in lits if lit.etat == EtatLit.LIBRE)
                etages.append({'id': etage.id, 'numero': etage.numero, 'nom': etage.nom, 'salles': salles})
                totaux['etages'] += 1
            arbre.append({
                'id': batiment.id, 'nom': batiment.nom, 'code': batiment.code, 'statut': batiment.statut,
                'statut_libelle': batiment.get_statut_display(),
                'type': batiment.type_id, 'type_nom': batiment.type.nom,
                'nb_etages': batiment.nb_etages, 'date_construction': batiment.date_construction,
                'responsable_id': batiment.responsable_id, 'etages': etages,
            })
            totaux['batiments'] += 1
            if batiment.statut == StatutBatiment.DEMANDE:
                totaux['batiments_en_attente'] += 1
        # noms_des_services_lus faux : le personnel n'a pas répondu, les salles affichent « Service #n ».
        return Response({'batiments': arbre, 'totaux': totaux, 'noms_des_services_lus': bool(noms)})

