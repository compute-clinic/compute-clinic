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
                if all(actuel['valeurs'].get(cle) == valeur for cle, valeur in valides.items()):
                    raise ValueError("Ces réglages sont déjà en vigueur : aucune nouvelle version n'est créée.")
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
    return [{'cle': cle, 'applique': True, **d} for cle, d in CATALOGUE.items()]


def historique(tenant):
    """Versions de la plus récente à la plus ancienne, avec les réglages changés par chacune."""
    versions = list(ConfigurationParametres.objects.filter(tenant=tenant).order_by('version'))
    precedentes = valeurs_par_defaut()
    lignes = []
    for conf in versions:
        valeurs = _completer(conf.valeurs)
        changements = [
            {'cle': cle, 'avant': precedentes.get(cle), 'apres': valeurs[cle]}
            for cle in CATALOGUE if precedentes.get(cle) != valeurs.get(cle)
        ]
        lignes.append({
            'version': conf.version, 'cree_le': conf.cree_le, 'cree_par': conf.cree_par,
            'motif': conf.motif, 'changements': changements,
        })
        precedentes = valeurs
    lignes.reverse()
    return lignes
