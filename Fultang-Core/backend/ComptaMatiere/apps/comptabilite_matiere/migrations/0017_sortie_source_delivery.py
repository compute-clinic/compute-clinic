# Sprint 3 (CM-S3-04) : relie la sortie de rejet à la livraison qui l'a produite.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('comptabilite_matiere', '0016_besoin_workflow_catalogue'),
    ]

    operations = [
        migrations.AddField(
            model_name='sortie',
            name='source_delivery',
            field=models.ForeignKey(
                blank=True,
                help_text="Livraison dont viennent ces articles non conformes, jamais entrés en stock",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='rejection_outputs',
                to='comptabilite_matiere.livraison',
                verbose_name="Livraison d'origine",
            ),
        ),
    ]
