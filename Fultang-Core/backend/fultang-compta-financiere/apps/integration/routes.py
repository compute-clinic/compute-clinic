"""Adresses des autres services et routes appelées par la comptabilité financière.

Toutes les adresses de service à service sont ici, et nulle part ailleurs.
Chaque adresse peut être changée par une variable d'environnement.
"""
import os

# Suivi médical : d'abord par la passerelle (le jeton du caissier y est accepté),
# puis en direct sur le service.
MEDICAL_PASSERELLE = os.getenv('MEDICAL_GATEWAY_URL', 'http://api-gateway:8080/medical')
MEDICAL_DIRECT = os.getenv('SERVICE_MEDICAL_URL', 'http://fultang-medical-backend:8000') + '/api/medical-monitoring'

ROUTES_MEDICAL = {
    'patients': '/patients/',
    'consultations': '/consultations/',
    'examens': '/examens/',
    'visites': '/visites/',
    'hospitalisations': '/hospitalisations/',
    'prescriptions': '/prescriptions/',
}

# Routes internes du suivi médical (appel direct, jeton interne, jamais par la passerelle)
ROUTES_MEDICAL_INTERNE = {
    'paiement_confirme': '/internal/visites/{visite_id}/paiement-confirme/',
    'actes_paiement_confirme': '/internal/actes/paiement-confirme/',
}

# Comptabilité matière (catalogue de la pharmacie : nom, prix de vente, stock), par la passerelle
COMPTA_MATIERE_PASSERELLE = os.getenv('COMPTA_MATIERE_GATEWAY_URL', 'http://api-gateway:8080/compta-matiere')
ROUTES_COMPTA_MATIERE = {
    'materiels': '/materiels-medicaux/',
}

# Gestion des infrastructures (salles et leur catégorie, pour le prix de la journée), par la passerelle
INFRASTRUCTURE_PASSERELLE = os.getenv('INFRASTRUCTURE_GATEWAY_URL', 'http://api-gateway:8080/infrastructure')
ROUTES_INFRASTRUCTURE = {
    'salles': '/salles/',
}

# Service du personnel (appel direct) : vérification du mot de passe d'un agent
PERSONNEL_DIRECT = os.getenv('SERVICE_PERSONNEL_URL', 'http://fultang-personnel:8000')

DELAI = float(os.getenv('APPEL_INTERNE_DELAI_CAISSE', '8'))


DELAI_RELAIS = float(os.getenv('RELAIS_DELAI', '3'))


def url_medical_interne(cle, **valeurs):
    return MEDICAL_DIRECT.rstrip('/') + ROUTES_MEDICAL_INTERNE[cle].format(**valeurs)


def url_verification_identite():
    return PERSONNEL_DIRECT.rstrip('/') + '/api/auth/verify/'


def bases_medical():
    return [MEDICAL_PASSERELLE.rstrip('/'), MEDICAL_DIRECT.rstrip('/')]
