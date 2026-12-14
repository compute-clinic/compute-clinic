"""Adresses des autres services et routes appelées par le suivi médical.

Toutes les adresses de service à service sont ici, et nulle part ailleurs :
un appel interne s'écrit appeler(PERSONNEL, ROUTES_PERSONNEL["agent"].format(id=...)).
Chaque adresse de service peut être changée par une variable d'environnement.
"""
import os

# Services appelés (nom logique -> adresse de base)
PERSONNEL = "personnel"
AGENT_CLINIQUE = "agent-clinique"
ETABLISSEMENTS = "etablissements"

SERVICES = {
    PERSONNEL: os.getenv("SERVICE_PERSONNEL_URL", "http://fultang-personnel:8000"),
    AGENT_CLINIQUE: os.getenv("CLINICAL_AGENT_URL", "http://fultang-clinical-agent:9000"),
    ETABLISSEMENTS: os.getenv("TENANT_SERVICE_URL", "http://fultang-tenant-web:8000"),
}

ROUTES_PERSONNEL = {
    "agent": "/api/personnel/{id}/",
}

ROUTES_AGENT_CLINIQUE = {
    "synchroniser_visite": "/sync/visite/{id}",
    "export": "/export",
}

ROUTES_ETABLISSEMENTS = {
    "parametres": "/internal/tenants/{tenant_id}/parametres/",
}

# Délais en secondes (un seul réglage, au lieu d'un délai différent par appel)
DELAI_COURT = float(os.getenv("APPEL_INTERNE_DELAI", "3"))
DELAI_LONG = float(os.getenv("APPEL_INTERNE_DELAI_LONG", "30"))


def url(service, chemin):
    return SERVICES[service].rstrip("/") + chemin
