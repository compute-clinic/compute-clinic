"""
Isolation des dossiers médicaux par service hospitalier.

Un médecin ou un infirmier d'un service ne voit que les visites,
consultations, hospitalisations et patients rattachés à ce service.
La réception, la caisse, la direction, l'admin et les RH voient
l'ensemble de l'établissement (parcours transverse).
"""
from django.db.models import Q

ROLES_ISOLES_PAR_SERVICE = {
    'Medecin',
    'MedecinGeneraliste',
    'Infirmiere',
    'Infirmier',
}

ROLES_TRANSVERSES = {
    'Receptionniste',
    'ComptableFinancier',
    'ComptableMatiere',
    'Directeur',
    'Admin',
    'ResponsableRH',
    'PLATFORM_ADMIN',
    'Laborantin',
    'Pharmacien',
}

ROLES_SOINS = ROLES_ISOLES_PAR_SERVICE
ROLES_MEDECIN = {
    'Medecin',
    'MedecinGeneraliste',
}
ROLES_INFIRMIER = {
    'Infirmiere',
    'Infirmier',
}

ROLE_PHARMACIEN = 'Pharmacien'
# La sortie du patient est enregistrée par l'accueil (CLO-2), jamais par un soignant.
ROLES_SORTIE = {'Receptionniste', 'Admin'}


def request_roles(request):
    user = getattr(request, 'user', None)
    if user is not None and getattr(user, 'roles', None):
        return [str(r) for r in user.roles]
    raw = request.META.get('HTTP_X_USER_ROLES', '') or ''
    return [r.strip() for r in raw.split(',') if r.strip()]


def request_user_id(request):
    user = getattr(request, 'user', None)
    if user is not None and getattr(user, 'id', None):
        return str(user.id)
    return request.META.get('HTTP_X_USER_ID') or None


def request_service_id(request):
    user = getattr(request, 'user', None)
    sid = getattr(user, 'service_id', None) if user is not None else None
    if sid not in (None, '', 'None'):
        return str(sid)
    header = request.META.get('HTTP_X_USER_SERVICE_ID')
    if header not in (None, '', 'None'):
        return str(header)
    return None


def request_service_nom(request):
    user = getattr(request, 'user', None)
    nom = getattr(user, 'service_nom', None) if user is not None else None
    if nom:
        return str(nom)
    from core.interne.entetes import entete
    return entete(request, 'X-User-Service-Nom') or None


def _service_depuis_personnel(uid, request=None):
    """Service d'un soignant si absent du jeton (anciens jetons) : lu au personnel via le client interne."""
    if not uid:
        return None, None
    from .personnel_names import agent
    fiche = agent(uid, request)
    if not fiche:
        return None, None
    return fiche.get('service'), fiche.get('service_nom') or ''


def est_role_transverse(roles):
    return bool(set(roles) & ROLES_TRANSVERSES)


def est_isole_par_service(roles):
    return bool(set(roles) & ROLES_ISOLES_PAR_SERVICE) and not est_role_transverse(roles)


def est_soignant(roles):
    return bool(set(roles) & ROLES_SOINS) and not est_role_transverse(roles)


def est_medecin(roles):
    return bool(set(roles) & ROLES_MEDECIN) and not est_role_transverse(roles)


def est_infirmier(roles):
    return bool(set(roles) & ROLES_INFIRMIER) and not est_role_transverse(roles)


def filtre_acces_soins(qs, pour_infirmier=False):
    """Visites dont l'accès aux soins est ouvert, selon les réglages copiés dans chaque visite.

    Même règle que Visite.acces_soins_autorise() (hors délai d'expiration,
    vérifié à l'ouverture du dossier) :
    - passage sans caisse, ou paiement enregistré ;
    - urgence, selon « urgences.paiement » (soins d'abord / selon la gravité /
      paiement d'abord) ;
    - les visites closes restent visibles (historique du dossier).
    Pour l'infirmier, seules les visites où la caisse passe avant lui sont
    concernées (« parcours.ordre ») ; une visite sans copie de réglages suit
    l'ordre historique (infirmier d'abord).
    """
    from .models.choices import StatutVisite
    urgence_soins_d_abord = Q(mode_urgence=True) & (
        ~Q(reglages__has_key='urgences.paiement')
        | Q(**{'reglages__urgences.paiement': 'soins_d_abord'})
        | (Q(**{'reglages__urgences.paiement': 'selon_gravite'}) & Q(urgence_grave=True))
    )
    ouvert = (Q(paiement_requis=False) | Q(paiement_valide=True) | urgence_soins_d_abord
              | ~Q(statut=StatutVisite.EN_COURS))
    if pour_infirmier:
        infirmier_d_abord = (~Q(reglages__has_key='parcours.ordre')
                             | Q(**{'reglages__parcours.ordre': 'parametres_puis_paiement'}))
        return qs.filter(ouvert | infirmier_d_abord)
    return qs.filter(ouvert)


