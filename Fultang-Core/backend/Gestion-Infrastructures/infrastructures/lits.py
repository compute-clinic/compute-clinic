"""Règles des lits (RG-PI-03, HOS-3) : nombre de lits d'une salle, occupation et libération."""
from django.db import router, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import AccueilSalle, EtatLit, Lit, Salle, StatutSalle


def atomique():
    """Transaction sur la base de l'établissement courant (le routeur la choisit), pas sur « default »."""
    return transaction.atomic(using=router.db_for_write(Lit))


class LitIndisponible(Exception):
    def __init__(self, message, code='LIT_INDISPONIBLE'):
        super().__init__(message)
        self.message = message
        self.code = code


def recalculer_disponibilite(salle):
    """Chambre : disponibles = lits libres ; sans lit libre elle passe « Occupée », et revient ensuite.
    Salle à places ou sans accueil : rien d'automatique (son statut se règle à la main)."""
    if salle.type.accueil != AccueilSalle.LITS:
        salle.nb_places_disponibles = salle.capacite if salle.type.accueil == AccueilSalle.PLACES else None
        salle.save(update_fields=['nb_places_disponibles'])
        return
    libres = salle.lits.filter(etat=EtatLit.LIBRE).count()
    champs = ['nb_places_disponibles']
    salle.nb_places_disponibles = libres
    if salle.statut == StatutSalle.DISPONIBLE and libres == 0 and salle.lits.exists():
        salle.statut = StatutSalle.OCCUPEE
        champs.append('statut')
    elif salle.statut == StatutSalle.OCCUPEE and libres > 0:
        salle.statut = StatutSalle.DISPONIBLE
        champs.append('statut')
    salle.save(update_fields=champs)


def ajuster_nombre_de_lits(salle, nombre):
    """Crée les lits manquants ; retire les derniers lits libres en trop, jamais un lit occupé."""
    nombre = max(0, int(nombre or 0))
    existants = list(salle.lits.order_by('numero'))
    if len(existants) < nombre:
        deja = {lit.numero for lit in existants}
        numero, a_creer = 1, []
        while len(existants) + len(a_creer) < nombre:
            if numero not in deja:
                a_creer.append(Lit(salle=salle, numero=numero))
            numero += 1
        Lit.objects.bulk_create(a_creer)
    elif len(existants) > nombre:
        en_trop = existants[nombre:]
        occupes = [lit for lit in en_trop if lit.etat == EtatLit.OCCUPE]
        if occupes:
            raise ValidationError({'nb_lits': [
                f"Impossible de retirer le lit {occupes[0].numero} : il est occupé."]})
        Lit.objects.filter(pk__in=[lit.pk for lit in en_trop]).delete()
    recalculer_disponibilite(salle)


def occuper(salle_id, numero, hospitalisation_id, patient_id=''):
    """Occupe le lit pour ce séjour ; un séjour qui changeait de lit libère d'abord l'ancien."""
    with atomique():
        return _occuper(salle_id, numero, hospitalisation_id, patient_id)


def _occuper(salle_id, numero, hospitalisation_id, patient_id):
    lit = Lit.objects.select_for_update().select_related('salle').filter(salle_id=salle_id, numero=numero).first()
    if lit is None:
        raise LitIndisponible(f"La salle n'a pas de lit n° {numero}.", 'LIT_INCONNU')
    if lit.etat == EtatLit.OCCUPE and lit.hospitalisation_id == str(hospitalisation_id):
        return lit  # rejouer la même affectation ne change rien
    if lit.etat != EtatLit.LIBRE:
        raise LitIndisponible(f"Le lit {numero} n'est pas libre ({lit.get_etat_display().lower()}).", 'LIT_OCCUPE')
    if lit.salle.statut in (StatutSalle.HORS_SERVICE, StatutSalle.EN_MAINTENANCE, StatutSalle.RESERVEE):
        raise LitIndisponible(f"Cette salle n'accueille pas de patient ({lit.salle.get_statut_display().lower()}).",
                              'SALLE_FERMEE')
    liberer(hospitalisation_id, apres_nettoyage=True)
    lit.etat = EtatLit.OCCUPE
    lit.hospitalisation_id = str(hospitalisation_id)
    lit.patient_id = str(patient_id or '')
    lit.date_occupation = timezone.now()
    lit.save()
    recalculer_disponibilite(lit.salle)
    return lit


def liberer(hospitalisation_id, apres_nettoyage=True):
    """Libère le(s) lit(s) du séjour : en nettoyage par défaut, libre si apres_nettoyage est faux."""
    lits = list(Lit.objects.select_related('salle').filter(hospitalisation_id=str(hospitalisation_id),
                                                            etat=EtatLit.OCCUPE))
    for lit in lits:
        lit.etat = EtatLit.NETTOYAGE if apres_nettoyage else EtatLit.LIBRE
        lit.hospitalisation_id = ''
        lit.patient_id = ''
        lit.date_occupation = None
        lit.save()
        recalculer_disponibilite(lit.salle)
    return lits


def salles_avec_lit_occupe(queryset=None):
    qs = queryset if queryset is not None else Salle.objects.all()
    return qs.filter(lits__etat=EtatLit.OCCUPE).distinct()
