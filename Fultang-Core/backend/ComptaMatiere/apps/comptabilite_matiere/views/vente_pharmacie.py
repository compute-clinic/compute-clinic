"""Vente d'un médicament délivré par la pharmacie : appelée par le suivi médical, jamais par l'interface.

Avant, c'était l'écran du pharmacien qui créait la sortie de stock après la
délivrance : si la page se fermait entre les deux, le médicament partait sans
que le stock baisse (PHA-4, PHA-6, PHA-7). Le suivi médical appelle maintenant
cette route AVANT d'enregistrer la délivrance :
- le médicament est retrouvé dans le catalogue de la pharmacie (même règle
  que la caisse : nom normalisé) ;
- la sortie « VENTE » et sa ligne sont créées dans une seule transaction ; la
  ligne vérifie le stock et le fait baisser (LigneSortie.save) ;
- idempotente : la même délivrance (référence) ne fait baisser le stock qu'une fois.
"""
import re
import unicodedata

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comptabilite_matiere.models import LigneSortie, MaterielMedical, Sortie
from core.permissions import IsInternalService
from core.tenant_routing.context import set_tenant_context


def _normaliser(nom):
    t = unicodedata.normalize('NFKD', str(nom or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def trouver_article(nom):
    cible = _normaliser(nom)
    if not cible:
        return None
    meilleur = None
    for m in MaterielMedical.objects.all():
        n = _normaliser(m.nom_Materiel)
        if not n:
            continue
        if n == cible:
            return m
        if (cible in n or n in cible) and (meilleur is None or len(n) > len(_normaliser(meilleur.nom_Materiel))):
            meilleur = m
    return meilleur


def _alias():
    from core.tenant_routing.router import TenantDatabaseRouter
    return TenantDatabaseRouter()._resolve_alias()


class VentePharmacieView(APIView):
    """
    POST /api/compta_matiere/internal/ventes-pharmacie/
    Corps : {"reference": "<id de la prescription>", "nom": "Paracétamol 500mg", "quantite": 2,
             "patient": "Nom Prénom", "personnel_id": "<uuid>"} ; en-tête X-Tenant-ID obligatoire.
    Réponses : 201 vente enregistrée ; 200 déjà enregistrée ; 404 absent du catalogue ;
    409 stock insuffisant.
    """
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        tenant_id = request.headers.get('X-Tenant-ID')
        reference = str(request.data.get('reference') or '').strip()
        nom = request.data.get('nom')
        try:
            quantite = max(1, int(request.data.get('quantite') or 1))
        except (TypeError, ValueError):
            return Response({'detail': 'Quantité invalide.'}, status=status.HTTP_400_BAD_REQUEST)
        if not tenant_id or not reference or not nom:
            return Response({'detail': "X-Tenant-ID, reference et nom sont requis."},
                            status=status.HTTP_400_BAD_REQUEST)
        set_tenant_context(tenant_id)
        numero = f"VTE-{reference}"[:50]
        deja = Sortie.objects.filter(numero_sortie=numero).first()
        if deja:
            return Response({'numero_sortie': numero, 'deja_enregistree': True})
        article = trouver_article(nom)
        if article is None:
            return Response({'detail': f"« {nom} » n'est pas au catalogue de la pharmacie.",
                             'code': 'ARTICLE_INCONNU'}, status=status.HTTP_404_NOT_FOUND)
        maintenant = timezone.now()
        patient = str(request.data.get('patient') or '').strip()
        try:
            with transaction.atomic(using=_alias()):
                sortie = Sortie.objects.create(
                    numero_sortie=numero, date_sortie=maintenant, motif_sortie='VENTE',
                    idPersonnel=str(request.data.get('personnel_id') or 'pharmacie')[:36],
                    service_responsable='Pharmacie', heure_sortie=maintenant.time(),
                    observations=f"Délivrance sur ordonnance{' — ' + patient if patient else ''}",
                )
                LigneSortie.objects.create(
                    id_sortie=sortie, id_materiel=article, code_materiel=article.code_materiel,
                    nom_materiel=article.nom_Materiel, type_materiel='MEDICAL', quantite=quantite,
                    prix_unitaire=article.prix_vente_unitaire,
                )
        except ValueError as exc:  # stock insuffisant (LigneSortie.save)
            return Response({'detail': str(exc), 'code': 'STOCK_INSUFFISANT'}, status=status.HTTP_409_CONFLICT)
        article.refresh_from_db()
        return Response({'numero_sortie': numero, 'article': article.nom_Materiel,
                         'stock_restant': article.quantite_stock}, status=status.HTTP_201_CREATED)
