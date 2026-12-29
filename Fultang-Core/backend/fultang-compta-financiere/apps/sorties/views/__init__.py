"""ViewSets de l'app Sorties — 19 endpoints."""
from datetime import timedelta

from config.tenant_routing.transactions import atomic_etablissement, on_commit_etablissement
from django.utils import timezone
from django.db.models import Sum
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from config.permissions import (
    HasFunctionalServiceEnabled, PeutApprouverDecaissement, PeutCreerDecaissement, PeutDecaisser,
)

from apps.sorties.models import (
    CategorieSortie, Fournisseur,
    DemandeAchat, BonCommande, LigneBonCommande,
    Facture, LigneFacture, OrdrePaiement,
    PaiementSalaire, ChargeSociale,
)
from apps.sorties.serializers import (
    CategorieSortieSerializer, FournisseurSerializer,
    DemandeAchatSerializer, BonCommandeSerializer,
    FactureSerializer, OrdrePaiementSerializer,
    PaiementSalaireSerializer, ChargeSocialeSerializer,
)


class CategorieSortieViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = CategorieSortie.objects.all()
    serializer_class = CategorieSortieSerializer
    filter_backends = [SearchFilter]
    search_fields = ['code', 'libelle']


class FournisseurViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = Fournisseur.objects.all()
    serializer_class = FournisseurSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['actif']
    search_fields = ['raison_sociale', 'niu']
    ordering = ['raison_sociale']

    @action(detail=True, methods=['get'], url_path='historique')
    def historique(self, request, pk=None):
        fournisseur = self.get_object()
        bons = fournisseur.bons_commande.all()
        return Response({
            'fournisseur': fournisseur.raison_sociale,
            'nombre_commandes': bons.count(),
            'total_commandes': float(bons.aggregate(t=Sum('montant_total'))['t'] or 0),
        })


class DemandeAchatViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = DemandeAchat.objects.all()
    serializer_class = DemandeAchatSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['statut', 'priorite', 'est_banque_de_sang']
    search_fields = ['numero', 'description']
    ordering = ['-date_creation']

    @action(detail=False, methods=['get'], url_path='arbitrage')
    def arbitrage(self, request):
        """Plan d'arbitrage global : priorise et alloue l'enveloppe disponible
        entre toutes les demandes en concurrence (banque de sang prioritaire,
        déduction des engagements, réserve de trésorerie, équité par ancienneté)."""
        from apps.sorties.arbitrage import compute_arbitrage, DEFAULT_RESERVE_RATIO
        reserve_ratio = request.query_params.get('reserve_ratio', DEFAULT_RESERVE_RATIO)
        return Response(compute_arbitrage(reserve_ratio))

    @action(detail=True, methods=['patch'], url_path='evaluer')
    def evaluer(self, request, pk=None):
        """Évaluation budgétaire par le comptable."""
        da = self.get_object()
        if da.statut != 'soumise':
            return Response({'error': 'Seule une demande soumise peut être évaluée par le comptable.'}, status=400)
        avis = request.data.get('avis_comptable')
        if avis not in ['favorable', 'defavorable']:
            return Response({'error': "avis_comptable doit être 'favorable' ou 'defavorable'."}, status=400)
        da.avis_comptable = avis
        da.commentaire_budgetaire = request.data.get('commentaire_budgetaire', '')
        priorite = request.data.get('priorite')
        if priorite in dict(DemandeAchat.PRIORITE_CHOICES):
            da.priorite = priorite
        da.statut = 'evaluee'
        da.save()
        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'demande_achat',
            f'Évaluation comptable {da.numero} — avis {avis}'
            + (f' (priorité {da.priorite})' if priorite else ''),
            objet_id=da.id, objet_reference=da.numero,
            donnees_apres={
                'avis_comptable': avis,
                'priorite': da.priorite,
                'montant_estime': float(da.montant_estime or 0),
            },
        )
        return Response(DemandeAchatSerializer(da).data)

    @action(detail=True, methods=['patch'], url_path='approuver')
    def approuver(self, request, pk=None):
        """Approbation par le directeur — uniquement après évaluation comptable favorable."""
        da = self.get_object()
        if da.est_banque_de_sang:
            da.statut = 'approuvee'
            da.save()
            from apps.comptabilite.audit_helper import audit_action
            audit_action(
                request, 'validation', 'demande_achat',
                f'Approbation directeur (banque de sang) {da.numero}',
                objet_id=da.id, objet_reference=da.numero,
            )
            return Response(DemandeAchatSerializer(da).data)
        if da.statut != 'evaluee':
            return Response(
                {'error': 'Le comptable financier doit d\'abord évaluer cette demande.'},
                status=400,
            )
        if da.avis_comptable != 'favorable':
            return Response(
                {'error': "Avis comptable défavorable — le directeur ne peut pas approuver cette demande."},
                status=400,
            )
        da.statut = 'approuvee'
        da.save()
        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'demande_achat',
            f'Approbation directeur {da.numero}',
            objet_id=da.id, objet_reference=da.numero,
        )
        return Response(DemandeAchatSerializer(da).data)

    @action(detail=True, methods=['patch'], url_path='rejeter')
    def rejeter(self, request, pk=None):
        """Rejet par le directeur après évaluation comptable."""
        da = self.get_object()
        if da.statut != 'evaluee':
            return Response({'error': 'Le comptable financier doit d\'abord évaluer cette demande.'}, status=400)
        da.statut = 'rejetee'
        motif = request.data.get('commentaire_budgetaire')
        if motif:
            da.commentaire_budgetaire = f"{da.commentaire_budgetaire}\n[Directeur] {motif}".strip()
        da.save()
        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'annulation', 'demande_achat',
            f'Rejet directeur {da.numero}' + (f' — {motif}' if motif else ''),
            objet_id=da.id, objet_reference=da.numero,
        )
        return Response(DemandeAchatSerializer(da).data)


class BonCommandeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = BonCommande.objects.prefetch_related('lignes').select_related('fournisseur')
    serializer_class = BonCommandeSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['statut', 'fournisseur']
    search_fields = ['numero']
    ordering = ['-date_creation']

    @action(detail=True, methods=['patch'], url_path='valider')
    def valider(self, request, pk=None):
        bc = self.get_object()
        if bc.statut != 'brouillon':
            return Response({'error': 'Seul un bon en brouillon peut être validé.'}, status=400)
        bc.statut = 'valide_comptable'
        bc.save()
        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'bon_commande',
            f'Validation comptable bon de commande {bc.numero}',
            objet_id=bc.id, objet_reference=bc.numero,
        )
        return Response(BonCommandeSerializer(bc).data)

    @action(detail=True, methods=['patch'], url_path='approuver')
    def approuver(self, request, pk=None):
        """Approbation directeur après validation comptable."""
        bc = self.get_object()
        if bc.statut != 'valide_comptable':
            return Response({'error': 'Le bon doit être validé par le comptable avant approbation directeur.'}, status=400)
        bc.statut = 'approuve_directeur'
        bc.save()
        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'bon_commande',
            f'Approbation directeur bon de commande {bc.numero}',
            objet_id=bc.id, objet_reference=bc.numero,
        )
        return Response(BonCommandeSerializer(bc).data)


class FactureViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = Facture.objects.prefetch_related('lignes')
    serializer_class = FactureSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['est_payee']
    ordering = ['-date_reception']

    @action(detail=False, methods=['get'], url_path='impayees')
    def impayees(self, request):
        qs = self.get_queryset().filter(est_payee=False)
        return Response({
            'nombre': qs.count(),
            'total': float(qs.aggregate(t=Sum('montant_ttc'))['t'] or 0),
            'factures': FactureSerializer(qs, many=True).data,
        })

    @action(detail=True, methods=['patch'], url_path='comptabiliser')
    def comptabiliser(self, request, pk=None):
        """Comptabilise la facture fournisseur : constate la charge et la dette.
        Débit : compte de charge (classe 6) — TTC (TVA non récupérable)
        Crédit : compte fournisseur (401) — TTC
        C'est cette écriture qui crée la dette soldée ensuite par l'ordre de paiement.
        """
        from django.db import transaction as db_transaction
        from apps.comptabilite.models import (
            EcritureComptable, LigneEcriture, CompteComptable,
            Journal, ExerciceComptable,
        )
        from decimal import Decimal

        facture = self.get_object()
        if facture.est_comptabilisee:
            return Response({'error': 'Cette facture est déjà comptabilisée.'}, status=400)

        from django.core.exceptions import ValidationError as DjangoValidationError
        from apps.comptabilite import moteur, parametrage
        from apps.comptabilite.audit_helper import get_creator_display_name

        montant = Decimal(str(facture.montant_ttc))
        nom_fourn = facture.fournisseur.raison_sociale if facture.fournisseur else 'Fournisseur'

        try:
            # Compte de charge (classe 6) : choix du comptable, sinon le rôle
            # « achats » du paramétrage (feuille de route 1.5).
            compte_charge = None
            compte_charge_id = request.data.get('compte_charge_id')
            if compte_charge_id:
                compte_charge = CompteComptable.objects.filter(id=compte_charge_id, classe='6').first()
            if not compte_charge:
                compte_charge = parametrage.compte('achats')

            # Compte fournisseur : sous-compte 40x du fournisseur s'il existe,
            # sinon le rôle « fournisseurs » du paramétrage.
            compte_fournisseur = _compte_fournisseur(facture)

            with atomic_etablissement():
                ecriture = moteur.enregistrer_ecriture(
                    journal=parametrage.journal('achats'),
                    date_ecriture=timezone.localdate(),
                    libelle=f"Facture fournisseur {facture.numero_facture} — {nom_fourn}",
                    piece_justificative=facture.numero_facture,
                    created_by_nom=get_creator_display_name(request),
                    lignes=[
                        moteur.debit(compte_charge, montant, f"Achat {facture.numero_facture} — {nom_fourn}"),
                        moteur.credit(compte_fournisseur, montant,
                                      f"Dette fournisseur {facture.numero_facture} — {nom_fourn}"),
                    ],
                )
                facture.est_comptabilisee = True
                facture.save(update_fields=['est_comptabilisee'])
        except DjangoValidationError as exc:
            return Response({'error': exc.messages[0]}, status=400)

        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'facture',
            f'Comptabilisation facture {facture.numero_facture} — écriture {ecriture.reference}',
            objet_id=facture.id, objet_reference=facture.numero_facture,
            donnees_apres={'montant_ttc': float(montant), 'ecriture_id': ecriture.id},
        )

        return Response(FactureSerializer(facture).data)


def _compte_fournisseur(facture):
    """Le même compte à la facture (crédit) et au paiement (débit), sinon la dette ne se solde jamais."""
    from apps.comptabilite import parametrage

    compte = getattr(facture.fournisseur, 'compte_comptable', None)
    if compte and str(compte.numero_compte).startswith('40'):
        return compte
    return parametrage.compte('fournisseurs')


def _compte_debite(op):
    """Compte débité par un ordre de paiement."""
    from apps.comptabilite import parametrage

    # Payer une facture solde la dette : la charge est constatée par la facture, pas une deuxième fois ici.
    if op.facture_id:
        return _compte_fournisseur(op.facture)
    if op.categorie_id:
        return op.categorie.compte_comptable
    return parametrage.compte(parametrage.CHARGE_PAR_TYPE_SORTIE.get(op.type_sortie, 'charges_diverses'))


