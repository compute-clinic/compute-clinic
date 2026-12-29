"""Lien avec les lits réels des infrastructures (Sprint 2, HOS-3, RG-PP-09).

- affecter : le lit choisi est occupé dans les infrastructures AVANT d'enregistrer l'affectation ;
  un lit déjà pris (409), inconnu (404) ou des infrastructures muettes refusent l'affectation ;
- sortie ou séjour clos : le lit est libéré (il passe « en nettoyage ») ; un échec n'empêche jamais
  la sortie du patient, il est signalé dans la réponse.
"""
import logging

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response

from core.interne import routes
from core.interne.client import appeler

logger = logging.getLogger(__name__)


def actif():
    return bool(getattr(settings, 'LITS_INFRASTRUCTURES', False))


def occuper(request, hosp, room_id, numero_lit):
    """None si le lit est occupé pour ce séjour (ou si le lien est éteint), sinon la réponse de refus."""
    if not actif():
        return None
    if not numero_lit:
        return Response({'error': 'Choisissez le lit du patient.', 'code': 'LIT_REQUIS'},
                        status=status.HTTP_400_BAD_REQUEST)
    try:
        numero = int(str(numero_lit).strip())
        salle = int(str(room_id).strip())
    except ValueError:
        return Response({'error': 'Salle ou lit invalide.', 'code': 'LIT_INVALIDE'},
                        status=status.HTTP_400_BAD_REQUEST)
    reponse = appeler(routes.INFRASTRUCTURES, routes.ROUTES_INFRASTRUCTURES['occuper_lit'], request=request,
                      methode='POST', donnees={'salle': salle, 'numero': numero,
                                               'hospitalisation_id': str(hosp.pk),
                                               'patient_id': str(hosp.patient_id)})
    if reponse.ok:
        return None
    corps = reponse.donnees if isinstance(reponse.donnees, dict) else {}
    motif = corps.get('detail') or reponse.erreur
    if reponse.statut is None:
        return Response({'error': "Les infrastructures ne répondent pas : le lit n'a pas pu être réservé. "
                                  "Réessayez dans un instant.", 'code': 'INFRASTRUCTURES_INDISPONIBLES'},
                        status=status.HTTP_503_SERVICE_UNAVAILABLE)
    if reponse.statut == status.HTTP_409_CONFLICT:
        return Response({'error': f"{motif} Choisissez un autre lit.", 'code': corps.get('code', 'LIT_OCCUPE')},
                        status=status.HTTP_409_CONFLICT)
    if reponse.statut == status.HTTP_404_NOT_FOUND and corps.get('code') != 'LIT_INCONNU':
        # Établissement sans le module « Gestion des infrastructures » : seul le contrôle local s'applique.
        logger.info("Lits non synchronisés : module des infrastructures absent (%s).", motif)
        return None
    code_http = reponse.statut if reponse.statut in (400, 403, 404) else status.HTTP_502_BAD_GATEWAY
    return Response({'error': motif, 'code': corps.get('code', 'LIT_REFUSE')}, status=code_http)


def liberer(request, hosp):
    """Libère le lit du séjour ; renvoie un avertissement (texte) si les infrastructures n'ont pas confirmé."""
    if not actif():
        return ''
    reponse = appeler(routes.INFRASTRUCTURES, routes.ROUTES_INFRASTRUCTURES['liberer_lit'], request=request,
                      methode='POST', donnees={'hospitalisation_id': str(hosp.pk), 'apres_nettoyage': True})
    if reponse.ok or reponse.statut == status.HTTP_404_NOT_FOUND:
        return ''
    logger.warning("Lit du séjour %s non libéré : %s", hosp.pk, reponse.erreur)
    return ("Le lit n'a pas pu être libéré dans les infrastructures : signalez-le, "
            "il reste marqué occupé.")
