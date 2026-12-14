"""Transactions sur la base de l'établissement courant.

`transaction.atomic()` sans `using` protège la base « default ». Or les données
d'un établissement passent par SA connexion (alias choisi par le routeur) :
une transaction ouverte sur « default » ne les protège pas, et un
`select_for_update()` y échoue (« cannot be used outside of a transaction »).
Rattacher l'hôpital principal à un établissement l'a rendu visible : il faut
toujours ouvrir la transaction sur la connexion de l'établissement.
"""
from django.db import transaction

from .router import TenantDatabaseRouter


def alias_etablissement() -> str:
    """Alias de la base de l'établissement courant (« default » hors établissement : scripts)."""
    from .context import get_current_tenant_context
    if get_current_tenant_context() is None:
        return 'default'
    return TenantDatabaseRouter()._resolve_alias()


def atomic_etablissement():
    return transaction.atomic(using=alias_etablissement())


def on_commit_etablissement(fonction):
    transaction.on_commit(fonction, using=alias_etablissement())
