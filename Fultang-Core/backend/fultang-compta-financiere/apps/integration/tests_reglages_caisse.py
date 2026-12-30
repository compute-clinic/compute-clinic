"""Lot 2 des réglages de l'Axe 1, côté caisse : assurance, carnet, actes infirmiers, prix de la journée."""
from unittest.mock import MagicMock, patch

from rest_framework.exceptions import ValidationError

from apps.caisse.serializers import QuittanceSerializer
from apps.caisse.views import QuittanceViewSet
from apps.integration import medical_client as mc

from .tests_actes_payes import DansUnEtablissement

VISITE = '7b1d2f4e-0000-0000-0000-0000000000a1'
SOIN = '7b1d2f4e-0000-0000-0000-0000000000a2'


class AssuranceTests(DansUnEtablissement):
    def appliquer(self, valeurs):
        requete = MagicMock()
        requete.data = {'taux_couverture': '80'}
        with patch('apps.integration.reglages.en_vigueur', return_value=valeurs):
            return QuittanceViewSet()._apply_assurance_fields(requete, {'mode_paiement': 'assurance', 'montant': 10000})

    def test_assurance_refusee_si_l_etablissement_ne_la_pratique_pas(self):
        with self.assertRaises(ValidationError):
            self.appliquer({'assurance.active': False})

    def test_assurance_acceptee(self):
        self.assertEqual(self.appliquer({'assurance.active': True})['montant_patient'], 2000)

    def test_reglages_illisibles_comportement_en_place(self):
        self.assertTrue(self.appliquer(None)['est_assure'])


class ActesNouveauxSurLaQuittanceTests(DansUnEtablissement):
    def test_carnet_et_soin_acceptes(self):
        s = QuittanceSerializer(data=dict(montant='3000', motif='Carnet et pansement', type_recette='autre',
                                          mode_paiement='especes', est_validee=True, patient_id='p1',
                                          prestations=[f'carnet-{VISITE}', f'soin-{SOIN}']))
        self.assertTrue(s.is_valid(), s.errors)


@patch('apps.integration.medical_client._load_tarif_cache',
       return_value={'CONSULTATION': 10000, 'HOSPITALISATION': 35000, 'PANSEMENT SIMPLE': 2500})
class PrestationsDuLot2Tests(DansUnEtablissement):
    def snapshot(self, visite, hospitalisations=(), salles=None):
        return {'consultation_to_patient': {}, 'consultation_meta': {}, 'visite_dates': {}, 'examens': [],
                'visites': [visite], 'hospitalisations': list(hospitalisations), 'medicaments': [],
                'prescriptions': [], 'salles': salles or {}}

    def visite(self, **kw):
        v = {'id': VISITE, 'patient': 'p1', 'statut': 'EN_COURS', 'motif_visite': 'Plaie', 'reglages': {},
             'date_heure': '2026-12-15T08:00:00Z'}
        v.update(kw)
        return v

    def par_type(self, snapshot, genre):
        return [p for p in mc._collect_patient_prestations('p1', snapshot) if p['type'] == genre]

    def test_carnet(self, _t):
        p = self.par_type(self.snapshot(self.visite(carnet_montant=1000)), 'carnet')
        self.assertEqual((p[0]['id'], p[0]['montant']), (f'carnet-{VISITE}', 1000))
        self.assertEqual(self.par_type(self.snapshot(self.visite()), 'carnet'), [])

    def test_paiement_expire_a_renouveler(self, _t):
        """La caisse représente la consultation expirée, jusqu'à une nouvelle quittance (TRI-1)."""
        from datetime import timedelta
        from decimal import Decimal
        from django.utils import timezone
        from apps.caisse.models import Quittance

        def payer():
            return Quittance.objects.create(montant=Decimal('10000'), motif='Consultation', type_recette='consultation',
                                            mode_paiement='especes', est_validee=True, patient_id='p1',
                                            prestations=[f'visite-{VISITE}'])
        ancienne = payer()
        Quittance.objects.filter(pk=ancienne.pk).update(date_creation=timezone.now() - timedelta(days=3))
        visite = self.visite(paiement_valide=True, etape_parcours='PAIEMENT_EXPIRE',
                             paiement_expire_le=(timezone.now() - timedelta(days=2)).isoformat())
        snapshot = self.snapshot(visite)
        def reste():
            return mc._etat_paiements('p1', mc._collect_patient_prestations('p1', snapshot))[2]
        self.assertEqual(reste(), 10000)
        # Le médecin a déjà reçu le patient : la consultation n'est pas facturée deux fois.
        snapshot['consultation_meta'] = {'c1': {'visite_id': VISITE, 'date_tri': ''}}
        self.assertEqual(reste(), 0)
        snapshot['consultation_meta'] = {}
        nouvelle = payer()
        self.assertEqual(reste(), 0)
        # Reçu annulé par la comptabilité : le renouvellement ne compte plus.
        Quittance.objects.filter(pk=nouvelle.pk).update(est_annulee=True)
        self.assertEqual(reste(), 10000)

    def test_medicament_apporte_par_la_famille_non_facture(self, _t):
        snap = self.snapshot(self.visite())
        snap['consultation_to_patient'] = {'c1': 'p1'}
        snap['prescriptions'] = [{'id': SOIN, 'consultation': 'c1', 'nom': 'Sérum', 'quantite': '1',
                                  'statut': 'DELIVREE', 'fourni_par_famille': True}]
        self.assertEqual(self.par_type(snap, 'medicament'), [])
        snap['prescriptions'][0]['fourni_par_famille'] = False
        self.assertEqual(len(self.par_type(snap, 'medicament')), 1)

    def test_soins_factures_au_prix_de_la_prestation(self, _t):
        soins = [{'id': SOIN, 'nom': 'Pansement simple', 'type_soin': 'PANSEMENT', 'paiement_valide': False},
                 {'id': VISITE, 'nom': 'Injection', 'type_soin': 'INJECTION', 'paiement_valide': False}]
        p = self.par_type(self.snapshot(self.visite(soins_factures=soins)), 'soin')
        self.assertEqual(p[0]['montant'], 2500)
        self.assertEqual(p[1]['montant'], 0)
        self.assertIn('tarif à définir', p[1]['libelle'])

    def hospitalisation(self, jours=3):
        return {'id': '7b1d2f4e-0000-0000-0000-0000000000a3', 'patient': 'p1', 'statut': 'EN_COURS',
                'visite': VISITE, 'room_id': '12', 'service': 'Chirurgie',
                'date_validation_infirmier': '2026-12-10T08:00:00+00:00',
                'date_validation_financiere': f'2026-12-{10 + jours:02d}T07:00:00+00:00'}

    def test_prix_de_la_journee_selon_la_categorie(self, _t):
        grille = [{'categorie': 'Chambre VIP', 'prix': 20000}]
        snap = self.snapshot(self.visite(reglages={'hospitalisation.prix_journee': grille}), [self.hospitalisation()],
                             salles={'12': {'id': 12, 'type_nom': 'Chambre VIP'}})
        p = self.par_type(snap, 'hospitalisation')[0]
        self.assertEqual(p['montant'], 60000)
        self.assertIn('3 jour(s)', p['libelle'])

    def test_sans_grille_ou_categorie_inconnue_le_forfait(self, _t):
        snap = self.snapshot(self.visite(), [self.hospitalisation()], salles={'12': {'id': 12, 'type_nom': 'Salle commune'}})
        self.assertEqual(self.par_type(snap, 'hospitalisation')[0]['montant'], 35000)
        grille = [{'categorie': 'Chambre VIP', 'prix': 20000}]
        snap = self.snapshot(self.visite(reglages={'hospitalisation.prix_journee': grille}), [self.hospitalisation()],
                             salles={'12': {'id': 12, 'type_nom': 'Salle commune'}})
        self.assertEqual(self.par_type(snap, 'hospitalisation')[0]['montant'], 35000)

    def test_sejour_facture_en_cours_de_sortie(self, _t):
        hosp = dict(self.hospitalisation(), statut='EN_SORTIE')
        p = self.par_type(self.snapshot(self.visite(), [hosp]), 'hospitalisation')
        self.assertEqual(len(p), 1)
        hosp_paye = dict(hosp, paiement_valide=True)
        self.assertEqual(self.par_type(self.snapshot(self.visite(), [hosp_paye]), 'hospitalisation')[0]['paye_hors_quittance'], True)


