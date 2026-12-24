# Sprint 4 (CM-S4-01) : seuil critique et désactivation d'un article du catalogue.

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('comptabilite_matiere', '0017_sortie_source_delivery'),
    ]

    operations = [
        migrations.AddField(
            model_name='materiel',
            name='critical_threshold',
            field=models.PositiveIntegerField(
                default=10,
                help_text="En dessous de cette quantité, le stock est critique",
                validators=[django.core.validators.MinValueValidator(0)],
                verbose_name='Seuil critique',
            ),
        ),
        migrations.AddField(
            model_name='materiel',
            name='is_active',
            field=models.BooleanField(
                default=True,
                help_text="Un article désactivé ne peut plus être reçu ni sorti",
                verbose_name='Actif',
            ),
        ),
    ]
