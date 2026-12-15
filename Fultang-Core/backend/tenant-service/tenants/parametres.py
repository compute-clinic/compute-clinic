"""Lecture et modification des réglages métier d'un établissement (versions).

Une version contient tout : les valeurs de l'établissement et les surcharges par
service ou par praticien (section 5.1 du document de l'Axe 1). Une visite copie la
version en vigueur à son ouverture ; chaque changement, même d'une seule surcharge,
crée une nouvelle version, journalisée (section 5.5).
"""
import logging

from django.db import IntegrityError, transaction

from .models import ConfigurationParametres, Tenant
from .parametres_catalogue import (
    CATALOGUE, CATEGORIES, PRATICIEN, SERVICE, convertir_anciennes, valeurs_par_defaut, valider,
    verifier_coherence,
)

logger = logging.getLogger(__name__)

PORTEES = (SERVICE, PRATICIEN)


# ---------------------------------------------------------------- lecture

def _completer(valeurs):
    """Valeurs d'une version + défauts des réglages ajoutés au catalogue depuis."""
    complet = valeurs_par_defaut()
    complet.update({k: v for k, v in convertir_anciennes(valeurs).items() if k in CATALOGUE})
    garant = complet.get("garant.obligatoire")
    if isinstance(garant, bool):  # ancienne forme oui / non
        complet["garant.obligatoire"] = "toujours" if garant else "jamais"
    return complet


def _surcharges_propres(surcharges):
    """Surcharges limitées aux réglages du catalogue qui acceptent ce niveau."""
    propre = {}
    for portee in PORTEES:
        for cible, donnees in ((surcharges or {}).get(portee) or {}).items():
            valeurs = {k: v for k, v in (donnees.get("valeurs") or {}).items()
                       if k in CATALOGUE and portee in CATALOGUE[k]["niveaux"]}
            if valeurs:
                propre.setdefault(portee, {})[str(cible)] = {
                    "libelle": str(donnees.get("libelle") or cible)[:200], "valeurs": valeurs}
    return propre


def _forme(conf):
    if conf is None:
        return {"version": 0, "valeurs": valeurs_par_defaut(), "surcharges": {}}
    return {"version": conf.version, "valeurs": _completer(conf.valeurs),
            "surcharges": _surcharges_propres(conf.surcharges)}


def en_vigueur(tenant):
    """{'version': n, 'valeurs': {...}, 'surcharges': {...}} ; version 0 = défauts du catalogue."""
    return _forme(ConfigurationParametres.objects.filter(tenant=tenant).order_by("-version").first())


def version(tenant, numero):
    """Réglages d'une version précise (celle d'une visite), ou None si elle n'existe pas."""
    if int(numero) == 0:
        return _forme(None)
    conf = ConfigurationParametres.objects.filter(tenant=tenant, version=numero).first()
    return None if conf is None else _forme(conf)


def resoudre(config, service_id=None, praticien_id=None):
    """Valeurs applicables pour un service et un praticien : établissement < service < praticien."""
    valeurs = dict(config["valeurs"])
    for portee, cible in ((SERVICE, service_id), (PRATICIEN, praticien_id)):
        if cible not in (None, ""):
            valeurs.update(((config.get("surcharges") or {}).get(portee) or {}).get(str(cible), {}).get("valeurs", {}))
    return valeurs


# ---------------------------------------------------------------- modification

def _services_actifs(tenant):
    from .services import TenantFunctionalServiceService
    return {s["code"] for s in TenantFunctionalServiceService().list_for_tenant(tenant.id) if s["enabled"]}


def _reciproques(tenant, lies):
    """Établissements liés qui déclarent aussi le lien vers celui-ci."""
    retour = []
    for autre in Tenant.objects.filter(identifier__in=list(lies or [])).exclude(id=tenant.id):
        if tenant.identifier in (en_vigueur(autre)["valeurs"].get("cooperation.etablissements_lies") or []):
            retour.append(autre.identifier)
    return retour


def _valider_valeurs(changements, erreurs):
    valides = {}
    for cle, valeur in (changements or {}).items():
        try:
            valides[cle] = valider(cle, valeur, exiger_applique=False)
        except ValueError as exc:
            erreurs.append(str(exc))
    return valides


def _valider_surcharges(surcharges, erreurs):
    """{portee: {cible: {'libelle', 'valeurs'}}} validé ; une cible sans valeur est retirée."""
    propre = {}
    if not isinstance(surcharges, dict):
        erreurs.append("Surcharges invalides.")
        return propre
    for portee, cibles in surcharges.items():
        if portee not in PORTEES or not isinstance(cibles, dict):
            erreurs.append(f"Niveau de surcharge inconnu : {portee}.")
            continue
        for cible, donnees in cibles.items():
            donnees = donnees if isinstance(donnees, dict) else {}
            valeurs = {}
            for cle, valeur in (donnees.get("valeurs") or {}).items():
                if cle not in CATALOGUE:
                    erreurs.append(f"Réglage inconnu : {cle}.")
                elif portee not in CATALOGUE[cle]["niveaux"]:
                    niveau = "un service" if portee == SERVICE else "un praticien"
                    erreurs.append(f"« {CATALOGUE[cle]['libelle']} » ne se règle pas pour {niveau}.")
                else:
                    try:
                        valeurs[cle] = valider(cle, valeur, exiger_applique=False)
                    except ValueError as exc:
                        erreurs.append(str(exc))
            if valeurs:
                propre.setdefault(portee, {})[str(cible)] = {
                    "libelle": str(donnees.get("libelle") or cible)[:200], "valeurs": valeurs}
    return propre