class TarifDuTypeTests(DansUnEtablissement):
    """Un tarif à 0 (non renseigné) n'écrase pas le prix du type : le séjour restait « sans frais »."""

    def test_tarif_nul_ignore_pour_le_type(self):
        def prestation(code, libelle, type_p, tarif):
            return MagicMock(code=code, libelle=libelle, type_prestation=type_p, tarif=tarif)
        prestations = [
            prestation('PREST-CONS-001', 'Consultation générale', 'consultation', 5000),
            prestation('PREST-CONS-002', 'Consultation spécialisée', 'consultation', 10000),
            prestation('PREST-HOSP-001', 'Hospitalisation (1-5 jours)', 'hospitalisation', 35000),
            prestation('PREST-HOSP-002', 'Hospitalisation (6+ jours)', 'hospitalisation', 0),
        ]
        mc._TARIF_CACHE.clear()
        with patch('apps.comptabilite.models.PrestationDeService.objects') as objets:
            objets.filter.return_value = prestations
            cache = mc._load_tarif_cache()
        mc._TARIF_CACHE.clear()
        self.assertEqual(cache['HOSPITALISATION'], 35000)
        self.assertEqual(cache['HOSPITALISATION (6+ JOURS)'], 0)
        self.assertEqual(cache['CONSULTATION'], 10000)  # comportement en place : inchangé


class SoldeTheoriqueOuvertureAnticipeeTests(DansUnEtablissement):
    """CAI-6 : une caisse ouverte avant le début nominal de sa période compte ses premières quittances."""

    def test_quittance_avant_le_debut_nominal_comptee(self):
        from datetime import timedelta
        from decimal import Decimal
        from django.utils import timezone
        from apps.caisse.models import Quittance
        from apps.caisse.models.caisse_journaliere import CaisseJournaliere
        caisse = CaisseJournaliere.objects.create(date=timezone.localdate(), solde_ouverture=Decimal('1000'),
                                                  periode_debut=timezone.now() + timedelta(hours=2))
        Quittance.objects.create(montant=Decimal('9200'), motif='Analyse', type_recette='laboratoire',
                                 mode_paiement='especes', est_validee=True, patient_id='p1')
        self.assertEqual(caisse.recalculer_solde_theorique(), Decimal('10200'))
