"""Relais de la table d'envoi (MessageSortant) vers les autres services.

1. enfiler_paiement_visite(quittance) : appelé DANS la transaction qui valide
   la quittance ; écrit le message « visite payée » (une seule fois par quittance).
2. Après la validation (transaction.on_commit), le message est envoyé tout de
   suite ; s'il échoue, il reste en attente.
3. relayer_en_attente() réessaie les messages en attente de l'établissement
   courant : à chaque affichage de la liste des quittances, et par la commande
   « python manage.py relayer_messages ».
Ainsi, une coupure entre la caisse et le suivi médical ne perd plus de paiement.
"""
import json
import logging
import os
import urllib.error
import urllib.request

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.integration import routes
from config.tenant_routing.transactions import atomic_etablissement, on_commit_etablissement

logger = logging.getLogger(__name__)

TYPE_PAIEMENT_VISITE = 'visite.paiement_confirme'
TYPE_PAIEMENT_ACTES = 'actes.paiement_confirme'
ESSAIS_MAX = int(os.getenv('RELAIS_ESSAIS_MAX', '50'))


def confirmation_par_le_serveur():
    """Drapeau de transition : 1 (défaut) = le serveur confirme la visite ; 0 = l'interface le fait."""
    return os.getenv('CONFIRMATION_PAIEMENT_SERVEUR', '1') == '1'


def _tenant_courant():
    from config.tenant_routing.context import get_current_tenant_context
    ctx = get_current_tenant_context()
    return (ctx.tenant_id or '') if ctx else ''


def enfiler_paiements(quittance):
    """Message à envoyer au suivi médical pour une quittance validée.

    - la quittance nomme ses actes : un message « actes payés » (visite, examens,
      médicaments) ; le laboratoire, la pharmacie et l'infirmier travaillent ensuite
      sur ce « reçu numérique » ;
    - sinon (écran ancien), le message « visite payée » si elle paie la consultation.
    """
    from apps.caisse.models import MessageSortant
    if not (confirmation_par_le_serveur() and quittance.est_validee):
        return None
    if quittance.prestations:
        message, _ = MessageSortant.objects.get_or_create(
            cle_idempotence=f'{TYPE_PAIEMENT_ACTES}:{quittance.id}',
            defaults=dict(type=TYPE_PAIEMENT_ACTES, tenant_id=_tenant_courant(),
                          charge={'quittance_id': str(quittance.id), 'numero': quittance.numero,
                                  'prestations': list(quittance.prestations)}),
        )
        on_commit_etablissement(lambda: envoyer(message.pk))
        return message
    return enfiler_paiement_visite(quittance)


def enfiler_paiement_visite(quittance):
    """Écrit le message si la quittance validée paie la consultation d'une visite. Renvoie le message ou None."""
    from apps.caisse.models import MessageSortant
    if not (confirmation_par_le_serveur() and quittance.est_validee
            and quittance.visite_id and quittance.couvre_consultation):
        return None
    message, _ = MessageSortant.objects.get_or_create(
        cle_idempotence=f'{TYPE_PAIEMENT_VISITE}:{quittance.id}',
        defaults=dict(type=TYPE_PAIEMENT_VISITE, tenant_id=_tenant_courant(),
                      charge={'visite_id': str(quittance.visite_id), 'quittance_id': str(quittance.id),
                              'numero': quittance.numero}),
    )
    on_commit_etablissement(lambda: envoyer(message.pk))
    return message


def _poster(url, corps, tenant_id):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json',
               'X-Internal-Service-Token': getattr(settings, 'TENANT_SERVICE_INTERNAL_TOKEN', '') or ''}
    if tenant_id:
        headers['X-Tenant-ID'] = tenant_id
    req = urllib.request.Request(url, data=json.dumps(corps).encode('utf-8'), method='POST', headers=headers)
    with urllib.request.urlopen(req, timeout=routes.DELAI_RELAIS) as rep:
        return rep.status


def envoyer(message_id):
    """Tente l'envoi d'un message ; renvoie True s'il est passé. N'élève jamais d'exception."""
    from apps.caisse.models import MessageSortant
    message = MessageSortant.objects.filter(pk=message_id, statut=MessageSortant.EN_ATTENTE).first()
    if message is None:
        return False
    if message.type == TYPE_PAIEMENT_VISITE:
        url = routes.url_medical_interne('paiement_confirme', visite_id=message.charge.get('visite_id'))
        corps = {'quittance_id': message.charge.get('quittance_id')}
    elif message.type == TYPE_PAIEMENT_ACTES:
        url = routes.url_medical_interne('actes_paiement_confirme')
        corps = {'quittance_id': message.charge.get('quittance_id'), 'prestations': message.charge.get('prestations')}
    else:
        logger.error('[Relais] type de message inconnu : %s', message.type)
        return False
    erreur, definitif = '', False
    try:
        _poster(url, corps, message.tenant_id)
    except urllib.error.HTTPError as exc:
        erreur = f'HTTP {exc.code}'
        # 400 / 404 : la demande ne passera jamais telle quelle ; 401/403 : jeton à corriger, on réessaie.
        definitif = exc.code in (400, 404)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        erreur = f'injoignable : {exc}'
    message.essais += 1
    if not erreur:
        message.statut, message.envoye_le, message.derniere_erreur = MessageSortant.ENVOYE, timezone.now(), ''
    else:
        message.derniere_erreur = erreur[:500]
        if definitif or message.essais >= ESSAIS_MAX:
            message.statut = MessageSortant.ABANDONNE
            logger.error('[Relais] message %s abandonné après %s essais : %s', message.cle_idempotence,
                         message.essais, erreur)
        else:
            logger.warning('[Relais] message %s non envoyé (essai %s) : %s', message.cle_idempotence,
                           message.essais, erreur)
    message.save(update_fields=['statut', 'essais', 'derniere_erreur', 'envoye_le'])
    return not erreur


def relayer_en_attente(limite=20):
    """Réessaie les messages en attente de l'établissement courant. Renvoie (envoyés, restants)."""
    from apps.caisse.models import MessageSortant
    ids = list(MessageSortant.objects.filter(statut=MessageSortant.EN_ATTENTE)
               .order_by('cree_le').values_list('pk', flat=True)[:limite])
    envoyes = sum(1 for pk in ids if envoyer(pk))
    restants = MessageSortant.objects.filter(statut=MessageSortant.EN_ATTENTE).count()
    return envoyes, restants
