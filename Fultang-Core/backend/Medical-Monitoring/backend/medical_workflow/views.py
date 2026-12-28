from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend

from core.permissions import HasFunctionalServiceEnabled
from .models import (
    Consultation, Symptome, Diagnostic, MedicamentPrescrit,
    Examen, ResultatExamen,
    Hospitalisation, SoinAdministre, Visite,
    AnomaliePrescription, DelivranceMedicament, ConciliationMedicamenteuse,
    Prelevement, ValeurCritique,
    InterventionChirurgicale, MembreEquipeOperatoire,
)
from .serializers import (
    ConsultationSerializer, SymptomeSerializer, DiagnosticSerializer, 
    MedicamentPrescritSerializer, ExamenSerializer, ResultatExamenSerializer,
    HospitalisationSerializer, SoinAdministreSerializer, VisiteSerializer,
    AnomaliePrescriptionSerializer, DelivranceMedicamentSerializer,
    ConciliationMedicamenteuseSerializer, PrelevementSerializer, ValeurCritiqueSerializer,
    InterventionChirurgicaleSerializer, MembreEquipeOperatoireSerializer,
)
from .scope import (
    ROLE_PHARMACIEN,
    ROLES_SORTIE,
    appliquer_portee_service,
    est_isole_par_service,
    est_medecin,
    est_soignant,
    filtre_acces_soins,
    historique_patient,
    est_infirmier,
    request_roles,
    request_service_id,
    request_service_nom,
    uuid_ou_none,
    visites_accessibles,
)

# --- ViewSets pour les Visites et Consultations ---

# --- Paiement avant service (RG-CF-001 et entretiens de terrain) ---
# Reprise de nos corrections du 28/11, adaptées aux réglages de l'établissement.

def _visite_de(acte):
    try:
        return acte.consultation.visite
    except AttributeError:
        return None


def exiger_paiement_acte(acte, quoi):
    """402 tant que l'acte n'est pas payé à la caisse, sauf si l'urgence passe avant le paiement.

    Entretiens de terrain (CHU, HGY) : « Ce reçu est ensuite présenté au pharmacien,
    qui remet le médicament » ; « le même principe s'applique pour les examens ».
    """
    visite = _visite_de(acte)
    if acte.paiement_valide or (visite is not None and visite.urgence_passe_avant_paiement()):
        return None
    # Réglage « examens.paiement_differe » : l'examen peut être fait et payé plus tard (reste dû).
    if isinstance(acte, Examen) and visite is not None and visite.regle('examens.paiement_differe'):
        return None
    if visite is not None and not visite.paiement_requis and not visite.mode_urgence:
        return None  # visite ouverte « sans caisse » : rien n'est facturé
    return Response(
        {'error': f"{quoi} n'est pas encore payé : le patient doit d'abord passer à la caisse.",
         'code': 'PAIEMENT_REQUIS'},
        status=status.HTTP_402_PAYMENT_REQUIRED,
    )


def actes_impayes_visite(visite):
    """Ce qui reste dû sur une visite (RG-WP-005, fig. 3.15).

    - la consultation, si elle est facturée (urgence comprise : paiement différé) ;
    - les examens réalisés et les médicaments délivrés sans paiement (cas de l'urgence).
      Un examen non réalisé, un médicament non délivré ou apporté par la famille n'est pas dû.
    """
    from .models.choices import StatutExamen
    restes = []
    facturee = visite.paiement_requis or visite.mode_urgence
    if facturee and not visite.paiement_valide:
        restes.append('la consultation')
    for c in visite.consultations.all():
        for e in c.examens.filter(paiement_valide=False).exclude(statut=StatutExamen.EN_ATTENTE):
            restes.append(f"l'examen « {e.nom} »")
        for m in c.prescriptions.filter(paiement_valide=False, statut='DELIVREE', fourni_par_famille=False):
            restes.append(f"le médicament « {m.nom} »")
    if visite.carnet_montant and not visite.carnet_paye:
        restes.append('le carnet')
    # Un séjour commencé (lit confirmé) est dû, jusqu'à sa sortie comprise.
    from .models.choices import StatutHospitalisation
    if visite.hospitalisations.filter(paiement_valide=False, statut__in=[
            StatutHospitalisation.EN_COURS, StatutHospitalisation.EN_SORTIE, StatutHospitalisation.TERMINE]).exists():
        restes.append("l'hospitalisation")
    for s in visite.soins.filter(facture=True, paiement_valide=False):
        restes.append(f"le soin « {s.nom} »")
    return restes


