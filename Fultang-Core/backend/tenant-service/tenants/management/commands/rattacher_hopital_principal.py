"""Enregistre l'hôpital principal et lui rattache les bases qui existent déjà.

    python manage.py rattacher_hopital_principal \
        --base PERSONNEL=hote:5432/service_personnel \
        --base MEDICAL=hote:5432/nom_de_base ...

Idempotent : relancer la commande met à jour les bases indiquées, sans rien
dupliquer. Aucune base n'est créée ni copiée : on déclare seulement que les
bases existantes de chaque service sont celles de l'hôpital principal.
"""
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tenants.hopital_principal import (HOPITAL_PRINCIPAL_ID, HOPITAL_PRINCIPAL_IDENTIFIANT, HOPITAL_PRINCIPAL_NOM,
                                       REGLAGES_HOPITAL_PRINCIPAL)
from tenants.models import (ConfigurationParametres, PlatformService, Tenant, TenantDatabase, TenantDatabaseStatus,
                            TenantStatus)
from tenants.parametres import _completer

FORME = re.compile(r"^(?P<service>[A-Z][A-Z0-9_]*)=(?P<hote>[^:/]+):(?P<port>\d+)/(?P<base>[A-Za-z0-9_]+)$")


class Command(BaseCommand):
    help = "Enregistre l'hôpital principal et lui rattache les bases existantes de chaque service."

    def add_arguments(self, parser):
        parser.add_argument("--base", action="append", default=[], metavar="SERVICE=hote:port/base",
                            help="Base existante d'un service (à répéter pour chaque service).")
        parser.add_argument("--nom", default=HOPITAL_PRINCIPAL_NOM)

    @transaction.atomic
    def handle(self, *args, **options):
        bases = []
        for valeur in options["base"]:
            m = FORME.match(valeur.strip())
            if not m:
                raise CommandError(f"Forme attendue SERVICE=hote:port/base, reçu : {valeur}")
            bases.append(m.groupdict())

        tenant = Tenant.objects.filter(identifier=HOPITAL_PRINCIPAL_IDENTIFIANT).first()
        if tenant is not None and str(tenant.id) != HOPITAL_PRINCIPAL_ID:
            raise CommandError(
                f"Un établissement « {HOPITAL_PRINCIPAL_IDENTIFIANT} » existe déjà avec un autre identifiant "
                f"({tenant.id}) : à régler à la main avant de rattacher les comptes.")
        if tenant is None:
            tenant = Tenant.objects.create(id=HOPITAL_PRINCIPAL_ID, identifier=HOPITAL_PRINCIPAL_IDENTIFIANT,
                                           name=options["nom"], status=TenantStatus.ACTIVE)
            self.stdout.write(f"Établissement créé : {tenant.name} ({tenant.id})")
        else:
            self.stdout.write(f"Établissement déjà présent : {tenant.name} ({tenant.id})")

        # Base neuve : les migrations 0015 et 0016 sont passées avant que l'hôpital existe.
        if not ConfigurationParametres.objects.filter(tenant=tenant).exists():
            ConfigurationParametres.objects.create(
                tenant=tenant, version=1, valeurs=_completer(REGLAGES_HOPITAL_PRINCIPAL), surcharges={},
                cree_par="rattachement", motif="Fonctionnement en place de l'hôpital principal")
            self.stdout.write("Réglages de l'hôpital principal posés (fonctionnement en place)")

        for b in bases:
            service = PlatformService.objects.filter(code=b["service"]).first()
            if service is None:
                raise CommandError(f"Service inconnu du registre : {b['service']}")
            TenantDatabase.objects.update_or_create(
                tenant=tenant, service=service,
                defaults=dict(database_name=b["base"], host=b["hote"], port=int(b["port"]),
                              status=TenantDatabaseStatus.ACTIVE, last_error=""),
            )
            self.stdout.write(f"  {b['service']} -> {b['hote']}:{b['port']}/{b['base']}")
        self.stdout.write(self.style.SUCCESS(f"Hôpital principal prêt : {HOPITAL_PRINCIPAL_ID}"))
