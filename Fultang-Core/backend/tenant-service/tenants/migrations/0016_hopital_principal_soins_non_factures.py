"""L'hôpital principal ne facturait pas les actes infirmiers : il le garde (réglage « soins.actes_factures »).

Le défaut du terrain (document de l'Axe 1) est de les facturer à l'unité ; le faire agir
ne doit pas changer le fonctionnement en place de l'hôpital principal sans décision.
"""
from django.db import migrations

HOPITAL_PRINCIPAL_ID = "00000000-0000-4000-8000-0000000f0174"


def garder(apps, schema_editor):
    alias = schema_editor.connection.alias
    Conf = apps.get_model("tenants", "ConfigurationParametres")
    derniere = Conf.objects.using(alias).filter(tenant_id=HOPITAL_PRINCIPAL_ID).order_by("-version").first()
    if derniere is None or derniere.valeurs.get("soins.actes_factures") is False:
        return
    Conf.objects.using(alias).create(
        tenant_id=HOPITAL_PRINCIPAL_ID, version=derniere.version + 1,
        valeurs=dict(derniere.valeurs, **{"soins.actes_factures": False}), surcharges=derniere.surcharges or {},
        cree_par="migration", motif="Fonctionnement en place : actes infirmiers non facturés à l'unité")


class Migration(migrations.Migration):

    dependencies = [
        ("tenants", "0015_modeles_et_reglages_hopital_principal"),
    ]

    operations = [
        migrations.RunPython(garder, migrations.RunPython.noop),
    ]