def modifier(tenant, changements=None, auteur="", motif="", surcharges=None, acteur=None, invalider=True):
    """Crée une nouvelle version. Lève ValueError (message en français) si un réglage est invalide.

    changements : réglages de l'établissement modifiés (les autres sont repris).
    surcharges : si fourni, remplace TOUTES les surcharges par service et par praticien.
    """
    if not changements and surcharges is None:
        raise ValueError("Aucun réglage à modifier.")
    if changements is not None and not isinstance(changements, dict):
        raise ValueError("Réglages invalides.")
    erreurs = []
    valides = _valider_valeurs(changements, erreurs)
    nouvelles_surcharges = None if surcharges is None else _valider_surcharges(surcharges, erreurs)
    if erreurs:
        raise ValueError(" ".join(erreurs))
    for _ in range(3):
        try:
            with transaction.atomic():
                actuel = en_vigueur(tenant)
                valeurs = dict(actuel["valeurs"], **valides)
                surch = actuel["surcharges"] if nouvelles_surcharges is None else nouvelles_surcharges
                if valeurs == actuel["valeurs"] and surch == actuel["surcharges"]:
                    raise ValueError("Ces réglages sont déjà en vigueur : aucune nouvelle version n'est créée.")
                incoherences = verifier_coherence(
                    valeurs, _services_actifs(tenant),
                    _reciproques(tenant, valeurs.get("cooperation.etablissements_lies")))
                if incoherences:
                    raise ValueError(" ".join(incoherences))
                conf = ConfigurationParametres.objects.create(
                    tenant=tenant, version=actuel["version"] + 1, valeurs=valeurs, surcharges=surch,
                    cree_par=str(auteur or "")[:255], motif=str(motif or "")[:500],
                )
                _journaliser(tenant, conf, actuel, acteur)
            if invalider:
                invalider_caches(tenant.id)
            return _forme(conf)
        except IntegrityError:
            continue  # deux modifications simultanées : on relit et on réessaie
    raise ValueError("Les réglages ont été modifiés en même temps par quelqu'un d'autre : réessayez.")


def _journaliser(tenant, conf, precedent, acteur):
    """Section 5.5 : chaque modification est journalisée (journal d'administration existant)."""
    from .models import AdminAction
    from .services import AdminActionLogService
    changes = sorted(k for k in CATALOGUE if precedent["valeurs"].get(k) != conf.valeurs.get(k))
    AdminActionLogService().record(
        actor=acteur, action=AdminAction.TENANT_TECHNICAL_CONFIG_UPDATED, tenant=tenant,
        description=f"Réglages métier : version {conf.version} en vigueur."[:500],
        metadata={"reglages_version": conf.version, "reglages_modifies": changes,
                  "surcharges_modifiees": precedent["surcharges"] != (conf.surcharges or {}),
                  "motif": conf.motif},
    )


def invalider_caches(tenant_id):
    """Pousse l'invalidation du cache des réglages vers les services qui les lisent (section 6, point 5).

    Jamais bloquant : un service injoignable garde son cache jusqu'à son expiration.
    """
    from .internal_clients import InternalServiceCallError, call_internal_service
    from .provisioning import PROVISIONING_CAPABLE_SERVICES
    for code in LECTEURS_DES_REGLAGES:
        base = PROVISIONING_CAPABLE_SERVICES.get(code)
        if not base:
            continue
        try:
            call_internal_service(base, "internal/parametres/invalidate/", {"tenant_id": str(tenant_id)})
        except InternalServiceCallError as exc:
            logger.warning("Invalidation des réglages non propagée à %s (établissement %s) : %s", code, tenant_id, exc)


# Services qui lisent les réglages (et gardent un cache).
LECTEURS_DES_REGLAGES = ("MEDICAL", "COMPTA")


def initialiser(tenant, modele=None, valeurs=None, auteur="", acteur=None):
    """Première version d'un établissement à sa création (section 5.3) : modèle + réglages demandés."""
    from .parametres_catalogue import CREATION
    if ConfigurationParametres.objects.filter(tenant=tenant).exists():
        raise ValueError("Cet établissement a déjà des réglages : modifiez-les depuis sa fiche.")
    depart = dict(modele.valeurs) if modele is not None else {}
    depart.update(valeurs or {})
    manquants = [c for c in list(CREATION) + list(getattr(modele, "a_demander", None) or []) if c not in depart]
    if manquants:
        libelles = ", ".join(f"« {CATALOGUE[c]['libelle']} »" for c in manquants if c in CATALOGUE)
        raise ValueError(f"Réglages à choisir à la création : {libelles}.")
    motif = f"Création de l'établissement (modèle : {modele.nom})" if modele else "Création de l'établissement"
    return modifier(tenant, depart, auteur=auteur, motif=motif, acteur=acteur)


# ---------------------------------------------------------------- présentation

def catalogue_public():
    from .parametres_catalogue import catalogue_public as _public
    return _public()


def categories():
    return list(CATEGORIES)


def historique(tenant):
    """Versions de la plus récente à la plus ancienne, avec les réglages changés par chacune."""
    precedent = _forme(None)
    lignes = []
    for conf in ConfigurationParametres.objects.filter(tenant=tenant).order_by("version"):
        actuel = _forme(conf)
        changements = [
            {"cle": cle, "avant": precedent["valeurs"].get(cle), "apres": actuel["valeurs"][cle]}
            for cle in CATALOGUE if precedent["valeurs"].get(cle) != actuel["valeurs"].get(cle)
        ]
        lignes.append({
            "version": conf.version, "cree_le": conf.cree_le, "cree_par": conf.cree_par, "motif": conf.motif,
            "changements": changements, "surcharges_modifiees": precedent["surcharges"] != actuel["surcharges"],
        })
        precedent = actuel
    lignes.reverse()
    return lignes
