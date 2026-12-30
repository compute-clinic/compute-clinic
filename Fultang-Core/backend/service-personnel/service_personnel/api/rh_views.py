"""Gestion RH (Sprint 2, RG-PI-02, BF-32) : contrats, congés, planning et paie.

Droits, derrière RH_PERMISSIONS_ENFORCED (allumé par défaut) :
- le responsable RH et la direction lisent tout et écrivent ;
- un autre agent ne lit que ce qui le concerne et ne fait que demander ou annuler ses propres congés.
"""
import datetime
import uuid

from django.conf import settings
from django.db import router, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import (
    jours_ouvrables, Admin, Caissier, ComptableFinancier, ComptableMatiere, Conge, Contrat, CreneauPlanning, Creneau,
    Directeur, FichePaie, Infirmiere, Laborantin, Medecin, MedecinGeneraliste, Pharmacien,
    Receptionniste, ResponsableRH, Statut, StatutConge, StatutContrat, StatutFichePaie, TypeConge,
    TypeContrat, normaliser_statut,
)
from .permissions import ROLES_GESTION_PERSONNEL, EcritureReservee, droits_rh_actifs, roles_de
from .rh_paie import bornes_du_mois, calculer_fiche

MODELES_AGENTS = [
    Medecin, MedecinGeneraliste, Infirmiere, Receptionniste, ComptableFinancier, ComptableMatiere,
    Caissier, Laborantin, Pharmacien, Directeur, Admin, ResponsableRH,
]


def trouver_agent(personnel_id):
    try:
        uuid.UUID(str(personnel_id))
    except (TypeError, ValueError):
        return None
    for modele in MODELES_AGENTS:
        agent = modele.objects.select_related('service').filter(id_personnel=personnel_id).first()
        if agent is not None:
            return agent
    return None


def annuaire():
    """Identifiant → résumé de l'agent, pour nommer les agents dans les listes sans N requêtes par ligne."""
    from .views import serialize_personnel  # import local : views importe ce module indirectement par urls
    resultat = {}
    for modele in MODELES_AGENTS:
        for agent in modele.objects.select_related('service').all():
            fiche = serialize_personnel(agent, modele)
            resultat[fiche['id']] = {
                'id': fiche['id'], 'nom': fiche['nom'], 'prenom': fiche['prenom'],
                'matricule': fiche['matricule'], 'poste': fiche['poste'],
                'poste_libelle': fiche['poste_libelle'], 'service': fiche['service'],
                'service_nom': fiche['service_nom'], 'statut': fiche['statut'],
            }
    return resultat


def est_gestionnaire(request):
    if not droits_rh_actifs():
        return True
    return bool(roles_de(request) & ROLES_GESTION_PERSONNEL)


def identifiant_appelant(request):
    return str(getattr(request.user, 'id', '') or '')


def jours_conges_annuels():
    return int(getattr(settings, 'CONGE_JOURS_ANNUELS', 18))


class AgentNommeMixin:
    """Ajoute « agent » (nom, poste, service) à chaque objet renvoyé."""

    def get_serializer_context(self):
        contexte = super().get_serializer_context()
        if getattr(self, '_annuaire', None) is None:
            self._annuaire = annuaire()
        contexte['annuaire'] = self._annuaire
        return contexte


class AvecAgentSerializer(serializers.ModelSerializer):
    agent = serializers.SerializerMethodField()

    def get_agent(self, obj):
        return (self.context.get('annuaire') or {}).get(str(obj.personnel_id))

    def valider_agent(self, personnel_id, actif=True):
        agent = trouver_agent(personnel_id)
        if agent is None:
            raise serializers.ValidationError({'personnel_id': ["Aucun agent avec cet identifiant."]})
        if actif and normaliser_statut(agent.statut) not in (Statut.ACTIF, Statut.CONGE):
            raise serializers.ValidationError(
                {'personnel_id': [f"{agent.prenom} {agent.nom} n'est pas actif (statut : {agent.statut})."]})
        return agent


# --------------------------------------------------------------------------- contrats

