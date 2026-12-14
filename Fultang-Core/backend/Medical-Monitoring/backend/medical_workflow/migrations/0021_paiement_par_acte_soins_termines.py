"""Paiement par acte (examens, médicaments) et fin des soins avant la sortie.
Reprise de notre correction du 28/11 (ancienne migration 0018_parcours_paiement_par_acte)."""
from django.db import migrations, models


def champs():
    return [
        ('paiement_valide', models.BooleanField(default=False, verbose_name='Payé à la caisse')),
        ('date_paiement', models.DateTimeField(blank=True, null=True, verbose_name='Date du paiement')),
        ('quittance_id', models.CharField(blank=True, max_length=64, null=True, verbose_name='Quittance')),
    ]


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0020_hospitalisation_room_id_texte'),
    ]

    operations = [
        *[migrations.AddField(model_name=m, name=n, field=f) for m in ('examen', 'medicamentprescrit') for n, f in champs()],
        migrations.AddField(
            model_name='visite', name='soins_termines',
            field=models.BooleanField(
                default=False, verbose_name='Consultation terminée par le médecin',
                help_text=("Le médecin a fini ; la visite attend la sortie, enregistrée par l'accueil "
                           "(figure 3.9 du rapport du parcours patient)."),
            ),
        ),
    ]