def _modele_a_le_champ(qs, name):
    return any(f.name == name for f in qs.model._meta.get_fields())


def appliquer_portee_service(qs, request, service_id_field='service_id', service_nom_field='service_nom'):
    """Restreint un queryset au service de l'utilisateur clinique."""
    roles = request_roles(request)
    if not est_isole_par_service(roles):
        return qs

    sid = request_service_id(request)
    nom = request_service_nom(request)
    uid = request_user_id(request)
    if est_isole_par_service(roles) and uid and sid in (None, '', 'None') and not nom:
        sid_pers, nom_pers = _service_depuis_personnel(uid, request)
        if sid_pers not in (None, ''):
            sid = str(sid_pers)
        if nom_pers:
            nom = str(nom_pers)
    clauses = Q()

    if sid and _modele_a_le_champ(qs, service_id_field):
        try:
            clauses |= Q(**{service_id_field: int(sid)})
        except (TypeError, ValueError):
            pass

    if nom and service_nom_field and _modele_a_le_champ(qs, service_nom_field):
        clauses |= Q(**{f'{service_nom_field}__iexact': nom})

    if uid:
        for field in ('medecin_oriente_id', 'infirmier_en_charge_id', 'doctor_id', 'medecin_charge'):
            if _modele_a_le_champ(qs, field):
                clauses |= Q(**{field: uid})

    # Infirmier : les visites sans service (orientation incomplète) restent
    # visibles pour le triage, sinon le patient disparaît de la salle d'attente.
    if est_infirmier(roles) and _modele_a_le_champ(qs, service_id_field):
        orphan = Q(**{f'{service_id_field}__isnull': True})
        if service_nom_field and _modele_a_le_champ(qs, service_nom_field):
            orphan &= Q(**{service_nom_field: ''}) | Q(**{f'{service_nom_field}__isnull': True})
        clauses |= orphan

    # Médecin : une visite OUVERTE sans service ni médecin orienté n'attendait personne. Tous
    # les médecins la voient, jusqu'à ce que l'un d'eux ouvre la consultation. Une visite
    # close n'est pas concernée : elle ouvrirait le dossier du patient à tous les médecins.
    if est_medecin(roles) and _modele_a_le_champ(qs, 'medecin_oriente_id'):
        from .models.choices import StatutVisite
        clauses |= Q(service_id__isnull=True, service_nom='', medecin_oriente_id__isnull=True,
                     statut=StatutVisite.EN_COURS)

    if not clauses:
        return qs.none()
    return qs.filter(clauses).distinct()


def visites_accessibles(request, qs=None):
    """Visites que l'utilisateur prend en charge : son service, et l'accès aux soins ouvert.

    Le médecin ne voit une visite qu'une fois l'accès aux soins ouvert ; l'infirmier
    aussi, si l'établissement fait passer la caisse avant lui.
    """
    if qs is None:
        from .models import Visite
        qs = Visite.objects.all()
    roles = request_roles(request)
    qs = appliquer_portee_service(qs, request)
    if est_medecin(roles) or est_infirmier(roles):
        qs = filtre_acces_soins(qs, pour_infirmier=est_infirmier(roles))
    return qs


def historique_patient(request, patient_id):
    """Toutes les visites d'un patient suivi par ce soignant, tous services confondus (RG-PP-10).

    Le dossier est complet pour qui a déjà une visite de ce patient dans son service ;
    il reste fermé (aucune visite) aux autres. Lecture seule : agir sur une visite
    demande toujours d'en avoir la charge.
    """
    from .models import Visite
    visites = Visite.objects.filter(patient_id=patient_id)
    if not visites_accessibles(request, visites).exists():
        return visites.none()
    roles = request_roles(request)
    if est_soignant(roles):
        visites = filtre_acces_soins(visites, pour_infirmier=est_infirmier(roles))
    return visites


def uuid_ou_none(valeur):
    import uuid
    try:
        return uuid.UUID(str(valeur))
    except ValueError:
        return None