class ContratSerializer(AvecAgentSerializer):
    type_contrat_libelle = serializers.CharField(source='get_type_contrat_display', read_only=True)
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)

    class Meta:
        model = Contrat
        fields = ['id', 'personnel_id', 'agent', 'type_contrat', 'type_contrat_libelle', 'poste_occupe',
                  'date_debut', 'date_fin', 'salaire_base', 'statut', 'statut_libelle', 'observations',
                  'cree_par_id', 'date_creation']
        read_only_fields = ['statut', 'cree_par_id', 'date_creation']

    def validate(self, attrs):
        instance = self.instance
        personnel_id = attrs.get('personnel_id', getattr(instance, 'personnel_id', None))
        type_contrat = attrs.get('type_contrat', getattr(instance, 'type_contrat', None))
        debut = attrs.get('date_debut', getattr(instance, 'date_debut', None))
        fin = attrs.get('date_fin', getattr(instance, 'date_fin', None))
        salaire = attrs.get('salaire_base', getattr(instance, 'salaire_base', None))
        agent = self.valider_agent(personnel_id, actif=False) if (instance is None or 'personnel_id' in attrs) \
            else trouver_agent(personnel_id)
        if agent is not None and debut and agent.date_embauche and debut < agent.date_embauche:
            raise serializers.ValidationError({'date_debut': [
                f"Le contrat ne peut pas commencer avant la date d'embauche ({agent.date_embauche:%d/%m/%Y})."]})
        if type_contrat == TypeContrat.CDI and fin:
            raise serializers.ValidationError({'date_fin': ["Un CDI n'a pas de date de fin."]})
        if type_contrat != TypeContrat.CDI and not fin:
            raise serializers.ValidationError({'date_fin': ["La date de fin est obligatoire pour ce type de contrat."]})
        if fin and debut and fin < debut:
            raise serializers.ValidationError({'date_fin': ["La date de fin précède la date de début."]})
        if salaire is not None and salaire <= 0:
            raise serializers.ValidationError({'salaire_base': ["Le salaire de base doit être positif."]})
        autres = Contrat.objects.filter(personnel_id=personnel_id, statut=StatutContrat.EN_COURS)
        if instance is not None:
            autres = autres.exclude(pk=instance.pk)
        if autres.exists():
            raise serializers.ValidationError({'personnel_id': [
                "Cet agent a déjà un contrat en cours : terminez-le avant d'en saisir un nouveau."]})
        return attrs


@extend_schema(tags=['RH - Contrats'])
class ContratViewSet(AgentNommeMixin, viewsets.ModelViewSet):
    serializer_class = ContratSerializer
    pagination_class = None
    permission_classes = [IsAuthenticated, EcritureReservee.pour(ROLES_GESTION_PERSONNEL)]

    def get_queryset(self):
        qs = Contrat.objects.all()
        if not est_gestionnaire(self.request):
            qs = qs.filter(personnel_id=identifiant_appelant(self.request) or None)
        params = self.request.query_params
        if params.get('personnel_id'):
            qs = qs.filter(personnel_id=params['personnel_id'])
        if params.get('statut'):
            qs = qs.filter(statut=params['statut'])
        return qs

    def perform_create(self, serializer):
        serializer.save(cree_par_id=identifiant_appelant(self.request) or None)

    def destroy(self, request, *args, **kwargs):
        contrat = self.get_object()
        if contrat.fiches.filter(statut=StatutFichePaie.VALIDEE).exists():
            return Response({'detail': "Ce contrat a des fiches de paie validées : terminez-le au lieu de le supprimer."},
                            status=status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)

    @extend_schema(summary="Terminer ou résilier un contrat",
                   description='Corps : {"date_fin": "AAAA-MM-JJ", "statut": "TERMINE" | "RESILIE"}')
    @action(detail=True, methods=['post'])
    def terminer(self, request, pk=None):
        contrat = self.get_object()
        if contrat.statut != StatutContrat.EN_COURS:
            return Response({'detail': "Ce contrat n'est plus en cours."}, status=status.HTTP_400_BAD_REQUEST)
        nouveau_statut = request.data.get('statut') or StatutContrat.TERMINE
        if nouveau_statut not in (StatutContrat.TERMINE, StatutContrat.RESILIE):
            return Response({'statut': ["TERMINE ou RESILIE."]}, status=status.HTTP_400_BAD_REQUEST)
        fin = serializers.DateField().to_internal_value(request.data.get('date_fin') or str(datetime.date.today()))
        if fin < contrat.date_debut:
            return Response({'date_fin': ["La date de fin précède la date de début."]}, status=status.HTTP_400_BAD_REQUEST)
        contrat.date_fin = fin
        contrat.statut = nouveau_statut
        contrat.save(update_fields=['date_fin', 'statut', 'date_maj'])
        return Response(self.get_serializer(contrat).data)


