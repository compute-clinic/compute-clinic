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
COMPTA_MATIERE = "compta-matiere"
INFRASTRUCTURES = "infrastructures"

SERVICES = {
    PERSONNEL: os.getenv("SERVICE_PERSONNEL_URL", "http://fultang-personnel:8000"),
    AGENT_CLINIQUE: os.getenv("CLINICAL_AGENT_URL", "http://fultang-clinical-agent:9000"),
    ETABLISSEMENTS: os.getenv("TENANT_SERVICE_URL", "http://fultang-tenant-web:8000"),
    COMPTA_MATIERE: os.getenv("SERVICE_COMPTA_MATIERE_URL", "http://fultang-compta-matiere-backend:8000"),
    INFRASTRUCTURES: os.getenv("SERVICE_INFRASTRUCTURE_URL", "http://fultang-infrastructure-web:8000"),
}

ROUTES_PERSONNEL = {
    "agent": "/api/personnel/{id}/",
}

ROUTES_AGENT_CLINIQUE = {
    "synchroniser_visite": "/sync/visite/{id}",
    "export": "/export",
}

ROUTES_ETABLISSEMENTS = {
    "parametres": "/api/tenants/parametres/resolve/",
}

# Lits réels des infrastructures (Sprint 2, HOS-3) : l'hospitalisation occupe et libère un lit.
ROUTES_INFRASTRUCTURES = {
    "occuper_lit": "/api/lits/occuper/",
    "liberer_lit": "/api/lits/liberer/",
}

ROUTES_COMPTA_MATIERE = {
    "vente_pharmacie": "/api/compta_matiere/internal/ventes-pharmacie/",
}

# Délais en secondes (un seul réglage, au lieu d'un délai différent par appel)
DELAI_COURT = float(os.getenv("APPEL_INTERNE_DELAI", "3"))
DELAI_LONG = float(os.getenv("APPEL_INTERNE_DELAI_LONG", "30"))


def url(service, chemin):
    return SERVICES[service].rstrip("/") + chemin
