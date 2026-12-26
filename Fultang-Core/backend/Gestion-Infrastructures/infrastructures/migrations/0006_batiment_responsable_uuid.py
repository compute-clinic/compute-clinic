"""Le responsable d'un bâtiment est un agent du personnel, désigné par son UUID (IP-S1-06).

L'ancienne colonne était un entier : elle ne pouvait désigner aucun agent (les agents ont des UUID), et
aucune valeur ne peut être convertie. Elle est remplacée par une colonne UUID vide, à renseigner.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('infrastructures', '0005_salle_nb_lits'),
    ]

    operations = [
        migrations.RemoveField(model_name='batiment', name='responsable_id'),
        migrations.AddField(
            model_name='batiment',
            name='responsable_id',
            field=models.UUIDField(blank=True, null=True),
        ),
    ]