# --------------------------------------------------------------------------- congés

def jours_annuels_pris(personnel_id, annee, sauf=None):
    """Jours ouvrables de congé annuel approuvés dans l'année (un congé à cheval sur deux années est partagé)."""
    debut, fin = datetime.date(annee, 1, 1), datetime.date(annee, 12, 31)
    qs = Conge.objects.filter(personnel_id=personnel_id, type_conge=TypeConge.ANNUEL,
                              statut=StatutConge.APPROUVE, date_debut__lte=fin, date_fin__gte=debut)
    if sauf is not None:
        qs = qs.exclude(pk=sauf.pk)
    return sum(jours_ouvrables(max(conge.date_debut, debut), min(conge.date_fin, fin)) for conge in qs)


def contrat_couvrant(personnel_id, debut, fin):
    """Le contrat en cours qui couvre toute la période, ou None."""
    for contrat in Contrat.objects.filter(personnel_id=personnel_id, statut=StatutContrat.EN_COURS,
                                          date_debut__lte=debut):
        if contrat.date_fin is None or contrat.date_fin >= fin:
            return contrat
    return None


class CongeSerializer(AvecAgentSerializer):
    type_conge_libelle = serializers.CharField(source='get_type_conge_display', read_only=True)
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)
    nb_jours = serializers.IntegerField(read_only=True)
    nb_jours_calendaires = serializers.IntegerField(read_only=True)
    personnel_id = serializers.UUIDField(required=False)

    class Meta:
        model = Conge
        fields = ['id', 'personnel_id', 'agent', 'type_conge', 'type_conge_libelle', 'date_debut', 'date_fin',
                  'nb_jours', 'nb_jours_calendaires', 'motif', 'statut', 'statut_libelle', 'demande_par_id', 'decide_par_id',
                  'date_decision', 'commentaire_decision', 'date_creation']
        read_only_fields = ['statut', 'demande_par_id', 'decide_par_id', 'date_decision',
                            'commentaire_decision', 'date_creation']

    def validate(self, attrs):
        instance = self.instance
        personnel_id = attrs.get('personnel_id', getattr(instance, 'personnel_id', None))
        if not personnel_id:
            raise serializers.ValidationError({'personnel_id': ["Agent obligatoire."]})
        debut = attrs.get('date_debut', getattr(instance, 'date_debut', None))
        fin = attrs.get('date_fin', getattr(instance, 'date_fin', None))
        if instance is None or 'personnel_id' in attrs:
            self.valider_agent(personnel_id, actif=False)
        if debut and fin and fin < debut:
            raise serializers.ValidationError({'date_fin': ["La date de fin précède la date de début."]})
        if debut and fin and contrat_couvrant(personnel_id, debut, fin) is None:
            raise serializers.ValidationError({'date_debut': [
                "Pas de congé hors contrat : l'agent n'a pas de contrat en cours qui couvre ces dates."]})
        if debut and fin and jours_ouvrables(debut, fin) == 0:
            raise serializers.ValidationError({'date_fin': ["Ces dates ne comptent aucun jour ouvrable."]})
        chevauchement = Conge.objects.filter(
            personnel_id=personnel_id, statut__in=[StatutConge.DEMANDE, StatutConge.APPROUVE],
            date_debut__lte=fin, date_fin__gte=debut)
        if instance is not None:
            chevauchement = chevauchement.exclude(pk=instance.pk)
        if chevauchement.exists():
            raise serializers.ValidationError({'date_debut': [
                "Ces dates chevauchent un autre congé demandé ou approuvé de cet agent."]})
        return attrs


