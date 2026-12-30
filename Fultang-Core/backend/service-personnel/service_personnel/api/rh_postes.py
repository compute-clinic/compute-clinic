"""Changement de poste d'un agent et cohérence du chef de service (recette du 29/12).

Chaque poste est un modèle distinct (Medecin, Infirmiere…). Changer de poste (promotion, erreur de saisie)
recrée donc l'agent dans le modèle du nouveau poste avec le **même identifiant** : son mot de passe, ses
papiers, contrats, congés, créneaux, fiches de paie et primes (rangés par identifiant) le suivent.
"""
import contextvars

from django.db import router, transaction

from .models import (
    Caissier, ComptableFinancier, ComptableMatiere, Infirmiere, Laborantin, Medecin, MedecinGeneraliste,
    Pharmacien, Receptionniste, Service, Statut, normaliser_statut,
)

# Postes qu'un changement de poste peut viser ou quitter (les comptes de direction ont leur propre circuit).
POSTES_ORDINAIRES = {
    'medecin': Medecin, 'infirmier': Infirmiere, 'receptioniste': Receptionniste, 'caissier': Caissier,
    'comptable': ComptableFinancier, 'comptable_matiere': ComptableMatiere, 'laborantin': Laborantin,
    'pharmacien': Pharmacien,
}
CLASSES_ORDINAIRES = set(POSTES_ORDINAIRES.values()) | {MedecinGeneraliste}

# Champs propres à un poste : valeur demandée, sinon valeur par défaut documentée.
CHAMPS_DU_POSTE = {
    Medecin: {'specialite': 'Médecine Générale', 'numero_ordre': 'À compléter'},
    Infirmiere: {'grade': 'IDE'},
    Receptionniste: {'langues_parlees': ['FRANCAIS']},
    ComptableFinancier: {'niveau_accreditation': 'TECHNICIEN_ASSISTANT'},
    Laborantin: {'specialite_labo': 'HEMATOLOGIE'},
    Pharmacien: {'numero_licence': 'À compléter'},
}

CHAMPS_COMMUNS = ('id_personnel', 'tenant_id', 'nom', 'prenom', 'date_naissance', 'adresse', 'email', 'contact',
                  'matricule', 'date_embauche', 'statut', 'mot_de_passe', 'doit_changer_mot_de_passe', 'service')


# Pendant un changement de poste, l'agent est supprimé puis recréé : ce n'est pas un départ.
EN_CHANGEMENT_DE_POSTE = contextvars.ContextVar('en_changement_de_poste', default=False)


class PosteRefuse(Exception):
    pass


def changer_poste(agent, nouveau_poste, champs=None):
    """Renvoie (nouvel_agent, modele). Lève PosteRefuse avec la raison en français."""
    modele = POSTES_ORDINAIRES.get(nouveau_poste)
    if modele is None:
        raise PosteRefuse("Ce poste ne se donne pas par un changement de poste (comptes de direction : circuit de la direction).")
    if type(agent) not in CLASSES_ORDINAIRES:
        raise PosteRefuse("Un compte de direction ne change pas de poste par ce chemin.")
    if type(agent) is modele:
        raise PosteRefuse("L'agent occupe déjà ce poste.")
    champs = champs or {}
    valeurs = {nom: getattr(agent, nom) for nom in CHAMPS_COMMUNS}
    for nom, defaut in CHAMPS_DU_POSTE.get(modele, {}).items():
        valeurs[nom] = champs.get(nom) or getattr(agent, nom, None) or defaut
    jeton = EN_CHANGEMENT_DE_POSTE.set(True)
    try:
        with transaction.atomic(using=router.db_for_write(modele)):
            agent.delete()
            nouveau = modele.objects.create(**valeurs)
    finally:
        EN_CHANGEMENT_DE_POSTE.reset(jeton)
    retirer_chef_si_besoin(nouveau)
    return nouveau, modele


def retirer_chef_si_besoin(agent, using=None):
    """Un chef qui quitte son service, n'est plus actif ou disparaît cesse d'être chef (recette du 29/12, P6)."""
    gestion = Service.objects.using(using) if using else Service.objects
    services = gestion.filter(chef_service_id=agent.id_personnel)
    actif = normaliser_statut(getattr(agent, 'statut', '')) == Statut.ACTIF
    garder = agent.service_id if actif else None
    retires = services.exclude(id_service=garder) if garder else services
    noms = list(retires.values_list('nom_service', flat=True))
    if noms:
        retires.update(chef_service_id=None, chef_nomme_par_id=None, date_nomination_chef=None)
    return noms


def _apres_enregistrement(sender, instance, using=None, **kwargs):
    # Même base que l'agent enregistré (hors requête, aucun établissement n'est fixé).
    if not EN_CHANGEMENT_DE_POSTE.get():
        retirer_chef_si_besoin(instance, using=using)


def _apres_suppression(sender, instance, using=None, **kwargs):
    if not EN_CHANGEMENT_DE_POSTE.get():
        Service.objects.using(using).filter(chef_service_id=instance.id_personnel).update(
            chef_service_id=None, chef_nomme_par_id=None, date_nomination_chef=None)


def brancher_signaux():
    from django.db.models.signals import post_delete, post_save
    from .rh_views import MODELES_AGENTS
    for modele in MODELES_AGENTS:
        post_save.connect(_apres_enregistrement, sender=modele, dispatch_uid=f'chef-{modele.__name__}-save')
        post_delete.connect(_apres_suppression, sender=modele, dispatch_uid=f'chef-{modele.__name__}-delete')


def refus_de_suppression(personnel_id):
    """Raison de garder l'agent, ou None. Une paie validée est un historique : on change le statut à la place."""
    from .models import FichePaie, StatutFichePaie
    if FichePaie.objects.filter(personnel_id=personnel_id, statut=StatutFichePaie.VALIDEE).exists():
        return ("Cet agent a des fiches de paie validées : son dossier se garde. Passez-le au statut "
                "« Licencié » ou « Retraité » au lieu de le supprimer.")
    return None


def effacer_dossier_rh(personnel_id):
    """Contrats, congés, créneaux, primes et brouillons de paie d'un agent supprimé."""
    from .models import Conge, Contrat, CreneauPlanning, FichePaie, Prime
    for modele in (FichePaie, CreneauPlanning, Conge, Prime, Contrat):
        modele.objects.filter(personnel_id=personnel_id).delete()
