"""Réessaie l'envoi des messages en attente (table d'envoi) d'un établissement.

    python manage.py relayer_messages --tenant <uuid>

À lancer à intervalle régulier (planificateur) pour chaque établissement actif.
"""
from django.core.management.base import BaseCommand

from apps.integration.relais import relayer_en_attente
from config.tenant_routing.context import set_tenant_context


class Command(BaseCommand):
    help = "Réessaie l'envoi des messages en attente de la table d'envoi."

    def add_arguments(self, parser):
        parser.add_argument('--tenant', required=True, help="Identifiant de l'établissement")
        parser.add_argument('--limite', type=int, default=200)

    def handle(self, *args, **options):
        set_tenant_context(options['tenant'])
        envoyes, restants = relayer_en_attente(limite=options['limite'])
        self.stdout.write(f'{envoyes} message(s) envoyé(s), {restants} encore en attente.')
