"""
ensure_rh_account — crée le compte du responsable RH d'un établissement, une seule fois (IP-S1-02, position E).

Usage :
    python manage.py ensure_rh_account <tenant_id> --email rh@hopital.cm --nom Mvondo --prenom Sandrine \\
        --date-naissance 1985-04-12 [--contact 690000000] [--date-embauche 2026-01-05] [--adresse "..."]

Idempotent : relancée, la commande ne change rien.
- Un compte RH avec cet e-mail existe déjà dans l'établissement : il est laissé tel quel (« existant »).
- L'établissement a déjà un autre responsable RH : rien n'est créé (« deja_un_rh »), sauf avec --autre-rh.
- L'e-mail appartient à un agent d'un autre poste : refus (« conflit »), code de sortie 1.
- Sinon le compte est créé (« cree ») avec un mot de passe temporaire, renvoyé une seule fois, que le RH
  devra changer à sa première connexion.

Sortie : une seule ligne JSON sur la sortie standard, pour l'outil de provisionnement de l'Axe 1. Exemple :
    {"statut": "cree", "tenant_id": "...", "id": "...", "email": "...", "mot_de_passe_temporaire": "..."}
"""
import json
import uuid
from datetime import date

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import router, transaction

from api.models import (
    Admin, Caissier, ComptableFinancier, ComptableMatiere, Directeur, Infirmiere, Laborantin, Medecin,
    MedecinGeneraliste, Pharmacien, Receptionniste, ResponsableRH, Statut,
)
from api.tenant_routing.context import reset_tenant_context, set_tenant_context
from api.utils import generate_temporary_password

AUTRES_POSTES = (Admin, Caissier, ComptableFinancier, ComptableMatiere, Directeur, Infirmiere, Laborantin,
                 Medecin, MedecinGeneraliste, Pharmacien, Receptionniste)


class ErreurEntree(Exception):
    pass


def _date(texte, nom):
    try:
        return date.fromisoformat(texte)
    except (TypeError, ValueError):
        raise ErreurEntree(f"{nom} : date attendue au format AAAA-MM-JJ, reçu « {texte} ».")


def _matricule_libre():
    for _ in range(20):
        matricule = f"RH-{uuid.uuid4().hex[:6].upper()}"
        if not ResponsableRH.objects.filter(matricule=matricule).exists():
            return matricule
    raise ErreurEntree("Impossible de tirer un matricule libre.")


class Command(BaseCommand):
    help = "Crée une seule fois le compte du responsable RH d'un établissement ; sortie JSON."

    def add_arguments(self, parser):
        parser.add_argument("tenant_id", help="Identifiant (UUID) de l'établissement, dans le registre des tenants")
        parser.add_argument("--email", required=True)
        parser.add_argument("--nom", required=True)
        parser.add_argument("--prenom", required=True)
        parser.add_argument("--date-naissance", required=True, dest="date_naissance")
        parser.add_argument("--date-embauche", dest="date_embauche", default=None, help="Par défaut : aujourd'hui")
        parser.add_argument("--contact", default="")
        parser.add_argument("--adresse", default="")
        parser.add_argument("--autre-rh", action="store_true", dest="autre_rh",
                            help="Créer ce compte même si l'établissement a déjà un responsable RH")

    def _sortir(self, resultat):
        self.stdout.write(json.dumps(resultat, ensure_ascii=False, default=str))
        return resultat

    def handle(self, *args, **options):
        try:
            tenant_id = str(uuid.UUID(str(options["tenant_id"])))
        except ValueError:
            self._sortir({"statut": "erreur", "detail": f"tenant_id invalide : « {options['tenant_id']} »."})
            raise SystemExit(1)

        jeton = set_tenant_context(tenant_id)
        try:
            resultat = self._assurer(tenant_id, options)
        except ErreurEntree as exc:
            resultat = {"statut": "erreur", "tenant_id": tenant_id, "detail": str(exc)}
        finally:
            reset_tenant_context(jeton)

        self._sortir(resultat)
        if resultat["statut"] in ("erreur", "conflit"):
            raise SystemExit(1)

    def _assurer(self, tenant_id, options):
        email = options["email"].strip().lower()
        if "@" not in email:
            raise ErreurEntree(f"e-mail invalide : « {options['email']} ».")

        existant = ResponsableRH.objects.filter(tenant_id=tenant_id, email__iexact=email).first()
        if existant:
            return {"statut": "existant", "tenant_id": tenant_id, "id": str(existant.id_personnel),
                    "email": existant.email}

        for modele in AUTRES_POSTES:
            autre = modele.objects.filter(tenant_id=tenant_id, email__iexact=email).first()
            if autre:
                return {"statut": "conflit", "tenant_id": tenant_id, "email": email,
                        "detail": f"Cet e-mail est déjà celui d'un agent ({modele.__name__})."}

        deja = list(ResponsableRH.objects.filter(tenant_id=tenant_id).values_list("email", flat=True))
        if deja and not options["autre_rh"]:
            return {"statut": "deja_un_rh", "tenant_id": tenant_id, "responsables_rh": deja,
                    "detail": "L'établissement a déjà un responsable RH ; relancer avec --autre-rh pour en ajouter un."}

        date_naissance = _date(options["date_naissance"], "date de naissance")
        date_embauche = _date(options["date_embauche"], "date d'embauche") if options["date_embauche"] else date.today()
        temporaire = generate_temporary_password()
        # Comme à l'écran : un compte de direction appartient au service « Administration » s'il existe.
        from api.models import Service
        administration = Service.objects.filter(nom_service__iexact='Administration').first()
        with transaction.atomic(using=router.db_for_write(ResponsableRH)):
            rh = ResponsableRH.objects.create(service=administration,
                tenant_id=tenant_id, email=email, nom=options["nom"].strip(), prenom=options["prenom"].strip(),
                date_naissance=date_naissance, date_embauche=date_embauche, contact=options["contact"],
                adresse=options["adresse"], matricule=_matricule_libre(), statut=Statut.ACTIF,
                mot_de_passe=make_password(temporaire), doit_changer_mot_de_passe=True,
            )
        return {"statut": "cree", "tenant_id": tenant_id, "id": str(rh.id_personnel), "email": rh.email,
                "mot_de_passe_temporaire": temporaire}
