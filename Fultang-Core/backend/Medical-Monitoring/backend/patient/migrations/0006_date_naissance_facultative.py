"""Date de naissance facultative (patient d'urgence sans pièce) : plus de date fictive 01/01/1900.
Reprise de notre correction du 28/11."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('patient', '0005_patientaccesslog'),
    ]

    operations = [
        migrations.AlterField(
            model_name='patient', name='date_naissance',
            field=models.DateField(blank=True, null=True, verbose_name='Date de naissance'),
        ),
        # Les anciens dossiers d'urgence portaient la date fictive du 01/01/1900 (« 126 ans »).
        migrations.RunSQL(
            "UPDATE patient_patient SET date_naissance = NULL WHERE date_naissance <= '1900-01-01';",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
