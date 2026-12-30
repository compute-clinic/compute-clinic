"""Factures patient, avoirs et reçus (feuille de route, package 2)."""
from rest_framework import serializers

from apps.caisse.models import AvoirPatient, FacturePatient, Quittance
from apps.caisse.montant_en_lettres import montant_en_lettres


class FacturePatientSerializer(serializers.ModelSerializer):
    reste_du = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)
    trop_percu = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)
    est_annulee = serializers.BooleanField(read_only=True)
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)

    class Meta:
        model = FacturePatient
        fields = ['id', 'numero', 'date_facture', 'patient_id', 'patient_nom', 'visite_id', 'motif', 'lignes',
                  'service', 'prescripteur', 'payeur', 'payeur_telephone', 'assureur', 'numero_police',
                  'date_echeance', 'observations',
                  'montant_total', 'total_regle', 'total_avoirs', 'solde', 'reste_du', 'trop_percu',
                  'statut', 'statut_libelle', 'est_annulee', 'cree_par_nom', 'date_creation']
        read_only_fields = fields


class AvoirPatientSerializer(serializers.ModelSerializer):
    facture_numero = serializers.CharField(source='facture.numero', read_only=True)

    class Meta:
        model = AvoirPatient
        fields = ['id', 'numero', 'facture', 'facture_numero', 'date_avoir', 'montant', 'motif', 'cree_par_nom',
                  'date_creation']
        read_only_fields = fields


def recu(q: Quittance) -> dict:
    """Tout ce que porte le reçu imprimé : numéro, date, montant en chiffres et en lettres, payeur, motif."""
    facture = q.facture
    return {
        'id': q.id,
        'numero': q.reference,
        'est_validee': q.est_validee,
        'date': (q.date_validation or q.date_creation).isoformat(),
        'montant': str(q.montant),
        'montant_en_lettres': montant_en_lettres(q.montant),
        'payeur': q.payeur or (facture.patient_nom if facture else ''),
        'motif': q.motif,
        'mode_paiement': q.mode_paiement,
        'mode_paiement_libelle': q.get_mode_paiement_display(),
        'encaisse_par': q.valide_par_nom,
        'est_annulee': q.est_annulee,
        'motif_annulation': q.motif_annulation,
        'annulee_par': q.annulee_par,
        'date_annulation': q.date_annulation.isoformat() if q.date_annulation else None,
        'facture': {
            'id': facture.id, 'numero': facture.numero, 'montant_total': str(facture.montant_total),
            'reste_du': str(facture.reste_du), 'statut': facture.statut,
            'statut_libelle': facture.get_statut_display(),
        } if facture else None,
    }
