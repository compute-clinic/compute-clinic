"""Tout agent appartient à un établissement : la base refuse un compte sans établissement.

1. Les comptes, papiers et demandes de service sans établissement (ancien
   « pool non assigné ») sont rattachés à l'hôpital principal, dont
   l'identifiant fixe est HOPITAL_PRINCIPAL_TENANT_ID (voir settings) ;
2. la colonne tenant_id devient obligatoire (NOT NULL).

Aucune donnée n'est déplacée : la base historique devient celle de
l'hôpital principal (commande tenant-service « rattacher_hopital_principal »).
"""
from django.conf import settings
from django.db import migrations, models

MODELES = ['medecin', 'medecingeneraliste', 'infirmiere', 'receptionniste', 'comptablefinancier', 'comptablematiere', 'caissier', 'laborantin', 'pharmacien', 'directeur', 'admin', 'responsablerh'] + ["documentpersonnel", "demandeservice"]


def rattacher_a_l_hopital_principal(apps, schema_editor):
    hopital = settings.HOPITAL_PRINCIPAL_TENANT_ID
    base = schema_editor.connection.alias
    for nom in MODELES:
        modele = apps.get_model("api", nom)
        n = modele.objects.using(base).filter(tenant_id__isnull=True).update(tenant_id=hopital)
        if n:
            print(f"  {nom} : {n} ligne(s) rattachée(s) à l'hôpital principal ({hopital})")


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0011_merge_0009_document_personnel_0010_admin_username'),
    ]

    operations = [
        migrations.RunPython(rattacher_a_l_hopital_principal, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='medecin', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='medecingeneraliste', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='infirmiere', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='receptionniste', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='comptablefinancier', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='comptablematiere', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='caissier', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='laborantin', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='pharmacien', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='directeur', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='admin', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='responsablerh', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='documentpersonnel', name='tenant_id',
            field=models.UUIDField(db_index=True, editable=False),
        ),
        migrations.AlterField(
            model_name='demandeservice', name='tenant_id',
            field=models.UUIDField(db_index=True),
        ),
    ]