def _generer_ecriture_decaissement_op(op, created_by_nom=None):
    """Génère l'écriture de décaissement (Débit charge/401, Crédit trésorerie) pour un OP exécuté."""
    from apps.comptabilite.models import (
        EcritureComptable, LigneEcriture, CompteComptable,
        Journal, ExerciceComptable,
    )
    from decimal import Decimal

    if EcritureComptable.objects.filter(ordre_paiement_id=op.id).exists():
        if not op.est_comptabilise:
            op.est_comptabilise = True
            op.save(update_fields=['est_comptabilise'])
        return True, None

    from django.core.exceptions import ValidationError as DjangoValidationError
    from apps.caisse.facturation import date_comptable
    from apps.comptabilite import moteur, parametrage

    # Comptes lus dans le paramétrage de l'établissement (feuille de route 1.5).
    role_tres = parametrage.TRESORERIE_PAR_MODE_DECAISSEMENT.get(op.mode_paiement, 'banque')
    try:
        ecriture = moteur.enregistrer_ecriture(
            journal=parametrage.journal('achats'),
            # Un ordre exécuté en décembre et comptabilisé en janvier est une charge de décembre.
            date_ecriture=date_comptable(timezone.localdate(op.date_execution) if op.date_execution else None),
            libelle=f"Décaissement OP {op.numero} — {op.beneficiaire}",
            piece_justificative=op.piece_justificative or op.numero,
            ordre_paiement_id=op.id,
            created_by_nom=created_by_nom,
            lignes=[
                moteur.debit(_compte_debite(op), op.montant,
                             f"{op.motif or f'Charge {op.type_sortie}'} — {op.beneficiaire}"),
                moteur.credit(parametrage.compte(role_tres), op.montant,
                              f"Sortie trésorerie {op.mode_paiement} — {op.numero}"),
            ],
        )
    except DjangoValidationError as exc:
        return False, exc.messages[0]
    exercice = ecriture.exercice
    op.est_comptabilise = True
    op.save(update_fields=['est_comptabilise'])

    if exercice:
        from apps.comptabilite.flux_operationnels import maj_budget_consomme
        maj_budget_consomme(exercice, op.montant, categorie_sortie=op.categorie, type_sortie=op.type_sortie)

    return True, None


ESSAIS_SIGNATURE = 5
BLOCAGE_SIGNATURE = timedelta(minutes=15)


def _refus_signature(request, op):
    """Signature d'un décaissement par le mot de passe de l'agent. None si elle est bonne.

    Jamais 401 ni 403 : l'écran les prendrait pour une session expirée et renverrait la demande.
    """
    from apps.comptabilite.audit_helper import audit_action
    from apps.comptabilite.models import AuditLog
    from apps.integration import identite

    def refus(code, message, statut=400):
        return Response({'error': message, 'code': code}, status=statut)

    mot_de_passe = request.data.get('mot_de_passe')
    if not isinstance(mot_de_passe, str) or not mot_de_passe:
        return refus('MOT_DE_PASSE_REQUIS', 'Saisissez votre mot de passe pour signer le décaissement.')
    if not request.user.email:
        return refus('IDENTITE_INCONNUE', "Votre compte n'a pas d'adresse e-mail : le mot de passe ne peut pas être vérifié.")
    signataire = str(request.user.id)
    echecs = AuditLog.objects.filter(action='refus', module='ordre_paiement', donnees_apres__signataire=signataire,
                                     date_action__gte=timezone.now() - BLOCAGE_SIGNATURE).count()
    if echecs >= ESSAIS_SIGNATURE:
        return refus('TROP_D_ESSAIS', 'Trop de mots de passe incorrects : réessayez dans 15 minutes.', 429)
    try:
        correct = identite.mot_de_passe_correct(request.user, mot_de_passe)
    except identite.VerificationImpossible:
        return refus('VERIFICATION_IMPOSSIBLE',
                     "Le mot de passe n'a pas pu être vérifié : le décaissement n'est pas fait. Réessayez.", 503)
    if not correct:
        audit_action(request, 'refus', 'ordre_paiement', f'Mot de passe incorrect pour exécuter {op.numero}',
                     objet_id=op.id, objet_reference=op.numero, donnees_apres={'signataire': signataire})
        return refus('MOT_DE_PASSE_INCORRECT', "Mot de passe incorrect : le décaissement n'est pas fait.")
    return None


class OrdrePaiementViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = OrdrePaiement.objects.select_related('categorie__compte_comptable')
    serializer_class = OrdrePaiementSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['statut', 'type_sortie', 'mode_paiement']
    search_fields = ['numero', 'beneficiaire']
    ordering = ['-date_creation']

    def create(self, request, *args, **kwargs):
        facture_id = request.data.get('facture')
        if not facture_id:
            return self._creer_sans_facture(request)
        try:
            facture = Facture.objects.get(pk=facture_id)
        except Facture.DoesNotExist:
            return Response({'error': 'Facture introuvable.'}, status=status.HTTP_400_BAD_REQUEST)
        if facture.est_payee:
            return Response(
                {'error': 'Cette facture est déjà réglée.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().create(request, *args, **kwargs)

    # Payés par le module Personnel (feuille de route) : ni salaire ni cotisation par cette voie.
    NATURES_EXCLUES = ('salaire', 'charge_sociale')

    def _creer_sans_facture(self, request):
        """Décaissement sans facture fournisseur : nature, motif et pièce obligatoires, puis accord du directeur."""
        from apps.comptabilite.audit_helper import audit_action, get_creator_display_name

        self._exiger(PeutCreerDecaissement, request)
        donnees = {**dict(request.data.items()), 'type_sortie': 'charge', 'facture': None}
        for champ, libelle in (('beneficiaire', 'le bénéficiaire'), ('motif', 'le motif'),
                               ('piece_justificative', 'le numéro de la pièce justificative')):
            if not str(donnees.get(champ) or '').strip():
                return Response({'error': f'Indiquez {libelle}.'}, status=400)
        if not donnees.get('categorie'):
            return Response({'error': 'Choisissez la nature de la dépense, ou une facture fournisseur à payer.'}, status=400)
        serializer = self.get_serializer(data=donnees)
        serializer.is_valid(raise_exception=True)
        categorie = serializer.validated_data['categorie']
        compte = categorie.compte_comptable
        if categorie.type_categorie in self.NATURES_EXCLUES:
            return Response({'error': 'Les salaires et cotisations se paient avec le module Personnel.'}, status=400)
        if compte.classe not in ('2', '6') or not compte.actif:
            return Response({'error': f'La nature « {categorie.libelle} » utilise le compte {compte.numero_compte}, qui '
                                      "n'est pas un compte de charge ou d'investissement actif."}, status=400)
        # Préparé et validé par la même personne : il attend directement l'accord du directeur.
        op = serializer.save(statut='valide_comptable', cree_par_nom=(get_creator_display_name(request) or '')[:150])
        audit_action(request, 'creation', 'ordre_paiement',
                     f'Décaissement {op.numero} préparé — {op.motif} ({op.beneficiaire})',
                     objet_id=op.id, objet_reference=op.numero,
                     donnees_apres={'montant': float(op.montant), 'nature': categorie.libelle,
                                    'piece_justificative': op.piece_justificative})
        return Response(self.get_serializer(op).data, status=201)

    def _exiger(self, permission, request):
        if not permission().has_permission(request, self):
            self.permission_denied(request, message=permission.message)

    def _refuser_si_engage(self, op):
        """Le montant approuvé est celui qui est payé : après validation, l'ordre ne change plus."""
        from rest_framework.exceptions import ValidationError
        if op.statut != 'brouillon':
            raise ValidationError({'error': "Cet ordre de paiement est déjà validé : il ne se modifie plus."})

    def perform_update(self, serializer):
        self._refuser_si_engage(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._refuser_si_engage(instance)
        instance.delete()

    @action(detail=True, methods=['patch'], url_path='refuser')
    def refuser(self, request, pk=None):
        """Refus du directeur (corps : motif) : rien n'est payé, l'ordre reste visible."""
        from apps.comptabilite.audit_helper import audit_action, get_creator_display_name

        self._exiger(PeutApprouverDecaissement, request)
        op = self.get_object()
        if op.statut != 'valide_comptable':
            return Response({'error': "Seul un ordre en attente d'accord peut être refusé."}, status=400)
        motif = str(request.data.get('motif') or '').strip()
        if len(motif) < 5:
            return Response({'error': 'Indiquez le motif du refus (5 caractères au moins).'}, status=400)
        op.statut, op.motif_refus = 'refuse', motif[:300]
        op.decide_par_nom = (get_creator_display_name(request) or '')[:150]
        op.save()
        audit_action(request, 'refus', 'ordre_paiement', f'Refus du décaissement {op.numero} — {op.motif_refus}',
                     objet_id=op.id, objet_reference=op.numero)
        return Response(self.get_serializer(op).data)

    @action(detail=True, methods=['patch'], url_path='valider')
    def valider(self, request, pk=None):
        op = self.get_object()
        if op.statut != 'brouillon':
            return Response({'error': 'Seul un ordre en brouillon peut être validé.'}, status=400)
        op.statut = 'valide_comptable'
        op.save()
        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'ordre_paiement',
            f'Validation comptable ordre de paiement {op.numero}',
            objet_id=op.id, objet_reference=op.numero,
            donnees_apres={'montant': float(op.montant or 0), 'beneficiaire': op.beneficiaire},
        )
        return Response(OrdrePaiementSerializer(op).data)

    @action(detail=True, methods=['patch'], url_path='approuver')
    def approuver(self, request, pk=None):
        op = self.get_object()
        if op.statut != 'valide_comptable':
            return Response({'error': "L'ordre doit être validé par le comptable d'abord."}, status=400)
        if not op.facture_id:  # aucune facture ne justifie la dépense : l'accord d'une autre personne est exigé
            self._exiger(PeutApprouverDecaissement, request)
        from apps.comptabilite.audit_helper import audit_action, get_creator_display_name
        op.statut = 'approuve_directeur'
        op.decide_par_nom = (get_creator_display_name(request) or '')[:150]
        op.save()
        audit_action(
            request, 'validation', 'ordre_paiement',
            f'Approbation directeur ordre de paiement {op.numero}',
            objet_id=op.id, objet_reference=op.numero,
        )
        return Response(OrdrePaiementSerializer(op).data)

    @action(detail=True, methods=['patch'], url_path='executer', permission_classes=[
        IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE'), PeutDecaisser])
    def executer(self, request, pk=None):
        op = self.get_object()
        if op.statut != 'approuve_directeur':
            return Response({'error': "L'ordre doit être approuvé par le directeur d'abord."}, status=400)
        refus = _refus_signature(request, op)
        if refus is not None:
            return refus

        from django.core.exceptions import ValidationError as DjangoValidationError
        from django.db import transaction as db_transaction
        from apps.caisse import facturation
        from config.tenant_routing.transactions import alias_etablissement

        with atomic_etablissement():
            # Paiement en espèces : il sort de la caisse ouverte, qui doit contenir la somme (2.4).
            if op.mode_paiement == 'caisse':
                try:
                    op.caisse = facturation.caisse_pour_operation()
                    facturation.verifier_disponible(op.caisse, op.montant)
                except DjangoValidationError as exc:
                    return Response({'error': exc.messages[0], 'code': exc.code_metier}, status=400)
            op.statut = 'execute'
            op.date_execution = timezone.now()
            op.save()

            # Marquer la facture comme payée si liée
            if op.facture:
                op.facture.est_payee = True
                op.facture.save()

            from apps.comptabilite.audit_helper import get_creator_display_name
            ok, err = _generer_ecriture_decaissement_op(
                op, created_by_nom=get_creator_display_name(request)
            )
            if not ok:
                # Sans écriture, pas de paiement : avant, l'ordre restait « exécuté » malgré l'erreur.
                db_transaction.set_rollback(True, using=alias_etablissement())
                return Response({'error': err}, status=400)
            if op.caisse:
                facturation.actualiser_solde(op.caisse)

        from apps.comptabilite.audit_helper import audit_action
        from apps.messaging.events import OrdrePaiementExecuteEvent, build_event, TOPIC_ORDRE_PAIEMENT_EXECUTE
        from apps.messaging.kafka_producer import publish_event
        from config.tenant_routing.context import get_current_tenant_context

        audit_action(
            request, 'validation', 'ordre_paiement',
            f'Exécution ordre de paiement {op.numero}',
            objet_id=op.id, objet_reference=op.numero,
        )
        tenant_ctx = get_current_tenant_context()
        event = OrdrePaiementExecuteEvent(
            ordre_id=op.id,
            beneficiaire=op.beneficiaire or '',
            montant=str(op.montant),
            tenant_id=tenant_ctx.tenant_id if tenant_ctx else None,
        )
        publish_event(TOPIC_ORDRE_PAIEMENT_EXECUTE, build_event(event), key=str(op.id))

        return Response(OrdrePaiementSerializer(op).data)

    @action(detail=True, methods=['patch'], url_path='comptabiliser')
    def comptabiliser(self, request, pk=None):
        """Génère l'écriture de décaissement pour un OP déjà exécuté."""
        op = self.get_object()
        if op.statut != 'execute':
            return Response({'error': 'Seul un ordre exécuté peut être comptabilisé.'}, status=400)

        from django.db import transaction as db_transaction

        with atomic_etablissement():
            from apps.comptabilite.audit_helper import get_creator_display_name
            ok, err = _generer_ecriture_decaissement_op(
                op, created_by_nom=get_creator_display_name(request)
            )
            if not ok:
                return Response({'error': err}, status=400)

        from apps.comptabilite.audit_helper import audit_action
        audit_action(
            request, 'validation', 'ordre_paiement',
            f'Comptabilisation ordre de paiement {op.numero}',
            objet_id=op.id, objet_reference=op.numero,
        )
        return Response(OrdrePaiementSerializer(op).data)


class PaiementSalaireViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = PaiementSalaire.objects.prefetch_related('charges_sociales')
    serializer_class = PaiementSalaireSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['mois', 'annee', 'est_paye']
    search_fields = ['nom_personnel', 'matricule']
    ordering = ['-annee', '-mois']

    @action(detail=False, methods=['post'], url_path='generer')
    def generer(self, request):
        """Génère les bulletins de paie pour un mois/année donné."""
        mois = request.data.get('mois', timezone.now().month)
        annee = request.data.get('annee', timezone.now().year)
        personnels = request.data.get('personnels', [])
        created = []
        for p in personnels:
            sal, _ = PaiementSalaire.objects.get_or_create(
                mois=mois, annee=annee, personnel_id=p.get('personnel_id'),
                defaults={
                    'nom_personnel': p.get('nom_personnel', ''),
                    'matricule': p.get('matricule', ''),
                    'poste': p.get('poste', ''),
                    'salaire_brut': p.get('salaire_brut', 0),
                    'retenue_cnps': p.get('retenue_cnps', 0),
                    'retenue_impots': p.get('retenue_impots', 0),
                    'deduction_ecart_caisse': p.get('deduction_ecart_caisse', 0),
                }
            )
            created.append(sal)
        return Response({
            'mois': mois, 'annee': annee,
            'bulletins_crees': len(created),
            'salaires': PaiementSalaireSerializer(created, many=True).data,
        }, status=201)

    @action(detail=True, methods=['patch'], url_path='payer')
    def payer(self, request, pk=None):
        sal = self.get_object()
        if sal.est_paye:
            return Response({'error': 'Ce salaire est déjà payé.'}, status=400)
        sal.est_paye = True
        sal.date_paiement = timezone.now()
        sal.save()
        return Response(PaiementSalaireSerializer(sal).data)

    @action(detail=False, methods=['get'], url_path='masse-salariale')
    def masse_salariale(self, request):
        qs = self.get_queryset()
        annee = request.query_params.get('annee', timezone.now().year)
        qs = qs.filter(annee=annee)
        return Response({
            'annee': annee,
            'total_brut': float(qs.aggregate(t=Sum('salaire_brut'))['t'] or 0),
            'total_net': float(qs.aggregate(t=Sum('salaire_net'))['t'] or 0),
            'nombre_bulletins': qs.count(),
        })


class ChargeSocialeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasFunctionalServiceEnabled.for_service('COMPTA_FINANCIERE')]
    queryset = ChargeSociale.objects.all()
    serializer_class = ChargeSocialeSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['type_charge', 'paiement_salaire']
