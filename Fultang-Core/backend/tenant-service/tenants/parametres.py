"""Lecture et modification des réglages métier d'un établissement (versions)."""
from django.db import IntegrityError, transaction

from .models import ConfigurationParametres
from .parametres_catalogue import CATALOGUE, valeurs_par_defaut, valider


def _completer(valeurs):
    """Valeurs d'une version + défauts des réglages ajoutés au catalogue depuis."""
    complet = valeurs_par_defaut()
    complet.update({k: v for k, v in (valeurs or {}).items() if k in CATALOGUE})
    return complet


def en_vigueur(tenant):
    """{'version': n, 'valeurs': {...}} ; version 0 = défauts du catalogue."""
    derniere = ConfigurationParametres.objects.filter(tenant=tenant).order_by('-version').first()
    if derniere is None:
        return {'version': 0, 'valeurs': valeurs_par_defaut()}
    return {'version': derniere.version, 'valeurs': _completer(derniere.valeurs)}


def version(tenant, numero):
    """Réglages d'une version précise (celle d'une visite), ou None si elle n'existe pas."""
    if int(numero) == 0:
        return {'version': 0, 'valeurs': valeurs_par_defaut()}
    conf = ConfigurationParametres.objects.filter(tenant=tenant, version=numero).first()
    if conf is None:
        return None
    return {'version': conf.version, 'valeurs': _completer(conf.valeurs)}


def modifier(tenant, changements, auteur='', motif=''):
    """Crée une nouvelle version. Lève ValueError (message en français) si un réglage est invalide."""
    if not isinstance(changements, dict) or not changements:
        raise ValueError("Aucun réglage à modifier.")
    erreurs = []
    valides = {}
    for cle, valeur in changements.items():
        try:
            valides[cle] = valider(cle, valeur)
        except ValueError as exc:
            erreurs.append(str(exc))
    if erreurs:
        raise ValueError(" ".join(erreurs))
    for _ in range(3):
        try:
            with transaction.atomic():
                actuel = en_vigueur(tenant)
                nouvelles = dict(actuel['valeurs'], **valides)
                conf = ConfigurationParametres.objects.create(
                    tenant=tenant, version=actuel['version'] + 1, valeurs=nouvelles,
                    cree_par=str(auteur or '')[:255], motif=str(motif or '')[:500],
                )
                return {'version': conf.version, 'valeurs': nouvelles}
        except IntegrityError:
            continue  # deux modifications simultanées : on relit et on réessaie
    raise ValueError("Les réglages ont été modifiés en même temps par quelqu'un d'autre : réessayez.")


def catalogue_public():
    """Catalogue pour l'écran des réglages (description, type, choix, défaut)."""
    return [dict(cle=cle, **{k: v for k, v in d.items()}) for cle, d in CATALOGUE.items()]
