"""Lien quittance -> visite et table d'envoi (paiement confirmé par le serveur)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('caisse', '0003_caisse_periode'),
    ]

    operations = [
        migrations.AddField(
            model_name='quittance', name='visite_id',
            field=models.CharField(blank=True, help_text='# EXT : visite du suivi médical payée par cette quittance',
                                   max_length=36, null=True, verbose_name='ID Visite'),
        ),
        migrations.AddField(
            model_name='quittance', name='couvre_consultation',
            field=models.BooleanField(default=False, verbose_name='Couvre la consultation',
                                      help_text='La quittance règle la consultation de la visite : sa validation débloque la visite.'),
        ),
        migrations.CreateModel(
            name='MessageSortant',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('type', models.CharField(max_length=60, verbose_name='Type de message')),
                ('cle_idempotence', models.CharField(help_text='Une même opération ne produit jamais deux messages.',
                                                     max_length=150, unique=True)),
                ('tenant_id', models.CharField(blank=True, default='', max_length=36)),
                ('charge', models.JSONField(default=dict, verbose_name='Contenu')),
                ('statut', models.CharField(choices=[('en_attente', 'En attente'), ('envoye', 'Envoyé'), ('abandonne', 'Abandonné')],
                                            db_index=True, default='en_attente', max_length=12)),
                ('essais', models.PositiveIntegerField(default=0)),
                ('derniere_erreur', models.CharField(blank=True, default='', max_length=500)),
                ('cree_le', models.DateTimeField(auto_now_add=True)),
                ('envoye_le', models.DateTimeField(blank=True, null=True)),
            ],
            options={'verbose_name': 'Message à envoyer', 'verbose_name_plural': 'Messages à envoyer', 'ordering': ['cree_le']},
        ),
    ]
