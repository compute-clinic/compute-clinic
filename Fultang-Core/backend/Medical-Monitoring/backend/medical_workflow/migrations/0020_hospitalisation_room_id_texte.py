"""L'identifiant de salle vient du module Infrastructures (entier) : il n'est pas un UUID.
Reprise de notre correction du 28/11 (branche essaie-correction-workflow-patient)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0019_visite_quittance'),
    ]

    operations = [
        migrations.AlterField(
            model_name='hospitalisation',
            name='room_id',
            field=models.CharField(blank=True, max_length=64, null=True, verbose_name='ID de la Chambre'),
        ),
    ]
