from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from config.personnel_client import noms_des_services
from django.db.models import Q
from config.permissions import EcritureReservee, HasFunctionalServiceEnabled
from .models import TypeBatiment, TypeSalle, Batiment, Etage, Salle
from .serializers import TypeBatimentSerializer, TypeSalleSerializer, BatimentSerializer, EtageSerializer, SalleSerializer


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
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = Batiment.objects.select_related('type').all()
    serializer_class = BatimentSerializer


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


class SalleViewSet(viewsets.ModelViewSet):
    permission_classes = PERMISSIONS_INFRASTRUCTURES
    queryset = Salle.objects.select_related('type', 'etage', 'etage__batiment').all()
    serializer_class = SalleSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params

        service_id = params.get('service')
        if service_id:
            qs = qs.filter(service_id=service_id)

        statut = params.get('statut')
        if statut:
            qs = qs.filter(statut=statut)

        if params.get('places_disponibles') == 'true':
            qs = qs.filter(
                Q(nb_places_disponibles__gt=0) | Q(nb_places_disponibles__isnull=True, capacite__gt=0)
            )

        batiment_id = params.get('batiment')
        if batiment_id:
            qs = qs.filter(etage__batiment_id=batiment_id)

        etage_id = params.get('etage')
        if etage_id:
            qs = qs.filter(etage_id=etage_id)

        return qs


class ArborescenceView(APIView):
    """GET /api/arborescence/ : bâtiments → étages → salles de l'établissement, en une réponse (IP-S1-06, SAL-2).

    Un établissement sans bâtiment reçoit {"batiments": [], ...} : jamais d'erreur pour une structure vide.
    Les salles portent le nom réel de leur service (lu une fois au personnel).
    """
    permission_classes = PERMISSIONS_INFRASTRUCTURES

    def get(self, request):
        noms = noms_des_services(request)
        batiments = Batiment.objects.select_related('type').prefetch_related(
            'etages__salles__type').order_by('nom', 'id')
        arbre = []
        totaux = {'batiments': 0, 'etages': 0, 'salles': 0, 'places': 0, 'places_disponibles': 0}
        for batiment in batiments:
            etages = []
            for etage in sorted(batiment.etages.all(), key=lambda e: (e.numero, e.id)):
                salles = []
                for salle in sorted(etage.salles.all(), key=lambda x: (str(x.numero), x.id)):
                    disponibles = salle.nb_places_disponibles if salle.nb_places_disponibles is not None else salle.capacite
                    salles.append({
                        'id': salle.id, 'numero': salle.numero, 'nom': salle.nom,
                        'type': salle.type_id, 'type_nom': salle.type.nom, 'statut': salle.statut,
                        'nb_places_total': salle.capacite, 'nb_places_disponibles': disponibles,
                        'nb_lits': salle.nb_lits,
                        'service': salle.service_id,
                        'service_nom': (noms.get(int(salle.service_id)) or f"Service #{salle.service_id}")
                        if salle.service_id else "Non affecté",
                    })
                    totaux['salles'] += 1
                    totaux['places'] += salle.capacite or 0
                    totaux['places_disponibles'] += disponibles or 0
                etages.append({'id': etage.id, 'numero': etage.numero, 'salles': salles})
                totaux['etages'] += 1
            arbre.append({
                'id': batiment.id, 'nom': batiment.nom, 'type': batiment.type_id, 'type_nom': batiment.type.nom,
                'nb_etages': batiment.nb_etages, 'date_construction': batiment.date_construction,
                'responsable_id': batiment.responsable_id, 'etages': etages,
            })
            totaux['batiments'] += 1
        # noms_des_services_lus faux : le personnel n'a pas répondu, les salles affichent « Service #n ».
        return Response({'batiments': arbre, 'totaux': totaux, 'noms_des_services_lus': bool(noms)})