@extend_schema(tags=['RH - Congés'])
class CongeViewSet(AgentNommeMixin, viewsets.ModelViewSet):
    serializer_class = CongeSerializer
    pagination_class = None
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Conge.objects.all()
        if not est_gestionnaire(self.request):
            qs = qs.filter(personnel_id=identifiant_appelant(self.request) or None)
        params = self.request.query_params
        if params.get('personnel_id'):
            qs = qs.filter(personnel_id=params['personnel_id'])
        if params.get('statut'):
            qs = qs.filter(statut=params['statut'])
        if params.get('en_cours_le'):
            jour = params['en_cours_le']
            qs = qs.filter(date_debut__lte=jour, date_fin__gte=jour)
        return qs

    def create(self, request, *args, **kwargs):
        donnees = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        if not est_gestionnaire(request):
            # Un agent ne demande un congé que pour lui-même.
            donnees['personnel_id'] = identifiant_appelant(request)
        serializer = self.get_serializer(data=donnees)
        serializer.is_valid(raise_exception=True)
        serializer.save(demande_par_id=identifiant_appelant(request) or None, statut=StatutConge.DEMANDE)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        conge = self.get_object()
        if not est_gestionnaire(request):
            return Response({'detail': "Seul le responsable RH modifie un congé ; vous pouvez l'annuler."},
                            status=status.HTTP_403_FORBIDDEN)
        if conge.statut != StatutConge.DEMANDE:
            return Response({'detail': "Seule une demande en attente se modifie."}, status=status.HTTP_400_BAD_REQUEST)
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        return Response({'detail': "Un congé ne se supprime pas : annulez-le."},
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def _decider(self, request, statut_final):
        if not est_gestionnaire(request):
            return Response({'detail': "Seul le responsable RH ou la direction décide d'un congé."},
                            status=status.HTTP_403_FORBIDDEN)
        conge = self.get_object()
        if conge.statut != StatutConge.DEMANDE:
            return Response({'detail': f"Cette demande est déjà {conge.get_statut_display().lower()}."},
                            status=status.HTTP_400_BAD_REQUEST)
        commentaire = (request.data.get('commentaire') or '').strip()
        if statut_final == StatutConge.REFUSE and not commentaire:
            return Response({'commentaire': ["Donnez le motif du refus."]}, status=status.HTTP_400_BAD_REQUEST)
        if statut_final == StatutConge.APPROUVE and conge.type_conge == TypeConge.ANNUEL:
            droit = jours_conges_annuels()
            for annee in range(conge.date_debut.year, conge.date_fin.year + 1):
                debut = max(conge.date_debut, datetime.date(annee, 1, 1))
                fin = min(conge.date_fin, datetime.date(annee, 12, 31))
                demandes = jours_ouvrables(debut, fin)
                pris = jours_annuels_pris(conge.personnel_id, annee)
                if pris + demandes > droit:
                    return Response({'detail': (
                        f"Droit annuel dépassé pour {annee} : {pris} jour(s) ouvrable(s) déjà pris, {demandes} "
                        f"demandé(s), droit de {droit} jours ouvrables (dimanches et jours fériés non comptés).")}, status=status.HTTP_400_BAD_REQUEST)
        conge.statut = statut_final
        conge.decide_par_id = identifiant_appelant(request) or None
        conge.date_decision = timezone.now()
        conge.commentaire_decision = commentaire
        conge.save(update_fields=['statut', 'decide_par_id', 'date_decision', 'commentaire_decision'])
        return Response(self.get_serializer(conge).data)

    @extend_schema(summary="Approuver une demande de congé")
    @action(detail=True, methods=['post'])
    def approuver(self, request, pk=None):
        return self._decider(request, StatutConge.APPROUVE)

    @extend_schema(summary="Refuser une demande de congé", description='Corps : {"commentaire": "motif"}')
    @action(detail=True, methods=['post'])
    def refuser(self, request, pk=None):
        return self._decider(request, StatutConge.REFUSE)

    @extend_schema(summary="Annuler un congé (l'agent lui-même ou le RH)")
    @action(detail=True, methods=['post'])
    def annuler(self, request, pk=None):
        conge = self.get_object()
        if not est_gestionnaire(request) and str(conge.personnel_id) != identifiant_appelant(request):
            return Response({'detail': "Ce congé n'est pas le vôtre."}, status=status.HTTP_403_FORBIDDEN)
        if conge.statut not in (StatutConge.DEMANDE, StatutConge.APPROUVE):
            return Response({'detail': "Ce congé ne peut plus être annulé."}, status=status.HTTP_400_BAD_REQUEST)
        if conge.statut == StatutConge.APPROUVE and conge.date_debut <= datetime.date.today():
            return Response({'detail': "Un congé déjà commencé ne s'annule pas."}, status=status.HTTP_400_BAD_REQUEST)
        conge.statut = StatutConge.ANNULE
        conge.save(update_fields=['statut'])
        return Response(self.get_serializer(conge).data)

    @extend_schema(summary="Solde de congé annuel d'un agent", description="?personnel_id=<uuid>&annee=2026")
    @action(detail=False, methods=['get'])
    def solde(self, request):
        personnel_id = request.query_params.get('personnel_id') or identifiant_appelant(request)
        if not est_gestionnaire(request) and personnel_id != identifiant_appelant(request):
            return Response({'detail': "Vous ne voyez que votre propre solde."}, status=status.HTTP_403_FORBIDDEN)
        try:
            annee = int(request.query_params.get('annee') or datetime.date.today().year)
        except ValueError:
            return Response({'annee': ["Année invalide."]}, status=status.HTTP_400_BAD_REQUEST)
        droit = jours_conges_annuels()
        pris = jours_annuels_pris(personnel_id, annee)
        return Response({'personnel_id': personnel_id, 'annee': annee, 'droit': droit, 'unite': 'jours ouvrables',
                         'pris': pris, 'restant': max(0, droit - pris)})


# --------------------------------------------------------------------------- planning

GARDE = Creneau.GARDE_24H


class CreneauPlanningSerializer(AvecAgentSerializer):
    creneau_libelle = serializers.CharField(source='get_creneau_display', read_only=True)
    service_nom = serializers.CharField(source='service.nom_service', read_only=True)

    class Meta:
        model = CreneauPlanning
        fields = ['id', 'personnel_id', 'agent', 'service', 'service_nom', 'date', 'creneau', 'creneau_libelle',
                  'notes', 'cree_par_id', 'date_creation']
        read_only_fields = ['cree_par_id', 'date_creation']
        validators = []  # contrainte d'unicité expliquée dans validate()

    def validate(self, attrs):
        instance = self.instance
        personnel_id = attrs.get('personnel_id', getattr(instance, 'personnel_id', None))
        jour = attrs.get('date', getattr(instance, 'date', None))
        creneau = attrs.get('creneau', getattr(instance, 'creneau', None))
        agent = self.valider_agent(personnel_id, actif=True)
        conge = Conge.objects.filter(personnel_id=personnel_id, statut=StatutConge.APPROUVE,
                                     date_debut__lte=jour, date_fin__gte=jour).first()
        if conge:
            raise serializers.ValidationError({'date': [
                f"{agent.prenom} {agent.nom} est en congé ({conge.get_type_conge_display().lower()}) "
                f"du {conge.date_debut:%d/%m} au {conge.date_fin:%d/%m}."]})
        meme_jour = CreneauPlanning.objects.filter(personnel_id=personnel_id, date=jour)
        if instance is not None:
            meme_jour = meme_jour.exclude(pk=instance.pk)
        if meme_jour.filter(creneau=creneau).exists():
            raise serializers.ValidationError({'creneau': ["Cet agent a déjà ce créneau ce jour-là."]})
        if creneau == GARDE and meme_jour.exists():
            raise serializers.ValidationError({'creneau': ["Une garde de 24 h exclut tout autre créneau le même jour."]})
        if creneau != GARDE and meme_jour.filter(creneau=GARDE).exists():
            raise serializers.ValidationError({'creneau': ["Cet agent est déjà de garde 24 h ce jour-là."]})
        return attrs


@extend_schema(tags=['RH - Planning'])
class CreneauPlanningViewSet(AgentNommeMixin, viewsets.ModelViewSet):
    serializer_class = CreneauPlanningSerializer
    pagination_class = None
    permission_classes = [IsAuthenticated, EcritureReservee.pour(ROLES_GESTION_PERSONNEL)]

    def get_queryset(self):
        qs = CreneauPlanning.objects.select_related('service').all()
        params = self.request.query_params
        if not est_gestionnaire(self.request) and not params.get('service'):
            qs = qs.filter(personnel_id=identifiant_appelant(self.request) or None)
        if params.get('service'):
            qs = qs.filter(service_id=params['service'])
        if params.get('personnel_id'):
            qs = qs.filter(personnel_id=params['personnel_id'])
        if params.get('du'):
            qs = qs.filter(date__gte=params['du'])
        if params.get('au'):
            qs = qs.filter(date__lte=params['au'])
        return qs

    def perform_create(self, serializer):
        serializer.save(cree_par_id=identifiant_appelant(self.request) or None)


# --------------------------------------------------------------------------- paie

class FichePaieSerializer(AvecAgentSerializer):
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)

    class Meta:
        model = FichePaie
        fields = ['id', 'personnel_id', 'agent', 'contrat', 'periode', 'salaire_base', 'total_primes',
                  'retenue_absences', 'salaire_brut', 'cotisation_sociale', 'net_a_payer', 'lignes',
                  'statut', 'statut_libelle', 'calcule_le', 'valide_par_id', 'date_validation']
        read_only_fields = fields


