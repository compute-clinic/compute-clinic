"""Contrôle d'allergie au moment de prescrire, fait par le serveur (CON-3).

L'écran alertait, mais le serveur acceptait la prescription sans rien dire. La
règle est la même que celle de l'écran (Frontend/src/Utils/allergies.js) : elle
compare des noms et quelques familles courantes ; elle ne remplace pas la
vigilance du soignant.
"""
import unicodedata

from rest_framework import status
from rest_framework.exceptions import APIException

FAMILLES = {
    'penicilline': ('penicilline', 'amoxicilline', 'ampicilline', 'oxacilline', 'cloxacilline', 'augmentin',
                    'extencilline'),
    'sulfamide': ('sulfamide', 'sulfamethoxazole', 'cotrimoxazole', 'bactrim'),
    'aspirine': ('aspirine', 'acide acetylsalicylique', 'ains', 'ibuprofene', 'diclofenac'),
    'quinine': ('quinine',),
}


class AllergieConnue(APIException):
    """409 : le médecin doit confirmer (« confirmer_allergie »: true) pour prescrire quand même."""
    status_code = status.HTTP_409_CONFLICT


def _normaliser(texte):
    texte = unicodedata.normalize('NFKD', str(texte or ''))
    return ''.join(c for c in texte if not unicodedata.combining(c)).lower().strip()


def _mots(declencheur):
    d = _normaliser(declencheur)
    if not d:
        return ()
    for famille, membres in FAMILLES.items():
        if famille in d or any(m in d for m in membres):
            return (d, *membres)
    return (d,)


def allergies_en_conflit(nom_medicament, patient):
    """Allergies connues du patient qui concernent ce médicament."""
    medicament = _normaliser(nom_medicament)
    if not medicament:
        return []
    return [a for a in patient.allergies.all() if any(mot in medicament for mot in _mots(a.declencheur))]


def exiger_confirmation_allergie(nom_medicament, patient):
    conflits = allergies_en_conflit(nom_medicament, patient)
    if conflits:
        raise AllergieConnue({
            'error': f"Ce patient est allergique à {', '.join(a.declencheur for a in conflits)} : "
                     f"confirmez pour prescrire « {nom_medicament} » quand même.",
            'code': 'ALLERGIE_CONNUE',
            'allergies': [{'declencheur': a.declencheur, 'manifestation': a.manifestation} for a in conflits],
        })
