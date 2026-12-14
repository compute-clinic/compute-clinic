# Réglages métier par établissement, versionnés (proposition de l'Axe 1).
import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('tenants', '0012_clinical_data_sharing_policy_accepted_and_default')]

    operations = [
        migrations.CreateModel(
            name='ConfigurationParametres',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('version', models.PositiveIntegerField()),
                ('valeurs', models.JSONField(help_text='Toutes les valeurs du catalogue en vigueur pour cette version.')),
                ('cree_le', models.DateTimeField(auto_now_add=True)),
                ('cree_par', models.CharField(blank=True, default='', max_length=255)),
                ('motif', models.CharField(blank=True, default='', max_length=500)),
                ('tenant', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                             related_name='configurations_parametres', to='tenants.tenant')),
            ],
            options={'ordering': ['tenant_id', '-version']},
        ),
        migrations.AddConstraint(
            model_name='configurationparametres',
            constraint=models.UniqueConstraint(fields=('tenant', 'version'), name='configuration_parametres_unique_version'),
        ),
    ]