@extend_schema(tags=['RH - Paie'])
class FichePaieViewSet(AgentNommeMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = FichePaieSerializer
    pagination_class = None
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = FichePaie.objects.all()
        if not est_gestionnaire(self.request):
            qs = qs.filter(personnel_id=identifiant_appelant(self.request) or None, statut=StatutFichePaie.VALIDEE)
        params = self.request.query_params
        if params.get('periode'):
            qs = qs.filter(periode=params['periode'])
        if params.get('personnel_id'):
            qs = qs.filter(personnel_id=params['personnel_id'])
        return qs

    def _refus(self):
        return Response({'detail': "La paie est gérée par le responsable RH et la direction."},
                        status=status.HTTP_403_FORBIDDEN)

    @extend_schema(summary="Calculer la paie d'un mois",
                   description=('Corps : {"periode": "AAAA-MM"}. Calcule une fiche par agent sous contrat ce mois ; '
                                "recalcule les brouillons, ne touche jamais une fiche validée."))
    @action(detail=False, methods=['post'])
    def calculer(self, request):
        if not est_gestionnaire(request):
            return self._refus()
        periode = (request.data.get('periode') or '').strip()
        try:
            debut, fin = bornes_du_mois(periode)
        except ValueError as exc:
            return Response({'periode': [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        periode = f"{debut:%Y-%m}"
        agents = set(Contrat.objects.filter(date_debut__lte=fin).exclude(date_fin__lt=debut)
                     .values_list('personnel_id', flat=True))
        crees, recalcules, valides = 0, 0, 0
        # Transaction sur la base de l'établissement (le routeur la choisit), pas sur « default ».
        with transaction.atomic(using=router.db_for_write(FichePaie)):
            for personnel_id in agents:
                existante = FichePaie.objects.filter(personnel_id=personnel_id, periode=periode).first()
                if existante and existante.statut == StatutFichePaie.VALIDEE:
                    valides += 1
                    continue
                montants = calculer_fiche(personnel_id, periode)
                if montants is None:
                    continue
                if existante:
                    for champ, valeur in montants.items():
                        setattr(existante, champ, valeur)
                    existante.save()
                    recalcules += 1
                else:
                    FichePaie.objects.create(personnel_id=personnel_id, periode=periode, **montants)
                    crees += 1
        fiches = self.get_queryset().filter(periode=periode)
        return Response({'periode': periode, 'creees': crees, 'recalculees': recalcules, 'deja_validees': valides,
                         'fiches': self.get_serializer(fiches, many=True).data})

    @extend_schema(summary="Valider une fiche de paie (elle ne se recalcule plus)")
    @action(detail=True, methods=['post'])
    def valider(self, request, pk=None):
        if not est_gestionnaire(request):
            return self._refus()
        fiche = self.get_object()
        if fiche.statut == StatutFichePaie.VALIDEE:
            return Response({'detail': "Cette fiche est déjà validée."}, status=status.HTTP_400_BAD_REQUEST)
        fiche.statut = StatutFichePaie.VALIDEE
        fiche.valide_par_id = identifiant_appelant(request) or None
        fiche.date_validation = timezone.now()
        fiche.save(update_fields=['statut', 'valide_par_id', 'date_validation'])
        return Response(self.get_serializer(fiche).data)


# --------------------------------------------------------------------------- tableau de bord RH

@extend_schema(tags=['RH - Tableau de bord'])
class TableauDeBordRhViewSet(viewsets.ViewSet):
    """Chiffres de l'accueil RH en un appel."""
    permission_classes = [IsAuthenticated]

    def list(self, request):
        if not est_gestionnaire(request):
            return Response({'detail': "Réservé au responsable RH et à la direction."},
                            status=status.HTTP_403_FORBIDDEN)
        aujourd_hui = datetime.date.today()
        agents = annuaire()
        par_statut = {}
        sans_service = 0
        for agent in agents.values():
            statut = normaliser_statut(agent['statut']) or agent['statut']
            par_statut[statut] = par_statut.get(statut, 0) + 1
            if agent['service'] is None and agent['poste'] not in ('admin', 'directeur', 'rh'):
                sans_service += 1
        sous_contrat = set(str(x) for x in Contrat.objects.filter(statut=StatutContrat.EN_COURS)
                           .values_list('personnel_id', flat=True))
        sans_contrat = [a for a in agents.values() if a['id'] not in sous_contrat
                        and normaliser_statut(a['statut']) == Statut.ACTIF]
        echeance = aujourd_hui + datetime.timedelta(days=30)
        contrats_echeance = Contrat.objects.filter(statut=StatutContrat.EN_COURS, date_fin__isnull=False,
                                                   date_fin__lte=echeance).order_by('date_fin')
        en_conge = Conge.objects.filter(statut=StatutConge.APPROUVE, date_debut__lte=aujourd_hui,
                                        date_fin__gte=aujourd_hui)
        demandes = Conge.objects.filter(statut=StatutConge.DEMANDE).order_by('date_debut')
        periode = f"{aujourd_hui:%Y-%m}"
        fiches = FichePaie.objects.filter(periode=periode)
        contexte = {'annuaire': agents}
        return Response({
            'effectif_total': len(agents),
            'par_statut': par_statut,
            'sans_service': sans_service,
            'sans_contrat': len(sans_contrat),
            'contrats_echeance': ContratSerializer(contrats_echeance[:10], many=True, context=contexte).data,
            'en_conge_aujourd_hui': CongeSerializer(en_conge, many=True, context=contexte).data,
            'demandes_conge': CongeSerializer(demandes[:10], many=True, context=contexte).data,
            'nb_demandes_conge': demandes.count(),
            'creneaux_aujourd_hui': CreneauPlanning.objects.filter(date=aujourd_hui).count(),
            'paie': {
                'periode': periode,
                'fiches': fiches.count(),
                'validees': fiches.filter(statut=StatutFichePaie.VALIDEE).count(),
                'masse_salariale_nette': str(sum((f.net_a_payer for f in fiches), 0)),
            },
        })