class VisiteViewSet(viewsets.ModelViewSet):
    """
    Dossier de visite regroupant toutes les prestations.
    Permet d'ouvrir une consultation liée via /visites/{id}/consultations/

    `ouvrir_consultation` crée directement un `Consultation` (le même
    modèle que `ConsultationViewSet.create`, déjà gaté pour
    MEDECINE_GENERALE) — sans le contrôle équivalent, cette action
    contournait entièrement la désactivation de ce service. Seule cette
    action précise est gatée (via `get_permissions`) : le reste de ce
    ViewSet (liste/détail des visites) est partagé par plusieurs rôles
    (médecin ET infirmier, entre autres) et doit rester accessible
    indépendamment de MEDECINE_GENERALE.
    """
    queryset = Visite.objects.all()
    serializer_class = VisiteSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = [
        'patient', 'statut', 'paiement_valide', 'paiement_requis',
        'medecin_oriente_id', 'service_id', 'parametres_complets',
    ]
    ordering = ['-date_heure']

    def get_queryset(self):
        qs = visites_accessibles(self.request, super().get_queryset())
        if self.action != 'list' or not est_soignant(request_roles(self.request)):
            return qs
        patient_id = uuid_ou_none(self.request.query_params.get('patient'))
        if patient_id:
            return historique_patient(self.request, patient_id)
        if est_infirmier(request_roles(self.request)):
            return self._sans_paiement_expire(qs)
        return qs

    @staticmethod
    def _sans_paiement_expire(qs):
        """Un patient dont le paiement a expiré avant le triage retourne à la caisse : il
        quitte la salle d'attente de l'infirmier (TRI-1). Le délai est propre à chaque visite."""
        from .models.choices import StatutVisite
        a_trier = qs.filter(statut=StatutVisite.EN_COURS, parametres_complets=False, paiement_valide=True)
        return qs.exclude(pk__in=[v.pk for v in a_trier if v.etape_parcours == 'PAIEMENT_EXPIRE'])

    def perform_create(self, serializer):
        import uuid as uuid_lib
        extra = {}
        data = self.request.data
        sid, snom = data.get('service_id'), data.get('service_nom')
        if not sid and not snom:
            sid, snom = self._service_par_defaut(data.get('medecin_oriente_id'))
        if sid not in (None, ''):
            try:
                extra['service_id'] = int(sid)
            except (TypeError, ValueError):
                pass
        if snom:
            extra['service_nom'] = snom
        # Entretiens de terrain (CHU, HGY) : pas de prise en charge sans paiement
        # préalable, sauf urgence. Hors urgence, la visite passe par la caisse.
        if not serializer.validated_data.get('mode_urgence'):
            extra['paiement_requis'] = True
        # Copie des réglages de l'établissement : la visite gardera ces règles
        # jusqu'à sa clôture, même si l'établissement les change ensuite.
        from core.interne.parametres import en_vigueur
        reglages = en_vigueur(self.request)
        extra['reglages'] = reglages['valeurs']
        extra['reglages_version'] = reglages['version']
        extra['reglages_surcharges'] = reglages.get('surcharges') or {}
        medecin_id = data.get('medecin_oriente_id')
        if medecin_id not in (None, ''):
            try:
                extra['medecin_oriente_id'] = uuid_lib.UUID(str(medecin_id))
            except (TypeError, ValueError):
                pass
        self._appliquer_regles_du_parcours(serializer, extra)
        orientation = self._orientation_demandee(serializer)
        # Carnet vendu à l'inscription (réglage « patient.carnet ») : dû à la première visite.
        carnet = int(extra['reglages'].get('patient.carnet') or 0)
        patient = serializer.validated_data.get('patient')
        if carnet > 0 and patient is not None and not Visite.objects.filter(patient=patient).exists():
            extra['carnet_montant'] = carnet
        visite = serializer.save(**extra)
        if orientation is not None:
            self._honorer_orientation(visite, orientation)
        self._donner_ticket(visite)
        # Consultation payée encore valable (réglages « consultation.validite » et « .portee ») :
        # la visite ne repasse pas par la caisse.
        if visite.reprendre_consultation_valable() is not None:
            visite.save(update_fields=['paiement_valide', 'date_paiement', 'quittance_id',
                                       'consultation_reprise_de'])

    def _service_par_defaut(self, medecin_id):
        """Service d'une visite ouverte sans service : celui du médecin orienté, sinon celui du soignant
        qui l'ouvre. Jamais celui de l'accueil : aucun soignant n'y verrait le patient."""
        from .personnel_names import agent
        if est_soignant(request_roles(self.request)):
            return request_service_id(self.request), request_service_nom(self.request)
        fiche = (agent(medecin_id, self.request) if medecin_id else None) or {}
        return fiche.get('service'), fiche.get('service_nom')

    def _orientation_demandee(self, serializer):
        """Orientation vers un spécialiste que cette visite honore (« orientation_id »), vérifiée."""
        from rest_framework.exceptions import ValidationError
        from .models import OrientationSpecialiste
        ident = self.request.data.get('orientation_id')
        if not ident:
            return None
        orientation = OrientationSpecialiste.objects.select_related('consultation').filter(pk=ident).first()
        patient = serializer.validated_data.get('patient')
        if orientation is None or orientation.consultation.patient_id != getattr(patient, 'pk', None):
            raise ValidationError({'detail': "Orientation introuvable pour ce patient.", 'code': 'ORIENTATION_INCONNUE'})
        if orientation.visite_creee:
            raise ValidationError({'detail': "Cette orientation a déjà sa visite chez le spécialiste.",
                                   'code': 'ORIENTATION_DEJA_OUVERTE'})
        return orientation

    @staticmethod
    def _honorer_orientation(visite, orientation):
        """Relie la visite à l'orientation ; réglage « consultation.orientation_payante » : si
        l'orientation n'exige pas une nouvelle consultation, le paiement de la visite d'origine la couvre."""
        orientation.visite_creee = visite.pk
        orientation.save(update_fields=['visite_creee'])
        source = orientation.consultation.visite
        if (visite.regle('consultation.orientation_payante') is False and source is not None
                and source.paiement_valide and not visite.paiement_valide and not visite.mode_urgence):
            visite.paiement_valide = True
            visite.date_paiement = source.date_paiement
            visite.quittance_id = source.quittance_id
            visite.consultation_reprise_de = source.pk
            visite.save(update_fields=['paiement_valide', 'date_paiement', 'quittance_id', 'consultation_reprise_de'])

    @staticmethod
    def _donner_ticket(visite):
        """Réglage « accueil.ticket_file » : ticket numéroté du jour, pour passer à la caisse dans l'ordre.

        Rien en urgence ni pour une visite qui ne passe pas par la caisse. Deux accueils qui
        ouvrent une visite au même instant ne reçoivent jamais le même numéro (contrainte
        d'unicité, nouvel essai).
        """
        from django.db import IntegrityError, transaction
        from django.db.models import Max
        if not visite.regle('accueil.ticket_file') or visite.mode_urgence or not visite.paiement_requis:
            return
        jour = timezone.localdate()
        base = visite._state.db
        for _ in range(5):
            try:
                with transaction.atomic(using=base):
                    dernier = Visite.objects.using(base).filter(ticket_jour=jour).aggregate(n=Max('ticket_numero'))['n']
                    visite.ticket_jour, visite.ticket_numero = jour, (dernier or 0) + 1
                    visite.save(using=base, update_fields=['ticket_jour', 'ticket_numero'])
                return
            except IntegrityError:
                continue

    def _appliquer_regles_du_parcours(self, serializer, extra):
        """Réglages de l'établissement, du service et du médecin à l'ouverture (document de l'Axe 1).

        Refuse la visite si le médecin ne consulte pas ce jour-là ou ne reçoit que sur
        rendez-vous ; dispense des paramètres selon « parametres.regle ».
        """
        from rest_framework.exceptions import ValidationError
        from .personnel_names import agent
        from .regles_parcours import (
            jour_refuse, parametres_requis, rendez_vous_manquant, resoudre,
        )
        urgence = bool(serializer.validated_data.get('mode_urgence'))
        medecin_id = extra.get('medecin_oriente_id')
        valeurs = resoudre(extra['reglages'], extra['reglages_surcharges'],
                           service_id=extra.get('service_id'), praticien_id=medecin_id)
        fiche = agent(medecin_id, self.request) if medecin_id else None
        if medecin_id and not urgence:
            patient = serializer.validated_data.get('patient')
            message = (jour_refuse(valeurs, timezone.now(), fiche)
                       or rendez_vous_manquant(valeurs, getattr(patient, 'pk', None), medecin_id, fiche))
            if message:
                raise ValidationError({'detail': message, 'code': 'MEDECIN_INDISPONIBLE'})
        if not parametres_requis(valeurs, fiche, urgence=urgence):
            extra['parametres_dispenses'] = True
            extra['parametres_complets'] = True

    def _exiger_paiement(self, visite):
        """Bloque l'accès soins tant que la règle Visite.acces_soins_autorise() n'est pas satisfaite."""
        if visite.acces_soins_autorise():
            return None
        code = 'PAIEMENT_EXPIRE' if visite.paiement_valide else 'PAIEMENT_REQUIS'
        detail = (
            'Le délai de validité du paiement est expiré — le patient doit repasser à la caisse.'
            if visite.paiement_valide else
            'Le patient a été envoyé à la caisse : le paiement doit être enregistré avant cette action.'
        )
        return Response(
            {
                'error': detail,
                'code': code,
                'visite_id': str(visite.id),
                'paiement_expire_le': (
                    visite.paiement_expire_le.isoformat()
                    if visite.paiement_expire_le else None
                ),
            },
            status=status.HTTP_402_PAYMENT_REQUIRED,
        )

    # Décidés à l'ouverture ou par leur propre action (caisse, urgence, triage) : une simple
    # modification permettait de contourner le paiement.
    CHAMPS_PROTEGES = ('patient', 'paiement_requis', 'mode_urgence', 'urgence_grave',
                       'parametres_complets', 'infirmier_en_charge_id')

    def destroy(self, request, *args, **kwargs):
        """Une visite ne se supprime pas : elle porte le dossier du patient et ce qu'il doit."""
        return Response({'error': 'Une visite ne se supprime pas.', 'code': 'SUPPRESSION_INTERDITE'},
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def update(self, request, *args, **kwargs):
        """Modification d'une visite (PUT et PATCH). La clôture revient à l'accueil (CLO-2)."""
        from .models.choices import StatutVisite
        visite = self.get_object()
        proteges = [c for c in self.CHAMPS_PROTEGES if c in request.data]
        if proteges:
            return Response({'error': "Ces informations ne se modifient pas directement : " + ', '.join(proteges) + '.',
                             'code': 'CHAMP_PROTEGE'}, status=status.HTTP_400_BAD_REQUEST)
        new_statut = request.data.get('statut')
        if new_statut is not None and new_statut != visite.statut:
            if not ROLES_SORTIE & set(request_roles(request)):
                return Response({'error': "La sortie du patient est enregistrée par l'accueil.",
                                 'code': 'ROLE_NON_AUTORISE'}, status=status.HTTP_403_FORBIDDEN)
            if visite.statut != StatutVisite.EN_COURS:
                return Response({'error': 'Cette visite est déjà close : ouvrez-en une nouvelle.',
                                 'code': 'VISITE_CLOSE'}, status=status.HTTP_409_CONFLICT)
        if new_statut in (StatutVisite.TERMINE, StatutVisite.ANNULE) and visite.statut == StatutVisite.EN_COURS:
            # RG-WP-005 : ce qui reste dû est toujours annoncé ; la sortie n'est
            # refusée que si l'établissement l'exige (réglage « sortie.solde_exige »).
            restes = actes_impayes_visite(visite)
            if restes and visite.regle('sortie.solde_exige'):
                return Response(
                    {'error': ("La sortie ne peut pas être enregistrée : il reste à payer "
                               + ', '.join(restes) + ". Envoyez le patient à la caisse."),
                     'code': 'FRAIS_RESTANT_DUS', 'reste_du': restes},
                    status=status.HTTP_402_PAYMENT_REQUIRED,
                )
            reponse = super().update(request, *args, **kwargs)
            if restes and reponse.status_code == 200:
                reponse.data['reste_du'] = restes
            return reponse
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=['get'], url_path='reste-du')
    def reste_du(self, request, pk=None):
        """Ce qui reste à payer, à montrer AVANT d'enregistrer la sortie (CLO-2)."""
        visite = self.get_object()
        restes = actes_impayes_visite(visite)
        return Response({'reste_du': restes, 'sortie_bloquee': bool(restes and visite.regle('sortie.solde_exige'))})

    @action(detail=True, methods=['post'], url_path='terminer-soins')
    def terminer_soins(self, request, pk=None):
        """Le médecin a fini : la visite quitte sa salle d'attente et attend la sortie.

        La sortie elle-même est enregistrée par l'accueil (figure 3.9 du rapport du
        parcours patient), avec le reste dû affiché.
        """
        visite = self.get_object()
        visite.soins_termines = True
        visite.save(update_fields=['soins_termines'])
        return Response(VisiteSerializer(visite).data)

    ROLES_CONFIRMATION_PAIEMENT = ('Caissier', 'ComptableFinancier', 'Admin')

    @action(detail=True, methods=['post'], url_path='confirmer-paiement')
    def confirmer_paiement(self, request, pk=None):
        """Marque la visite payée — ancienne voie, appelée par l'écran de la caisse.

        Désormais la comptabilité financière confirme elle-même le paiement
        (route interne paiement-confirme). Cette voie reste pour la transition,
        mais seulement pour la caisse, et avec la quittance quand elle est fournie.
        """
        roles = request_roles(request)
        if not any(r in roles for r in self.ROLES_CONFIRMATION_PAIEMENT):
            return Response({'error': "Seule la caisse peut confirmer le paiement d'une visite.",
                             'code': 'ROLE_REFUSE'}, status=status.HTTP_403_FORBIDDEN)
        visite = self.get_object()
        quittance_id = str(request.data.get('quittance_id') or '').strip() or None
        if visite.renouveler_paiement_expire(quittance_id):
            return Response(VisiteSerializer(visite).data)
        if visite.paiement_valide:
            # Déjà payée : on complète seulement le lien vers la quittance s'il manque.
            if quittance_id and not visite.quittance_id:
                visite.quittance_id = quittance_id
                visite.save(update_fields=['quittance_id'])
            return Response(VisiteSerializer(visite).data)
        visite.paiement_valide = True
        visite.date_paiement = timezone.now()
        champs = ['paiement_valide', 'date_paiement']
        if quittance_id:
            visite.quittance_id = quittance_id
            champs.append('quittance_id')
        visite.save(update_fields=champs)
        return Response(VisiteSerializer(visite).data)

    @action(detail=True, methods=['post'], url_path='envoyer-caisse')
    def envoyer_caisse(self, request, pk=None):
        """Réception : le patient doit passer à la caisse (dossier masqué aux soins)."""
        visite = self.get_object()
        visite.paiement_requis = True
        visite.save(update_fields=['paiement_requis'])
        return Response(VisiteSerializer(visite).data)

    @action(detail=True, methods=['post'], url_path='passer-sans-caisse')
    def passer_sans_caisse(self, request, pk=None):
        """Réception : le patient passe sans caisse — réservé à l'urgence (entretiens de terrain)."""
        visite = self.get_object()
        if not visite.mode_urgence:
            return Response(
                {'error': "Hors urgence, le patient paie à la caisse avant d'être pris en charge.",
                 'code': 'CAISSE_OBLIGATOIRE'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        visite.paiement_requis = False
        visite.save(update_fields=['paiement_requis'])
        return Response(VisiteSerializer(visite).data)

    @action(detail=True, methods=['post'], url_path='prendre-en-charge')
    def prendre_en_charge(self, request, pk=None):
        """Verrouillage infirmier — CORR-A3-007. Selon le réglage, la caisse passe avant (fig. 3.15)."""
        import uuid as uuid_lib
        visite = self.get_object()
        if visite.caisse_avant_infirmier:
            blocked = self._exiger_paiement(visite)
            if blocked:
                return blocked
        user_id = request.META.get('HTTP_X_USER_ID') or request.headers.get('X-User-Id')
        if not user_id:
            return Response({'error': 'Identifiant infirmier requis.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            nurse_uuid = uuid_lib.UUID(str(user_id))
        except ValueError:
            nurse_uuid = uuid_lib.uuid5(uuid_lib.NAMESPACE_DNS, str(user_id))
        if visite.infirmier_en_charge_id and visite.infirmier_en_charge_id != nurse_uuid:
            return Response(
                {
                    'error': 'Ce patient est déjà pris en charge par un autre infirmier.',
                    'code': 'VISITE_VERROUILLEE',
                },
                status=status.HTTP_409_CONFLICT,
            )
        visite.infirmier_en_charge_id = nurse_uuid
        visite.save(update_fields=['infirmier_en_charge_id'])
        return Response(VisiteSerializer(visite).data)

    @action(detail=True, methods=['post'], url_path='confirmer-parametres')
    def confirmer_parametres(self, request, pk=None):
        """Marque le triage infirmier terminé — le patient passe ensuite chez le médecin du service."""
        visite = self.get_object()
        if visite.caisse_avant_infirmier:
            blocked = self._exiger_paiement(visite)
            if blocked:
                return blocked
        visite.parametres_complets = True
        nurse_uuid = request.META.get('HTTP_X_USER_ID') or request.headers.get('X-User-Id')
        update_fields = ['parametres_complets']
        if nurse_uuid and not visite.infirmier_en_charge_id:
            visite.infirmier_en_charge_id = nurse_uuid
            update_fields.append('infirmier_en_charge_id')
        visite.save(update_fields=update_fields)
        return Response(VisiteSerializer(visite).data)

    def get_permissions(self):
        permissions = super().get_permissions()
        if self.action == 'ouvrir_consultation':
            permissions = list(permissions) + [HasFunctionalServiceEnabled.for_service('MEDECINE_GENERALE')()]
        return permissions

    @action(detail=True, methods=['post'], url_path='consultations')
    def ouvrir_consultation(self, request, pk=None):
        """Ouvre une consultation liée à cette visite."""
        visite = self.get_object()
        blocked = self._exiger_paiement(visite)
        if blocked:
            return blocked
        data = request.data.copy()
        data['visite'] = visite.id
        data['patient'] = visite.patient.id
        
        user_id = request.META.get('HTTP_X_USER_ID') or request.headers.get('X-User-Id')
        if user_id:
            data['medecin_charge'] = user_id
        
        serializer = ConsultationSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            self._attribuer_au_medecin(visite)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def _attribuer_au_medecin(self, visite):
        """Une visite sans service ni médecin revient au médecin qui la reçoit : elle quitte la
        salle d'attente des autres."""
        if (visite.service_id is not None or visite.service_nom or visite.medecin_oriente_id
                or not est_medecin(request_roles(self.request))):
            return
        visite.medecin_oriente_id = uuid_ou_none(self.request.META.get('HTTP_X_USER_ID'))
        sid = request_service_id(self.request)
        if sid and sid.isdigit():
            visite.service_id = int(sid)
        visite.service_nom = request_service_nom(self.request) or ''
        visite.save(update_fields=['medecin_oriente_id', 'service_id', 'service_nom'])

    @action(detail=True, methods=['post'], url_path='hospitalisations')
    def hospitaliser(self, request, pk=None):
        """Lance une hospitalisation liée à cette visite."""
        from .models.choices import StatutHospitalisation
        visite = self.get_object()
        # Une seule hospitalisation active par visite (une seconde demande créait un doublon).
        if Hospitalisation.objects.filter(visite=visite).exclude(
            statut__in=[StatutHospitalisation.TERMINE, StatutHospitalisation.REFUSEE],
        ).exists():
            return Response(
                {'error': "Une hospitalisation est déjà demandée ou en cours pour cette visite.",
                 'code': 'HOSPITALISATION_EN_COURS'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        data = request.data.copy()
        data['visite'] = visite.id
        data['patient'] = visite.patient.id
        data.pop('room_id', None)
        if not data.get('service_id') and visite.service_id:
            data['service_id'] = visite.service_id
        if not data.get('service') and visite.service_nom:
            data['service'] = visite.service_nom

        user_id = request.META.get('HTTP_X_USER_ID')
        if user_id:
            data['doctor_id'] = user_id
        
        serializer = HospitalisationSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class ConsultationViewSet(viewsets.ModelViewSet):
    """
    Accès aux consultations (inclut les symptômes/diagnostics en lecture).

    Activation/désactivation de service réellement effective (MEDECINE_GENERALE)
    — même mécanisme générique que Pharmacie/Laboratoire, appliqué ici à
    titre d'exemple supplémentaire (architecture générique, voir
    core/permissions.py::HasFunctionalServiceEnabled) : cette phase ne
    requiert pas un test approfondi de ce service en particulier.
    """
    queryset = Consultation.objects.select_related('visite')
    serializer_class = ConsultationSerializer
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('MEDECINE_GENERALE')]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['visite', 'patient', 'medecin_charge']
    ordering = ['-date_heure']
    ordering_fields = ['date_heure']

    def get_queryset(self):
        from django.db.models import Q
        from .scope import request_user_id
        qs = super().get_queryset().prefetch_related(
            'examens', 'examens__resultat', 'examens__prelevements',
        )
        visites = appliquer_portee_service(Visite.objects.all(), self.request)
        if est_medecin(request_roles(self.request)):
            visites = filtre_acces_soins(visites)
        scope = Q(visite__in=visites)
        # Dossier d'un patient suivi : ses consultations dans les autres services aussi (DOS-A1).
        if self.action == 'list' and est_soignant(request_roles(self.request)):
            patient_id = uuid_ou_none(self.request.query_params.get('patient'))
            visite_id = uuid_ou_none(self.request.query_params.get('visite'))
            if visite_id and not patient_id:
                patient_id = Visite.objects.filter(pk=visite_id).values_list('patient_id', flat=True).first()
            if patient_id:
                scope |= Q(visite__in=historique_patient(self.request, patient_id))
        uid = request_user_id(self.request)
        if uid:
            scope |= Q(medecin_charge=str(uid))
        return qs.filter(scope).distinct()

    def perform_create(self, serializer):
        user_id = self.request.META.get('HTTP_X_USER_ID') or self.request.headers.get('X-User-Id')
        if user_id:
            serializer.save(medecin_charge=user_id)
        else:
            serializer.save()

    @action(detail=True, methods=['post'], url_path='symptomes')
    def enregistrer_symptome(self, request, pk=None):
        """Enregistre un symptôme pour cette consultation."""
        consultation = self.get_object()
        data = request.data.copy()
        data['consultation'] = consultation.id
        
        serializer = SymptomeSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='diagnostics')
    def enregistrer_diagnostic(self, request, pk=None):
        """Enregistre un diagnostic pour cette consultation."""
        consultation = self.get_object()
        data = request.data.copy()
        data['consultation'] = consultation.id
        
        serializer = DiagnosticSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='examens')
    def prescrire_examen(self, request, pk=None):
        """Prescrit un examen pour cette consultation."""
        from .personnel_names import nom_depuis_requete, nom_personnel
        consultation = self.get_object()
        data = request.data.copy()
        data['consultation'] = consultation.id
        user_id = request.META.get('HTTP_X_USER_ID') or request.headers.get('X-User-Id')
        if user_id and not consultation.medecin_charge:
            consultation.medecin_charge = user_id
            consultation.save(update_fields=['medecin_charge'])

        serializer = ExamenSerializer(data=data, context={'request': request})
        if serializer.is_valid():
            nom = nom_depuis_requete(request) or nom_personnel(consultation.medecin_charge, request)
            examen = serializer.save(medecin_prescripteur_nom=nom or '')
            return Response(ExamenSerializer(examen, context={'request': request}).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='prescriptions')
    def ajouter_prescription(self, request, pk=None):
        """Ajoute une prescription de médicament pour cette consultation."""
        consultation = self.get_object()
        data = request.data.copy()
        data['consultation'] = consultation.id
        
        serializer = MedicamentPrescritSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='orientations')
    def orienter_specialiste(self, request, pk=None):
        """Prescription d'orientation vers un spécialiste (CORR-A2-016)."""
        from .serializers import OrientationSpecialisteSerializer
        consultation = self.get_object()
        data = request.data.copy()
        data['consultation'] = consultation.id
        serializer = OrientationSpecialisteSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# --- ViewSets pour les Examens ---

from .models import Examen
from .models.choices import StatutExamen

class CreationParLaConsultationMixin:
    """Lecture et suivi ici ; la création passe par la consultation ou la visite, où se font
    les contrôles (accès, service activé, demande déjà en cours)."""

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed(request.method, detail=(
            "Cette demande se crée depuis la consultation ou la visite du patient."))


class ExamenViewSet(CreationParLaConsultationMixin, viewsets.ModelViewSet):
    """
    Gestion des examens et de leurs résultats.

    `resultat`, `prelevement`, `valider` et `signaler_critique` créent ou
    modifient directement les mêmes modèles que `PrelevementViewSet`/
    `ValeurCritiqueViewSet` (déjà gatés pour LABORATOIRE) — sans le
    contrôle équivalent ici, ces actions contournaient entièrement la
    désactivation de ce service. Seules ces actions sont gatées (via
    `get_permissions`) : le CRUD de base d'`Examen` (list/create/detail)
    reste accessible — utilisé par `ConsultationViewSet.prescrire_examen`
    (déjà gaté pour MEDECINE_GENERALE) côté médecin, une préoccupation
    distincte de LABORATOIRE.
    """
    queryset = Examen.objects.all()
    serializer_class = ExamenSerializer

    _LABORATOIRE_ACTIONS = {'resultat', 'prelevement', 'valider', 'signaler_critique'}

    def get_permissions(self):
        permissions = super().get_permissions()
        if self.action in self._LABORATOIRE_ACTIONS:
            permissions = list(permissions) + [HasFunctionalServiceEnabled.for_service('LABORATOIRE')()]
        return permissions

    def get_queryset(self):
        from django.db.models import Q
        queryset = super().get_queryset().select_related(
            'consultation', 'consultation__visite', 'consultation__patient',
        ).prefetch_related('resultat', 'prelevements')
        statut = self.request.query_params.get('statut')
        medecin = self.request.query_params.get('medecin')
        if statut:
            queryset = queryset.filter(statut=statut)
        if medecin:
            queryset = queryset.filter(consultation__medecin_charge=str(medecin))
        roles = request_roles(self.request)
        if est_isole_par_service(roles):
            from .scope import request_user_id
            visites = appliquer_portee_service(Visite.objects.all(), self.request)
            uid = request_user_id(self.request)
            scope = Q(consultation__visite__in=visites)
            if uid:
                scope |= Q(consultation__medecin_charge=str(uid))
            queryset = queryset.filter(scope)
        return queryset

    @action(detail=True, methods=['get', 'post'], url_path='resultat')
    def resultat(self, request, pk=None):
        """
        GET: Retourne le résultat technique de l'examen s'il existe.
        POST: Enregistre le résultat technique d'un examen et met à jour son statut.
        """
        from .serializers import ResultatExamenSerializer
        examen = self.get_object()
        
        if request.method == 'GET':
            try:
                resultat = examen.resultat
                serializer = ResultatExamenSerializer(resultat)
                return Response(serializer.data)
            except ResultatExamen.DoesNotExist:
                return Response(
                    {"detail": "Aucun résultat enregistré pour cet examen."}, 
                    status=status.HTTP_404_NOT_FOUND
                )
        
        bloque = exiger_paiement_acte(examen, "Cet examen")
        if bloque:
            return bloque
        data = request.data.copy()
        data['examen'] = examen.id
        if not data.get('doctor_id'):
            data['doctor_id'] = (
                request.META.get('HTTP_X_USER_ID')
                or request.headers.get('X-User-Id')
                or '00000000-0000-0000-0000-000000000001'
            )

        try:
            existing = examen.resultat
        except ResultatExamen.DoesNotExist:
            existing = None

        serializer = ResultatExamenSerializer(instance=existing, data=data, partial=bool(existing))
        if serializer.is_valid():
            serializer.save()
            examen.statut = StatutExamen.REALISE
            examen.save(update_fields=['statut'])
            return Response(
                serializer.data,
                status=status.HTTP_200_OK if existing else status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='prelevement')
    def prelevement(self, request, pk=None):
        from .serializers import PrelevementSerializer
        examen = self.get_object()
        bloque = exiger_paiement_acte(examen, "Cet examen")
        if bloque:
            return bloque
        data = request.data.copy()
        data['examen'] = examen.id
        serializer = PrelevementSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            examen.statut = StatutExamen.PRELEVE
            examen.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='valider')
    def valider(self, request, pk=None):
        examen = self.get_object()
        examen.statut = StatutExamen.VALIDE
        examen.save()
        return Response({"status": "Examen validé avec succès"}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='remettre-au-patient')
    def remettre_au_patient(self, request, pk=None):
        """Remise des résultats validés au patient, selon les réglages de l'établissement.

        Document de l'Axe 1 : « resultats.remise_hospitalise » (patient hospitalisé ou aux
        urgences : au médecin seulement, ou aussi au patient) et « resultats.remise_externe »
        (au laboratoire, au laboratoire sur présentation du reçu, ou chez le médecin).
        Les règles sont celles copiées dans la visite à son ouverture.
        """
        from .models.choices import StatutHospitalisation
        examen = self.get_object()
        roles = request_roles(request)
        est_medecin_appelant = est_medecin(roles)
        if not (est_medecin_appelant or 'Laborantin' in roles):
            return Response({'detail': "Seuls le laboratoire et le médecin remettent des résultats."},
                            status=status.HTTP_403_FORBIDDEN)
        if examen.statut != StatutExamen.VALIDE:
            return Response({'detail': "Les résultats doivent être validés avant d'être remis au patient."},
                            status=status.HTTP_400_BAD_REQUEST)
        visite = examen.consultation.visite if examen.consultation_id else None
        from core.interne.parametres import DEFAUTS
        regle = visite.regle if visite else DEFAUTS.get
        hospitalise = bool(visite) and (visite.mode_urgence or visite.hospitalisations.filter(statut__in=[
            StatutHospitalisation.EN_ATTENTE_LIT, StatutHospitalisation.EN_COURS, StatutHospitalisation.EN_SORTIE,
        ]).exists())
        if hospitalise:
            if regle('resultats.remise_hospitalise') == 'medecin_seulement':
                return Response({'detail': "Patient hospitalisé ou aux urgences : les résultats sont remis au "
                                           "médecin seulement.", 'code': 'RESULTATS_MEDECIN_SEULEMENT'},
                                status=status.HTTP_403_FORBIDDEN)
        else:
            mode = regle('resultats.remise_externe')
            if mode == 'medecin' and not est_medecin_appelant:
                return Response({'detail': "Dans cet établissement, les résultats sont remis par le médecin.",
                                 'code': 'RESULTATS_PAR_LE_MEDECIN'}, status=status.HTTP_403_FORBIDDEN)
            if mode == 'laboratoire_sur_recu' and not examen.paiement_valide:
                return Response({'detail': "Résultats remis sur présentation du reçu : cet examen n'est pas "
                                           "payé.", 'code': 'RECU_EXIGE'}, status=status.HTTP_402_PAYMENT_REQUIRED)
        if not examen.remis_au_patient_le:
            from .scope import request_user_id
            examen.remis_au_patient_le = timezone.now()
            examen.remis_par = str(request_user_id(request) or '')[:100]
            examen.save(update_fields=['remis_au_patient_le', 'remis_par'])
        return Response({'remis_au_patient_le': examen.remis_au_patient_le, 'remis_par': examen.remis_par})

    @action(detail=True, methods=['post'], url_path='signaler-critique')
    def signaler_critique(self, request, pk=None):
        from .serializers import ValeurCritiqueSerializer
        examen = self.get_object()
        if not hasattr(examen, 'resultat'):
            return Response({"detail": "Pas de résultat pour cet examen"}, status=status.HTTP_400_BAD_REQUEST)
        data = request.data.copy()
        data['resultat'] = examen.resultat.id
        data['laborantin_id'] = data.get('laborantin_id', '00000000-0000-0000-0000-000000000000') # fallback
        serializer = ValeurCritiqueSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)




