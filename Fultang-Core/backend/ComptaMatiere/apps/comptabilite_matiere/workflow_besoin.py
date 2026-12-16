"""Machine à états des besoins : un seul endroit décide si un besoin peut changer d'état (Sprint 2).

Avant, chaque écran écrivait le statut qu'il voulait avec un PATCH libre : n'importe
quel état pouvait passer à n'importe quel autre, même un besoin déjà traité. Un écran
qui se trompait de besoin (lien par « BES-<numéro> » dans la description de la demande
d'achat) pouvait ainsi rejeter un besoin sans rapport : c'étaient les « rejets
aléatoires » constatés chez le Directeur.

Circuit (flux A du rapport de conception) :

    NON_TRAITE --> EN_COURS --> APPROUVE --> TRAITE
         |             |            |
         +-------------+------------+--> REJETE

- NON_TRAITE : émis, en attente du Directeur ;
- EN_COURS   : en cours d'examen (facultatif) ;
- APPROUVE   : validé par le Directeur, transmis à la comptabilité financière ;
- TRAITE     : servi (livré ou sorti du stock) par le comptable matière ;
- REJETE     : refusé, avec son motif. TRAITE et REJETE sont définitifs.

Redemander l'état actuel ne change rien et n'est pas une erreur : l'écran du
Directeur renvoie « APPROUVE » sur un besoin déjà approuvé quand la demande d'achat
est approuvée.
"""
from django.conf import settings
from django.utils import timezone

from apps.comptabilite_matiere.models import Besoin, HistoriqueStatutBesoin
from core.tenant_routing.transactions import atomic_etablissement

S = Besoin.StatutChoices

TRANSITIONS = {
    S.NON_TRAITE: {S.EN_COURS, S.APPROUVE, S.REJETE},
    S.EN_COURS: {S.APPROUVE, S.REJETE},
    S.APPROUVE: {S.TRAITE, S.REJETE},
    S.TRAITE: set(),
    S.REJETE: set(),
}

# Rôles autorisés par état d'arrivée, appliqués seulement si BESOIN_CONTROLE_ROLES est actif.
ROLES_PAR_STATUT = {
    S.EN_COURS: {'directeur', 'compta_matiere', 'admin'},
    S.APPROUVE: {'directeur', 'admin'},
    S.REJETE: {'directeur', 'admin'},
    S.TRAITE: {'compta_matiere', 'admin'},
}


class TransitionRefusee(Exception):
    """Changement d'état interdit ; le message est destiné à l'écran."""


def transitions_possibles(besoin):
    return sorted(TRANSITIONS.get(besoin.statut, set()))


def changer_statut(besoin, nouveau, *, utilisateur=None, commentaire=''):
    """Fait passer le besoin à `nouveau` si le circuit l'autorise, et garde une trace.

    Retourne True si l'état a changé, False si le besoin y était déjà.
    Lève TransitionRefusee sinon.
    """
    nouveau = str(nouveau)
    if nouveau not in S.values:
        raise TransitionRefusee(f"Statut inconnu : {nouveau}.")

    with atomic_etablissement():
        # Ligne verrouillée et relue : deux décisions simultanées (approuver et rejeter)
        # ne peuvent pas passer toutes les deux.
        verrou = Besoin.objects.select_for_update().get(pk=besoin.pk)
        besoin.statut = verrou.statut
        besoin.date_traitement_directeur = verrou.date_traitement_directeur
        return _changer(besoin, nouveau, utilisateur, commentaire)


def _changer(besoin, nouveau, utilisateur, commentaire):
    ancien = besoin.statut
    if nouveau == ancien:
        return False

    if nouveau not in TRANSITIONS.get(ancien, set()):
        if not TRANSITIONS.get(ancien):
            raise TransitionRefusee(
                f"Le besoin {besoin.code_besoin or besoin.pk} est déjà « {besoin.get_statut_display()} » : "
                "il ne peut plus changer d'état."
            )
        raise TransitionRefusee(
            f"Un besoin « {besoin.get_statut_display()} » ne peut pas passer à « {S(nouveau).label} »."
        )

    if getattr(settings, 'BESOIN_CONTROLE_ROLES', False):
        roles = set(getattr(utilisateur, 'roles', None) or [])
        if not roles & ROLES_PAR_STATUT.get(nouveau, set()):
            raise TransitionRefusee(f"Votre rôle ne permet pas de passer un besoin à « {S(nouveau).label} ».")

    _enregistrer(besoin, ancien, nouveau, utilisateur, (commentaire or '').strip())
    return True


def _enregistrer(besoin, ancien, nouveau, utilisateur, commentaire):
    champs = ['statut']
    besoin.statut = nouveau
    if commentaire:
        besoin.commentaire_directeur = commentaire
        champs.append('commentaire_directeur')
    if nouveau in (S.APPROUVE, S.REJETE, S.TRAITE) and not besoin.date_traitement_directeur:
        besoin.date_traitement_directeur = timezone.now()
        champs.append('date_traitement_directeur')
    besoin.save(update_fields=champs)

    HistoriqueStatutBesoin.objects.create(
        id_besoin=besoin,
        ancien_statut=ancien,
        nouveau_statut=nouveau,
        id_personnel=str(getattr(utilisateur, 'id', '') or '')[:36],
        commentaire=commentaire,
    )
