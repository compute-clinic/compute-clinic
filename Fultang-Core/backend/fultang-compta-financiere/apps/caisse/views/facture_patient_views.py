"""API des factures patient : facturer, encaisser, avoir, historique (feuille de route, package 2)."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.caisse import facturation
from apps.caisse.models import FacturePatient
from apps.caisse.serializers.facture_patient import AvoirPatientSerializer, FacturePatientSerializer, recu
from apps.comptabilite.audit_helper import audit_action, get_creator_display_name
from config.permissions import HasFunctionalServiceEnabled, PeutCorrigerEncaissement, PeutEncaisser
from config.tenant_routing.transactions import atomic_etablissement


def refus(exc: DjangoValidationError) -> Response:
    return Response({'error': exc.messages[0], 'code': getattr(exc, 'code_metier', 'ECRITURE_REFUSEE')},
                    status=status.HTTP_400_BAD_REQUEST)


class FacturePatientViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    Une facture ne se modifie ni ne se supprime : elle se corrige par un avoir.

    POST /api/factures-patient/                  facturer (et encaisser, si « encaissement » est fourni)
    POST /api/factures-patient/{id}/encaisser/   règlement de tout le reste dû → reçu
    POST /api/factures-patient/{id}/avoir/       avoir total ou partiel (comptable)
    GET  /api/factures-patient/{id}/historique/  facture, règlements, avoirs et solde après chacun
    """
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('CAISSE'), PeutEncaisser]
    queryset = FacturePatient.objects.all()
    serializer_class = FacturePatientSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['statut', 'patient_id', 'exercice']
    search_fields = ['numero', 'patient_nom', 'motif']
    ordering_fields = ['date_creation', 'montant_total', 'solde']
    ordering = ['-date_creation', '-id']

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get('en_cours') in ('1', 'true'):
            qs = qs.filter(solde__gt=0)
        return qs

    def create(self, request, *args, **kwargs):
        donnees = request.data
        lignes = donnees.get('lignes')
        if not isinstance(lignes, list) or not all(isinstance(l, dict) for l in lignes):
            return Response({'error': "La liste des actes à facturer est attendue.", 'code': 'ACTE_REQUIS'}, status=400)
        from apps.caisse.serializers import QuittanceSerializer
        identifiants = [l.get('prestation') for l in lignes if l.get('prestation')]
        QuittanceSerializer().validate_prestations(identifiants)  # refuse un identifiant d'acte inconnu
        encaissement = donnees.get('encaissement')
        quittance = None
        # Lu avant la transaction : la caisse n'est pas verrouillée pendant l'appel au suivi médical.
        from apps.integration.medical_client import consultations_a_renouveler
        a_renouveler = consultations_a_renouveler(
            str(donnees.get('patient_id') or ''), identifiants, request.headers.get('Authorization'))
        try:
            # Une seule transaction : si l'encaissement est refusé, la facture n'est pas créée non plus.
            with atomic_etablissement():
                if isinstance(encaissement, dict):
                    # La caisse d'abord, comme toutes les opérations de caisse : pas d'interblocage.
                    facturation.caisse_pour_operation()
                facture = facturation.facturer(
                    patient_id=donnees.get('patient_id'), patient_nom=donnees.get('patient_nom') or '',
                    visite_id=donnees.get('visite_id') or '', motif=donnees.get('motif') or '', lignes=lignes,
                    par_nom=get_creator_display_name(request), renseignements=donnees,
                    a_renouveler=a_renouveler,
                )
                if isinstance(encaissement, dict):
                    quittance = self._encaisser(request, facture, encaissement)
        except DjangoValidationError as exc:
            return refus(exc)
        facture.refresh_from_db()
        audit_action(request, 'creation', 'facture_patient',
                     f'Facture {facture.numero} — {facture.montant_total} FCFA',
                     objet_id=facture.id, objet_reference=facture.numero,
                     donnees_apres={'montant': float(facture.montant_total)})
        if quittance:
            self._tracer_recu(request, quittance)
        return Response({
            'facture': FacturePatientSerializer(facture).data,
            'recu': recu(quittance) if quittance else None,
            **_mode_confirmation(),
        }, status=status.HTTP_201_CREATED)

    def _encaisser(self, request, facture, donnees):
        from apps.caisse.views import QuittanceViewSet
        from apps.comptabilite.models import CompteComptable

        if donnees.get('mode_paiement') == 'assurance':
            from apps.integration.reglages import en_vigueur
            if (en_vigueur() or {}).get('assurance.active') is False:
                raise facturation.OperationRefusee(
                    "Cet établissement ne pratique pas la prise en charge par une assurance : "
                    "choisissez un autre mode de paiement.", 'ASSURANCE_INACTIVE')
        compte_tiers = None
        if str(donnees.get('compte_tiers_id') or '').isdigit():
            compte_tiers = CompteComptable.objects.filter(
                pk=donnees['compte_tiers_id'], classe='4', actif=True).first()
        outils = QuittanceViewSet()
        assurance_id, caissier = donnees.get('assurance_id'), request.META.get('HTTP_X_USER_ID')
        return facturation.encaisser(
            facture, montant=donnees.get('montant'), mode_paiement=donnees.get('mode_paiement') or 'especes',
            payeur=donnees.get('payeur') or '',
            taux_couverture=donnees.get('taux_couverture'), compte_tiers=compte_tiers,
            assurance_id=int(assurance_id) if str(assurance_id or '').isdigit() else None,
            caissier_id=outils._resolve_caissier_id(request), caissier_uuid=str(caissier)[:36] if caissier else None,
            par_nom=get_creator_display_name(request),
            details=lambda q: outils._create_payment_details(q, donnees),
        )

    @staticmethod
    def _tracer_recu(request, quittance):
        audit_action(request, 'validation', 'quittance',
                     f'Reçu {quittance.numero_recu} — {quittance.montant} FCFA sur facture {quittance.facture.numero}',
                     objet_id=quittance.id, objet_reference=quittance.numero_recu,
                     donnees_apres={'montant': float(quittance.montant), 'facture': quittance.facture.numero})
        from apps.caisse.views import publier_quittance_validee
        publier_quittance_validee(quittance)

    @action(detail=True, methods=['post'], url_path='encaisser')
    def encaisser(self, request, pk=None):
        """Corps : montant, mode_paiement, payeur (+ détails du mode de paiement)."""
        facture = self.get_object()
        try:
            quittance = self._encaisser(request, facture, request.data)
        except DjangoValidationError as exc:
            return refus(exc)
        self._tracer_recu(request, quittance)
        facture.refresh_from_db()
        return Response({'facture': FacturePatientSerializer(facture).data, 'recu': recu(quittance),
                         **_mode_confirmation()}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='avoir', permission_classes=[
        IsAuthenticated, HasFunctionalServiceEnabled.for_service('CAISSE'), PeutCorrigerEncaissement])
    def avoir(self, request, pk=None):
        """Corps : motif, montant (absent : avoir total, la facture est annulée)."""
        try:
            avoir = facturation.creer_avoir(
                self.get_object(), montant=request.data.get('montant'), motif=request.data.get('motif'),
                par_nom=get_creator_display_name(request))
        except DjangoValidationError as exc:
            return refus(exc)
        audit_action(request, 'annulation', 'avoir',
                     f'Avoir {avoir.numero} de {avoir.montant} FCFA sur facture {avoir.facture.numero} — {avoir.motif}',
                     objet_id=avoir.id, objet_reference=avoir.numero,
                     donnees_apres={'montant': float(avoir.montant), 'motif': avoir.motif})
        return Response({'avoir': AvoirPatientSerializer(avoir).data,
                         'facture': FacturePatientSerializer(avoir.facture).data}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='historique')
    def historique(self, request, pk=None):
        """Facture, règlements, annulations et avoirs, du plus ancien au plus récent, avec le solde après chacun."""
        facture = self.get_object()
        faits = [(facture.date_creation, 0, {
            'type': 'facture', 'numero': facture.numero, 'libelle': facture.motif, 'effet': facture.montant_total,
            'par': facture.cree_par_nom})]
        for q in facture.reglements.filter(est_validee=True):
            faits.append((q.date_validation or q.date_creation, 1, {
                'type': 'reglement', 'id': q.id, 'numero': q.reference, 'libelle': q.get_mode_paiement_display(),
                'effet': -q.montant, 'est_annulee': q.est_annulee, 'par': q.valide_par_nom}))
            if q.est_annulee:
                faits.append((q.date_annulation, 2, {
                    'type': 'annulation', 'numero': q.reference, 'libelle': q.motif_annulation, 'effet': q.montant,
                    'par': q.annulee_par}))
        for a in facture.avoirs.all():
            faits.append((a.date_creation, 1, {
                'type': 'avoir', 'id': a.id, 'numero': a.numero, 'libelle': a.motif, 'effet': -a.montant,
                'par': a.cree_par_nom}))
        solde, lignes = 0, []
        for quand, _, fait in sorted(faits, key=lambda f: (f[0], f[1])):
            solde += fait['effet']
            lignes.append({**fait, 'date': quand.isoformat(), 'montant': str(abs(fait['effet'])),
                           'effet': str(fait['effet']), 'solde_apres': str(solde)})
        return Response({'facture': FacturePatientSerializer(facture).data, 'historique': lignes})


def _mode_confirmation():
    from apps.integration.relais import confirmation_par_le_serveur
    return {'confirmation_visite': 'serveur' if confirmation_par_le_serveur() else 'interface'}
