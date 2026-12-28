"""Routes internes du suivi médical, appelées par les autres services (jamais par l'interface)."""
import uuid

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsInternalService
from core.tenant_routing.context import set_tenant_context

from .models import Visite


class PaiementVisiteConfirmeView(APIView):
    """
    POST /api/medical-monitoring/internal/visites/<id>/paiement-confirme/
    Corps : {"quittance_id": "..."} ; en-tête X-Tenant-ID obligatoire.

    Appelée par la comptabilité financière (table d'envoi) quand une
    quittance couvrant la consultation de cette visite est validée.
    Idempotente : la même quittance confirmée deux fois donne le même
    résultat ; une autre quittance ne remplace pas la première.
    """
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request, visite_id):
        tenant_id = request.headers.get('X-Tenant-ID')
        quittance_id = str(request.data.get('quittance_id') or '').strip()
        if not tenant_id or not quittance_id:
            return Response({'detail': "L'en-tête X-Tenant-ID et le champ quittance_id sont requis."},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            uuid.UUID(str(visite_id))
        except ValueError:
            return Response({'detail': 'Identifiant de visite invalide.'}, status=status.HTTP_400_BAD_REQUEST)
        set_tenant_context(tenant_id)
        visite = Visite.objects.filter(pk=visite_id).first()
        if visite is None:
            return Response({'detail': 'Visite introuvable.'}, status=status.HTTP_404_NOT_FOUND)
        if visite.paiement_valide:
            if not visite.quittance_id:
                visite.quittance_id = quittance_id
                visite.save(update_fields=['quittance_id'])
            return Response({'visite_id': str(visite.id), 'quittance_id': visite.quittance_id,
                             'deja_confirme': True})
        visite.paiement_valide = True
        visite.date_paiement = timezone.now()
        visite.quittance_id = quittance_id
        visite.save(update_fields=['paiement_valide', 'date_paiement', 'quittance_id'])
        return Response({'visite_id': str(visite.id), 'quittance_id': quittance_id, 'deja_confirme': False})


class ActesPaiementConfirmeView(APIView):
    """
    POST /api/medical-monitoring/internal/actes/paiement-confirme/
    Corps : {"quittance_id": "...", "prestations": ["visite-<id>", "examen-<id>", "medicament-<id>"]}
    En-tête X-Tenant-ID obligatoire.

    Appelée par la comptabilité financière (table d'envoi) quand une quittance
    validée nomme les actes qu'elle paie. Le laboratoire, la pharmacie et
    l'infirmier travaillent ensuite sur ce « reçu numérique ».
    Idempotente : un acte déjà payé garde sa première quittance.
    """
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        from .models import Examen, MedicamentPrescrit
        tenant_id = request.headers.get('X-Tenant-ID')
        quittance_id = str(request.data.get('quittance_id') or '').strip()
        prestations = request.data.get('prestations') or []
        if not tenant_id or not quittance_id or not isinstance(prestations, list):
            return Response({'detail': "X-Tenant-ID, quittance_id et la liste prestations sont requis."},
                            status=status.HTTP_400_BAD_REQUEST)
        set_tenant_context(tenant_id)
        from .models import SoinAdministre
        from .models import Hospitalisation
        modeles = {'visite': Visite, 'examen': Examen, 'medicament': MedicamentPrescrit, 'soin': SoinAdministre,
                   'hospitalisation': Hospitalisation}
        resultats = {}
        for ident in prestations:
            genre, _, pk = str(ident).partition('-')
            if genre == 'carnet':
                resultats[ident] = self._carnet_paye(pk)
                continue
            modele = modeles.get(genre)
            if modele is None or not pk:
                resultats[ident] = 'ignore'
                continue
            try:
                uuid.UUID(pk)
            except ValueError:
                resultats[ident] = 'identifiant_invalide'
                continue
            acte = modele.objects.filter(pk=pk).first()
            if acte is None:
                resultats[ident] = 'introuvable'
                continue
            if genre == 'visite' and acte.renouveler_paiement_expire(quittance_id):
                resultats[ident] = 'renouvele'
                continue
            if acte.paiement_valide:
                if not acte.quittance_id:
                    acte.quittance_id = quittance_id
                    acte.save(update_fields=['quittance_id'])
                resultats[ident] = 'deja_paye'
                continue
            acte.paiement_valide = True
            acte.date_paiement = timezone.now()
            acte.quittance_id = quittance_id
            acte.save(update_fields=['paiement_valide', 'date_paiement', 'quittance_id'])
            resultats[ident] = 'paye'
            if genre == 'hospitalisation':
                self._sortie_financiere_si_prete(acte)
        return Response({'quittance_id': quittance_id, 'actes': resultats})

    @staticmethod
    def _sortie_financiere_si_prete(hosp):
        """Séjour payé alors que la sortie médicale est validée : la sortie financière est faite,
        le séjour se termine et le lit est libéré. Aucun écran ne l'appelait : le patient restait
        « en cours de sortie » pour toujours."""
        from .models.choices import StatutHospitalisation
        if hosp.statut != StatutHospitalisation.EN_SORTIE or not hosp.validation_medicale \
                or hosp.validation_financiere:
            return
        hosp.validation_financiere = True
        hosp.date_validation_financiere = timezone.now()
        hosp.statut = StatutHospitalisation.TERMINE
        hosp.save(update_fields=['validation_financiere', 'date_validation_financiere', 'statut'])

    @staticmethod
    def _carnet_paye(visite_id):
        """Carnet vendu à l'inscription (« carnet-<visite_id> ») : marqué payé sur la visite."""
        try:
            uuid.UUID(visite_id)
        except ValueError:
            return 'identifiant_invalide'
        visite = Visite.objects.filter(pk=visite_id).first()
        if visite is None or not visite.carnet_montant:
            return 'introuvable'
        if visite.carnet_paye:
            return 'deja_paye'
        visite.carnet_paye = True
        visite.save(update_fields=['carnet_paye'])
        return 'paye'
