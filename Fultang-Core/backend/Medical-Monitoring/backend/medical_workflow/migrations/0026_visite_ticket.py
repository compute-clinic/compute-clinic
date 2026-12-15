"""Ticket numéroté avant la caisse (réglage « accueil.ticket_file ») : un numéro par jour."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medical_workflow', '0025_carnet_et_soins_factures'),
    ]

    operations = [
        migrations.AddField(model_name='visite', name='ticket_jour', field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='visite', name='ticket_numero', field=models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddConstraint(
            model_name='visite',
            constraint=models.UniqueConstraint(fields=('ticket_jour', 'ticket_numero'), name='visite_ticket_unique_par_jour'),
        ),
    ]