# --- ViewSets pour les Examens ---



# --- ViewSets pour les Hospitalisations et Soins ---

class HospitalisationViewSet(CreationParLaConsultationMixin, viewsets.ModelViewSet):
    """Suivi complet des hospitalisations et des chambres."""
    queryset = Hospitalisation.objects.all()
    serializer_class = HospitalisationSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ['patient__nom', 'patient__prenom', 'patient__matricule']

    def get_queryset(self):
        """Filtres : statut (ex: EN_COURS), visite, patient, doctor_id. Isolé par service."""
        queryset = appliquer_portee_service(
            super().get_queryset(),
            self.request,
            service_id_field='service_id',
            service_nom_field='service',
        )
        params = self.request.query_params
        statut = params.get('statut')
        if statut:
            queryset = queryset.filter(statut=statut)
        for field in ('visite', 'patient', 'doctor_id', 'service_id'):
            value = params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        return queryset

    @staticmethod
    def _nurse_uuid(request):
        import uuid as uuid_lib
        user_id = request.META.get('HTTP_X_USER_ID') or request.headers.get('X-User-Id')
        if not user_id:
            return None
        try:
            return uuid_lib.UUID(str(user_id))
        except ValueError:
            return uuid_lib.uuid5(uuid_lib.NAMESPACE_DNS, str(user_id))

    @action(detail=True, methods=['post'], url_path='confirmer')
    def confirmer(self, request, pk=None):
        """
        L'infirmier confirme que le patient a bien été hospitalisé.
        La salle et le lit sont obligatoires : sans lit, le séjour reste en attente (HOS-A1).
        """
        from .models.choices import StatutHospitalisation
        hosp = self.get_object()
        if hosp.statut != StatutHospitalisation.EN_ATTENTE_LIT:
            return Response(
                {'error': 'Seule une demande en attente peut être confirmée.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return self._affecter_lit(request, hosp)

    def _affecter_lit(self, request, hosp):
        """Installe le patient dans un lit réel et libre ; confirme l'hospitalisation si elle était en attente."""
        from .models.choices import StatutHospitalisation
        room_id = str(request.data.get('room_id') or '').strip()
        numero_lit = str(request.data.get('numero_lit') or '').strip()
        if not room_id or not numero_lit:
            return Response({'error': 'Choisissez une salle et un lit.', 'code': 'LIT_REQUIS'},
                            status=status.HTTP_400_BAD_REQUEST)
        if numero_lit.isdecimal():
            numero_lit = str(int(numero_lit))  # « 01 » et « 1 » désignent le même lit
        refus = self._refus_lit_inexistant(request, room_id, numero_lit) \
            or self._refus_lit_occupe(hosp, room_id, numero_lit)
        if refus:
            return refus
        hosp.room_id = room_id
        hosp.numero_lit = numero_lit
        update_fields = ['room_id', 'numero_lit', 'statut']
        if hosp.statut == StatutHospitalisation.EN_ATTENTE_LIT:
            # Première affectation = confirmation par l'infirmier que le patient est bien hospitalisé.
            hosp.infirmier_validation_id = self._nurse_uuid(request)
            hosp.date_validation_infirmier = timezone.now()
            update_fields += ['infirmier_validation_id', 'date_validation_infirmier']
        hosp.statut = StatutHospitalisation.EN_COURS
        hosp.save(update_fields=update_fields)
        return Response(HospitalisationSerializer(hosp, context={'request': request}).data)

    @staticmethod
    def _refus_lit_inexistant(request, room_id, numero_lit):
        """La salle et le lit doivent exister dans le module Infrastructures (HOS-3)."""
        from core.interne import routes
        from core.interne.client import appeler
        inconnue = Response({'error': "Cette salle n'existe pas dans l'établissement.", 'code': 'SALLE_INCONNUE'},
                            status=status.HTTP_400_BAD_REQUEST)
        if not (room_id.isascii() and room_id.isdigit()):
            return inconnue
        rep = appeler(routes.INFRASTRUCTURES, routes.ROUTES_INFRASTRUCTURES['salle'].format(id=room_id),
                      request=request)
        if rep.statut == 404:
            return inconnue
        if not rep.ok or not isinstance(rep.donnees, dict):
            return Response({'error': "La liste des salles ne répond pas : réessayez dans un instant.",
                             'code': 'INFRASTRUCTURES_INJOIGNABLES'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        salle = rep.donnees
        if salle.get('statut') in ('EN_MAINTENANCE', 'HORS_SERVICE'):
            return Response({'error': "Cette salle n'est pas utilisable (maintenance ou hors service).",
                             'code': 'SALLE_INDISPONIBLE'}, status=status.HTTP_409_CONFLICT)
        nb_lits = salle.get('nb_lits')
        if nb_lits is None:
            nb_lits = salle.get('nb_places_total') or 0
        if not (numero_lit.isdecimal() and 1 <= int(numero_lit) <= nb_lits):
            return Response({'error': f"Ce lit n'existe pas : la salle a {nb_lits} lit(s).", 'code': 'LIT_INCONNU'},
                            status=status.HTTP_400_BAD_REQUEST)
        return None

    @staticmethod
    def _refus_lit_occupe(hosp, room_id, numero_lit):
        """Un lit n'accueille qu'un patient à la fois.

        Un patient en cours de sortie garde son lit jusqu'à la validation médicale de sa
        sortie ; il ne l'occupe plus ensuite, même s'il doit encore passer à la caisse.
        """
        from django.db.models import Q
        from .models.choices import StatutHospitalisation
        occupe = Hospitalisation.objects.filter(
            Q(statut__in=(StatutHospitalisation.EN_ATTENTE_LIT, StatutHospitalisation.EN_COURS))
            | Q(statut=StatutHospitalisation.EN_SORTIE, validation_medicale=False),
            room_id=room_id, numero_lit=numero_lit,
        ).exclude(pk=hosp.pk).exists()
        if not occupe:
            return None
        return Response({'error': 'Ce lit est déjà occupé par un autre patient. Choisissez un autre lit.',
                         'code': 'LIT_OCCUPE'}, status=status.HTTP_409_CONFLICT)

    def _enregistrer_pas_d_hospi(self, request, hosp):
        from .models.choices import StatutHospitalisation
        if hosp.statut != StatutHospitalisation.EN_ATTENTE_LIT:
            return Response(
                {'error': 'Seule une demande en attente peut être clôturée sans hospitalisation.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        motif = (request.data.get('motif_refus') or request.data.get('motif') or '').strip()
        if not motif:
            return Response(
                {'error': 'Indiquez le motif (refus du patient, patient parti, autre).'},
                status=400,
            )
        hosp.statut = StatutHospitalisation.REFUSEE
        hosp.motif_refus = motif
        hosp.infirmier_validation_id = self._nurse_uuid(request)
        hosp.date_validation_infirmier = timezone.now()
        hosp.save(update_fields=['statut', 'motif_refus', 'infirmier_validation_id', 'date_validation_infirmier'])
        return Response(HospitalisationSerializer(hosp, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='pas-d-hospi')
    def pas_d_hospi(self, request, pk=None):
        """Infirmier : le patient n'a pas été hospitalisé (refus patient / départ). Motif → médecin."""
        return self._enregistrer_pas_d_hospi(request, self.get_object())

    @action(detail=True, methods=['post'], url_path='refuser')
    def refuser(self, request, pk=None):
        """Alias conservé de pas-d-hospi."""
        return self._enregistrer_pas_d_hospi(request, self.get_object())

    def update(self, request, *args, **kwargs):
        """Le lit et l'état du séjour ne changent que par leurs actions, qui portent les contrôles."""
        if any(champ in request.data for champ in ('room_id', 'numero_lit', 'statut')):
            return Response(
                {
                    'error': 'Le lit et l\'état du séjour se changent par les actions dédiées '
                             '(assigner-chambre, demander-sortie…).',
                    'code': 'ASSIGNATION_CHAMBRE_DEDIEE',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='assigner-chambre')
    def assigner_chambre(self, request, pk=None):
        """Attribution salle + lit par l'infirmier(ère) (CORR-A2-009)."""
        from .models.choices import StatutHospitalisation
        hosp = self.get_object()
        if hosp.statut not in (StatutHospitalisation.EN_ATTENTE_LIT, StatutHospitalisation.EN_COURS):
            return Response(
                {'error': 'Cette hospitalisation ne peut plus recevoir de chambre.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return self._affecter_lit(request, hosp)

    @action(detail=True, methods=['post'], url_path='demander-sortie')
    def demander_sortie(self, request, pk=None):
        from .models.choices import StatutHospitalisation
        hosp = self.get_object()
        if hosp.statut != StatutHospitalisation.EN_COURS:
            return Response({'error': 'Seul un séjour en cours peut entrer en sortie.'}, status=400)
        hosp.statut = StatutHospitalisation.EN_SORTIE
        hosp.save(update_fields=['statut'])
        return Response(HospitalisationSerializer(hosp, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='valider-sortie-medicale')
    def valider_sortie_medicale(self, request, pk=None):
        """Validation médicale de sortie — CORR-A2-003 / A2-004."""
        from .models.choices import StatutHospitalisation, TypeSortie
        hosp = self.get_object()
        if hosp.statut != StatutHospitalisation.EN_SORTIE:
            return Response({'error': 'Demandez d\'abord la sortie du patient.'}, status=400)
        type_sortie = request.data.get('type_sortie', TypeSortie.AUTORISEE)
        notes = request.data.get('notes_sortie', '')
        if type_sortie in (TypeSortie.CONTRE_AVIS, TypeSortie.EVASION) and not str(notes).strip():
            return Response(
                {'error': 'Notes obligatoires pour une sortie contre avis ou une évasion.'},
                status=400,
            )
        hosp.validation_medicale = True
        hosp.date_validation_medicale = timezone.now()
        hosp.type_sortie = type_sortie
        hosp.notes_sortie = notes
        hosp.save(update_fields=[
            'validation_medicale', 'date_validation_medicale', 'type_sortie', 'notes_sortie',
        ])
        if hosp.validation_financiere:
            hosp.statut = StatutHospitalisation.TERMINE
            hosp.save(update_fields=['statut'])
        return Response(HospitalisationSerializer(hosp, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='valider-sortie-financiere')
    def valider_sortie_financiere(self, request, pk=None):
        """Validation financière de sortie — CORR-A2-003."""
        from .models.choices import StatutHospitalisation
        hosp = self.get_object()
        if hosp.statut != StatutHospitalisation.EN_SORTIE:
            return Response({'error': 'Le patient doit être en cours de sortie.'}, status=400)
        if not hosp.validation_medicale:
            return Response(
                {'error': 'La validation médicale de sortie est requise avant le règlement.'},
                status=400,
            )
        # Réglage « sortie.solde_exige » : la sortie financière attend le paiement du séjour.
        if not hosp.paiement_valide and hosp.visite is not None and hosp.visite.regle('sortie.solde_exige'):
            return Response({'error': "Le séjour n'est pas encore payé : encaissez l'hospitalisation avant de "
                                      "valider la sortie.", 'code': 'SEJOUR_IMPAYE'},
                            status=status.HTTP_402_PAYMENT_REQUIRED)
        hosp.validation_financiere = True
        hosp.date_validation_financiere = timezone.now()
        hosp.statut = StatutHospitalisation.TERMINE
        hosp.save(update_fields=[
            'validation_financiere', 'date_validation_financiere', 'statut',
        ])
        return Response(HospitalisationSerializer(hosp, context={'request': request}).data)


class MedicamentPrescritViewSet(CreationParLaConsultationMixin, viewsets.ModelViewSet):
    """
    Accès aux médicaments prescrits lors des consultations.

    `signaler_anomalie` et `delivrer` créent directement les mêmes
    modèles que `AnomaliePrescriptionViewSet`/`DelivranceMedicamentViewSet`
    (déjà gatés pour PHARMACIE) — sans le contrôle équivalent ici, ces
    actions contournaient entièrement la désactivation de ce service.
    Seules ces deux actions (réellement pharmacien) sont gatées (via
    `get_permissions`) : le CRUD de base (list/detail/statut) reste
    accessible — prescrit par le médecin (`ConsultationViewSet.prescrire_
    prescription`, déjà gaté MEDECINE_GENERALE) et consulté par plusieurs
    rôles.
    """
    queryset = MedicamentPrescrit.objects.all()
    serializer_class = MedicamentPrescritSerializer

    _PHARMACIE_ACTIONS = {'signaler_anomalie', 'delivrer'}

    def get_permissions(self):
        permissions = super().get_permissions()
        if self.action in self._PHARMACIE_ACTIONS:
            permissions = list(permissions) + [HasFunctionalServiceEnabled.for_service('PHARMACIE')()]
        return permissions

    def get_queryset(self):
        """Permet de filtrer par patient ou par statut. Isolé par service pour les soignants."""
        queryset = super().get_queryset()
        patient_id = self.request.query_params.get('patient')
        statut = self.request.query_params.get('statut')
        if patient_id:
            queryset = queryset.filter(consultation__patient_id=patient_id)
        if statut:
            queryset = queryset.filter(statut=statut)
        if est_isole_par_service(request_roles(self.request)):
            visites = appliquer_portee_service(Visite.objects.all(), self.request)
            queryset = queryset.filter(consultation__visite__in=visites)
        return queryset

    @action(detail=True, methods=['post'], url_path='anomalie')
    def signaler_anomalie(self, request, pk=None):
        from .serializers import AnomaliePrescriptionSerializer
        med = self.get_object()
        data = request.data.copy()
        data['medicament'] = med.id
        data['pharmacien_id'] = data.get('pharmacien_id', '00000000-0000-0000-0000-000000000000') # fallback
        serializer = AnomaliePrescriptionSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            med.statut = 'ANOMALIE'
            med.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='delivrer')
    def delivrer(self, request, pk=None):
        return delivrer_medicament(request, self.get_object())


def delivrer_medicament(request, med):
    """Seul chemin de délivrance : pharmacien, acte payé, stock sorti, puis délivrance enregistrée."""
    if ROLE_PHARMACIEN not in request_roles(request):
        return Response({'error': 'Seul le pharmacien délivre un médicament.', 'code': 'ROLE_NON_AUTORISE'},
                        status=status.HTTP_403_FORBIDDEN)
    bloque = exiger_paiement_acte(med, "Ce médicament")
    if bloque:
        return bloque
    if med.statut == 'DELIVREE':
        return Response({'error': 'Ce médicament a déjà été délivré.', 'code': 'DEJA_DELIVRE'},
                        status=status.HTTP_400_BAD_REQUEST)
    data = request.data.copy()
    data['medicament'] = med.id
    data['pharmacien_id'] = data.get('pharmacien_id', '00000000-0000-0000-0000-000000000000')  # fallback
    serializer = DelivranceMedicamentSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    quantite = _quantite_en_unites(serializer.validated_data['quantite_delivree'])
    if quantite is None:
        return Response({'error': 'Indiquez la quantité remise (un nombre entier, au moins 1).',
                         'code': 'QUANTITE_INVALIDE'}, status=status.HTTP_400_BAD_REQUEST)
    # Le stock de la pharmacie baisse AVANT que la délivrance soit enregistrée
    # (PHA-4, PHA-6, PHA-7) : c'est le serveur qui le fait, plus l'écran.
    refus, vendu = _vendre_en_pharmacie(request, med, quantite)
    if refus:
        return refus
    delivrance = serializer.save()
    med.statut = 'DELIVREE'
    med.fourni_par_famille = not vendu
    med.save(update_fields=['statut', 'fourni_par_famille'])
    return Response({
        **DelivranceMedicamentSerializer(delivrance).data,
        'circuit_financier': {
            'action': 'CREER_QUITTANCE_CAISSE',
            'patient_id': str(med.consultation.patient_id),
            'medicament': med.nom,
            'montant_fcfa': data.get('montant_fcfa'),
            'message': 'CORR-A3-008 : orientez le patient vers la caisse pour règlement pharmacie.',
        },
    }, status=status.HTTP_201_CREATED)


def _vendre_en_pharmacie(request, med, quantite):
    """Vente enregistrée en comptabilité matière : (réponse de refus ou None, sorti du stock ?).

    Selon le réglage « produits.fournis_par » : « famille » = la famille apporte le
    produit, rien ne sort du stock ; « les_deux » = un produit absent du catalogue
    est supposé apporté par la famille.
    """
    from core.interne import routes
    from core.interne.client import appeler
    visite = _visite_de(med)
    fournis_par = visite.regle('produits.fournis_par') if visite is not None else 'pharmacie'
    if fournis_par == 'famille':
        return None, False
    patient = ''
    try:
        patient = f"{med.consultation.patient.nom} {med.consultation.patient.prenom or ''}".strip()
    except Exception:
        pass
    rep = appeler(routes.COMPTA_MATIERE, routes.ROUTES_COMPTA_MATIERE['vente_pharmacie'], request=request,
                  methode='POST', donnees={
                      'reference': str(med.id), 'nom': med.nom, 'quantite': quantite,
                      'patient': patient, 'personnel_id': request.META.get('HTTP_X_USER_ID') or 'pharmacie',
                  })
    if rep.ok:
        return None, True
    if rep.statut == 404 and fournis_par == 'les_deux':
        return None, False
    if rep.statut == 404:
        return Response({'error': f"« {med.nom} » n'est pas au catalogue de la pharmacie : impossible de le délivrer.",
                         'code': 'ARTICLE_INCONNU'}, status=status.HTTP_409_CONFLICT), False
    if rep.statut == 409:
        return Response({'error': f"Stock insuffisant pour « {med.nom} » : la délivrance est refusée.",
                         'code': 'STOCK_INSUFFISANT'}, status=status.HTTP_409_CONFLICT), False
    return Response({'error': "Le stock de la pharmacie ne répond pas : réessayez dans un instant.",
                     'code': 'STOCK_INJOIGNABLE'}, status=status.HTTP_503_SERVICE_UNAVAILABLE), False


def _quantite_en_unites(valeur):
    """Quantité réellement remise (« 2 », « 2 boîtes ») ; None si elle est absente, nulle ou négative."""
    import re
    m = re.match(r'\s*(\d+)(?![.,]?\d)', str(valeur or ''))
    return int(m.group(1)) or None if m else None


class InterventionChirurgicaleViewSet(viewsets.ModelViewSet):
    """Interventions chirurgicales — CORR-A3-013/014/015."""
    queryset = InterventionChirurgicale.objects.all().prefetch_related('equipe')
    serializer_class = InterventionChirurgicaleSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['patient', 'statut', 'urgence']
    ordering = ['-date_creation']

    @action(detail=True, methods=['post'], url_path='enregistrer-acompte')
    def enregistrer_acompte(self, request, pk=None):
        """Enregistre l'acompte et calcule la dette restante (CORR-A3-014)."""
        intervention = self.get_object()
        montant_total = request.data.get('montant_total')
        acompte = request.data.get('acompte_montant')
        if montant_total is None or acompte is None:
            return Response(
                {'error': 'montant_total et acompte_montant requis.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            total = float(montant_total)
            verse = float(acompte)
        except (TypeError, ValueError):
            return Response({'error': 'Montants invalides.'}, status=status.HTTP_400_BAD_REQUEST)
        intervention.acompte_montant = verse
        intervention.dette_restante = max(total - verse, 0)
        if intervention.urgence and intervention.dette_restante > 0:
            intervention.notes = (intervention.notes or '') + '\n[URGENCE] Dette autorisée en attente de règlement.'
        intervention.save(update_fields=['acompte_montant', 'dette_restante', 'notes'])
        return Response(InterventionChirurgicaleSerializer(intervention).data)

    @action(detail=True, methods=['post'], url_path='equipe')
    def ajouter_equipe(self, request, pk=None):
        """Ajoute un membre à l'équipe opératoire (CORR-A3-015)."""
        intervention = self.get_object()
        data = request.data.copy()
        data['intervention'] = intervention.id
        serializer = MembreEquipeOperatoireSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# --- ViewSets pour la Pharmacie ---

class AnomaliePrescriptionViewSet(viewsets.ModelViewSet):
    """
    Activation/désactivation de service réellement effective (cycle de vie
    du tenant, Phase 2, §12-15) : bloqué si PHARMACIE est désactivé pour
    le tenant courant — jamais un simple masquage frontend.
    """
    queryset = AnomaliePrescription.objects.all()
    serializer_class = AnomaliePrescriptionSerializer
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('PHARMACIE')]

    def perform_create(self, serializer):
        # Mettre à jour le statut du médicament
        anomalie = serializer.save()
        med = anomalie.medicament
        med.statut = 'ANOMALIE'
        med.save()

class DelivranceMedicamentViewSet(viewsets.ModelViewSet):
    """Même contrôle que AnomaliePrescriptionViewSet (voir sa docstring).

    Une délivrance créée ici suit les mêmes contrôles que l'action « delivrer » (avant :
    ni paiement, ni stock). Une fois enregistrée, elle ne se modifie ni ne se supprime.
    """
    queryset = DelivranceMedicament.objects.all()
    serializer_class = DelivranceMedicamentSerializer
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('PHARMACIE')]
    http_method_names = ['get', 'post', 'head', 'options']

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return delivrer_medicament(request, serializer.validated_data['medicament'])

class ConciliationMedicamenteuseViewSet(viewsets.ModelViewSet):
    """Même contrôle que AnomaliePrescriptionViewSet (PHARMACIE) — n'avait aucun contrôle jusqu'ici."""
    queryset = ConciliationMedicamenteuse.objects.all()
    serializer_class = ConciliationMedicamenteuseSerializer
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('PHARMACIE')]

# --- ViewSets pour le Laboratoire ---

class PrelevementViewSet(viewsets.ModelViewSet):
    """Activation/désactivation de service réellement effective (LABORATOIRE) — voir AnomaliePrescriptionViewSet."""
    queryset = Prelevement.objects.all()
    serializer_class = PrelevementSerializer
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('LABORATOIRE')]

    def perform_create(self, serializer):
        prelevement = serializer.save()
        examen = prelevement.examen
        examen.statut = 'PRELEVE'
        examen.save()

class ValeurCritiqueViewSet(viewsets.ModelViewSet):
    """Même contrôle que PrelevementViewSet (LABORATOIRE)."""
    queryset = ValeurCritique.objects.all()
    serializer_class = ValeurCritiqueSerializer
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('LABORATOIRE')]


class OrientationSpecialisteViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Orientations vers un spécialiste prescrites par les médecins (lecture) : l'accueil
    organise celles qui n'ont pas encore de visite (`?a_organiser=1`) et ouvre la visite
    chez le spécialiste en passant `orientation_id` à la création de la visite.
    """
    from .serializers import OrientationSpecialisteSerializer as _S
    serializer_class = _S

    def get_queryset(self):
        from .models import OrientationSpecialiste
        qs = OrientationSpecialiste.objects.select_related('consultation', 'consultation__patient').order_by('-date_heure')
        if self.request.query_params.get('a_organiser') in ('1', 'true'):
            qs = qs.filter(visite_creee__isnull=True)
        patient = self.request.query_params.get('patient')
        if patient:
            qs = qs.filter(consultation__patient_id=patient)
        return qs
