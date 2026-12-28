"""Paiement par acte, sortie, ordre caisse/infirmier : reprise des corrections du 28/11, selon les réglages."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from core.interne.parametres import DEFAUTS
from medical_workflow.models import Consultation, Examen, Hospitalisation, MedicamentPrescrit, Visite
from medical_workflow.models.choices import StatutExamen, StatutHospitalisation
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST

JETON = 'jeton-interne-test'
URL = '/api/medical-monitoring'


SERVICE = 9  # les soignants ne voient que les visites de leur service


def entetes(role, uid='00000000-0000-0000-0000-0000000000a1'):
    return dict(HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID=uid, HTTP_X_USER_ROLES=role,
                HTTP_X_USER_SERVICE_ID=str(SERVICE))


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
@patch('core.permissions.functional_service_cache.get', return_value=True)
class PaiementParActeTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(nom="Belibi", prenom="Samuel", sexe="M", date_naissance="1985-05-05",
                                              statut_matrimonial="MARIE", numero_securite_sociale="SSN-ACT-1")
        self.visite = Visite.objects.create(patient=self.patient, motif_visite="Fièvre", reglages=dict(DEFAUTS),
                                            paiement_valide=True, service_id=SERVICE)
        self.consultation = Consultation.objects.create(visite=self.visite, patient=self.patient, motif="Fièvre")
        self.examen = Examen.objects.create(consultation=self.consultation, nom="NFS")
        self.med = MedicamentPrescrit.objects.create(consultation=self.consultation, nom="Paracétamol",
                                                     quantite="1", type_medicament="comprimé", posologie="3/j")

    def payer(self, *actes):
        return self.client.post(f'{URL}/internal/actes/paiement-confirme/',
                                {'quittance_id': 'q-1', 'prestations': list(actes)}, format='json',
                                HTTP_X_INTERNAL_SERVICE_TOKEN=JETON, HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)

    def test_prelevement_refuse_avant_paiement_puis_accepte(self, _f):
        r = self.client.post(f'{URL}/examens/{self.examen.id}/prelevement/', {}, format='json', **entetes('Laborantin'))
        self.assertEqual(r.status_code, 402)
        self.assertEqual(self.payer(f'examen-{self.examen.id}').data['actes'][f'examen-{self.examen.id}'], 'paye')
        self.examen.refresh_from_db()
        self.assertEqual((self.examen.paiement_valide, self.examen.quittance_id), (True, 'q-1'))
        r = self.client.post(f'{URL}/examens/{self.examen.id}/prelevement/', {}, format='json', **entetes('Laborantin'))
        self.assertNotEqual(r.status_code, 402)

    def test_medicament_paye_puis_delivre_une_seule_fois(self, _f):
        r = self.client.post(f'{URL}/prescriptions/{self.med.id}/delivrer/', {}, format='json', **entetes('Pharmacien'))
        self.assertEqual(r.status_code, 402)
        self.payer(f'medicament-{self.med.id}')
        MedicamentPrescrit.objects.filter(pk=self.med.pk).update(statut='DELIVREE')
        r = self.client.post(f'{URL}/prescriptions/{self.med.id}/delivrer/', {}, format='json', **entetes('Pharmacien'))
        self.assertEqual((r.status_code, r.data.get('code')), (400, 'DEJA_DELIVRE'))

    def test_paiement_idempotent(self, _f):
        self.payer(f'examen-{self.examen.id}')
        r = self.payer(f'examen-{self.examen.id}', 'inconnu-1')
        self.assertEqual(r.data['actes'], {f'examen-{self.examen.id}': 'deja_paye', 'inconnu-1': 'ignore'})

    def test_urgence_soins_d_abord_sans_paiement(self, _f):
        Visite.objects.filter(pk=self.visite.pk).update(
            mode_urgence=True, reglages=dict(DEFAUTS, **{'urgences.paiement': 'soins_d_abord'}))
        r = self.client.post(f'{URL}/examens/{self.examen.id}/prelevement/', {}, format='json', **entetes('Laborantin'))
        self.assertNotEqual(r.status_code, 402)


@patch('core.permissions.functional_service_cache.get', return_value=True)
class SortieEtOrdreTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(nom="Owona", prenom="Grace", sexe="F", date_naissance="1993-03-03",
                                              statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-ACT-2")

    def visite(self, **kw):
        kw.setdefault('reglages', dict(DEFAUTS))
        kw.setdefault('service_id', SERVICE)
        return Visite.objects.create(patient=self.patient, motif_visite="Toux", **kw)

    def sortir(self, v):
        return self.client.patch(f'{URL}/visites/{v.id}/', {'statut': 'TERMINE'}, format='json', **entetes('Receptionniste'))

    def test_sortie_autorisee_avec_reste_du_annonce(self, _f):
        v = self.visite()
        r = self.sortir(v)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['reste_du'], ['la consultation'])

    def test_sortie_refusee_si_l_etablissement_l_exige(self, _f):
        v = self.visite(reglages=dict(DEFAUTS, **{'sortie.solde_exige': True}))
        r = self.sortir(v)
        self.assertEqual((r.status_code, r.data['code']), (402, 'FRAIS_RESTANT_DUS'))

    def test_fin_des_soins_puis_attente_de_sortie(self, _f):
        v = self.visite(paiement_valide=True)
        r = self.client.post(f'{URL}/visites/{v.id}/terminer-soins/', {}, format='json', **entetes('Medecin'))
        self.assertEqual(r.data['etape_parcours'], 'EN_ATTENTE_SORTIE')

    def test_infirmier_attend_la_caisse_par_defaut(self, _f):
        v = self.visite()
        # Tant que la caisse n'a pas encaissé, la visite reste cachée à l'infirmier.
        r = self.client.post(f'{URL}/visites/{v.id}/prendre-en-charge/', {}, format='json', **entetes('Infirmiere'))
        self.assertEqual(r.status_code, 404)
        liste = self.client.get(f'{URL}/visites/', **entetes('Infirmiere')).data
        ids = [x['id'] for x in (liste.get('results', liste) if isinstance(liste, dict) else liste)]
        self.assertNotIn(str(v.id), ids)

    def test_infirmier_d_abord_si_l_etablissement_le_regle(self, _f):
        v = self.visite(reglages=dict(DEFAUTS, **{'parcours.ordre': 'parametres_puis_paiement'}))
        r = self.client.post(f'{URL}/visites/{v.id}/prendre-en-charge/', {}, format='json', **entetes('Infirmiere'))
        self.assertEqual(r.status_code, 200, r.content)

    def test_passer_sans_caisse_reserve_a_l_urgence(self, _f):
        v = self.visite()
        r = self.client.post(f'{URL}/visites/{v.id}/passer-sans-caisse/', {}, format='json', **entetes('Receptionniste'))
        self.assertEqual((r.status_code, r.data['code']), (400, 'CAISSE_OBLIGATOIRE'))

    def test_une_seule_hospitalisation_active(self, _f):
        v = self.visite(paiement_valide=True)
        Hospitalisation.objects.create(patient=self.patient, visite=v, motif="Surveillance",
                                       statut=StatutHospitalisation.EN_ATTENTE_LIT)
        r = self.client.post(f'{URL}/visites/{v.id}/hospitalisations/', {'motif': 'Encore'}, format='json',
                             **entetes('Medecin'))
        self.assertEqual((r.status_code, r.data['code']), (400, 'HOSPITALISATION_EN_COURS'))


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
@patch('core.permissions.functional_service_cache.get', return_value=True)
class DelivranceEtStockTests(DansUnEtablissementMixin, APITestCase):
    """La délivrance fait baisser le stock de la pharmacie, par le serveur (PHA-4, PHA-6, PHA-7)."""

    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(nom="Menga", prenom="Ines", sexe="F", date_naissance="1990-09-09",
                                              statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-ACT-3")

    def medicament(self, fournis_par='pharmacie'):
        v = Visite.objects.create(patient=self.patient, motif_visite="Toux", service_id=SERVICE, paiement_valide=True,
                                  reglages=dict(DEFAUTS, **{'produits.fournis_par': fournis_par}))
        c = Consultation.objects.create(visite=v, patient=self.patient, motif="Toux")
        return MedicamentPrescrit.objects.create(consultation=c, nom="Paracétamol 500mg", quantite="2 boîtes",
                                                 type_medicament="comprimé", posologie="3/j", paiement_valide=True)

    def delivrer(self, med):
        return self.client.post(f'{URL}/prescriptions/{med.id}/delivrer/', {'quantite_delivree': 2}, format='json',
                                **entetes('Pharmacien'))

    def test_la_vente_est_enregistree_avant_la_delivrance(self, _f):
        from core.interne.client import ReponseInterne
        med = self.medicament()
        with patch('core.interne.client.appeler', return_value=ReponseInterne(True, 201, {'stock_restant': 8})) as appel:
            r = self.delivrer(med)
        self.assertIn(r.status_code, (200, 201), r.content)
        corps = appel.call_args.kwargs['donnees']
        self.assertEqual((corps['reference'], corps['quantite']), (str(med.id), 2))
        med.refresh_from_db()
        self.assertEqual(med.statut, 'DELIVREE')

    def test_stock_insuffisant_refuse(self, _f):
        from core.interne.client import ReponseInterne
        med = self.medicament()
        with patch('core.interne.client.appeler', return_value=ReponseInterne(False, 409, erreur='stock')):
            r = self.delivrer(med)
        self.assertEqual((r.status_code, r.data['code']), (409, 'STOCK_INSUFFISANT'))
        med.refresh_from_db()
        self.assertNotEqual(med.statut, 'DELIVREE')

    def test_produit_apporte_par_la_famille(self, _f):
        med = self.medicament(fournis_par='famille')
        with patch('core.interne.client.appeler') as appel:
            r = self.delivrer(med)
        appel.assert_not_called()
        self.assertIn(r.status_code, (200, 201), r.content)

    def test_la_quantite_remise_sort_du_stock(self, _f):
        """Une boîte remise sur deux prescrites : une seule sort du stock."""
        from core.interne.client import ReponseInterne
        med = self.medicament()
        with patch('core.interne.client.appeler', return_value=ReponseInterne(True, 201, {})) as appel:
            for invalide in ('0', '-1', '1,5', 'abc'):
                r = self.poster(f'prescriptions/{med.id}/delivrer', {'quantite_delivree': invalide})
                self.assertEqual((r.status_code, r.data['code']), (400, 'QUANTITE_INVALIDE'), invalide)
            appel.assert_not_called()
            r = self.poster(f'prescriptions/{med.id}/delivrer', {'quantite_delivree': '1 boîte'})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(appel.call_args.kwargs['donnees']['quantite'], 1)

    def poster(self, chemin, donnees, role='Pharmacien'):
        return self.client.post(f'{URL}/{chemin}/', donnees, format='json', **entetes(role))

    def test_seul_le_pharmacien_delivre(self, _f):
        med = self.medicament(fournis_par='famille')
        for role in ('Receptionniste', 'Medecin', 'Infirmier', 'Admin'):
            r = self.poster(f'prescriptions/{med.id}/delivrer', {'quantite_delivree': '1'}, role)
            self.assertEqual((r.status_code, r.data['code']), (403, 'ROLE_NON_AUTORISE'), role)
        med.refresh_from_db()
        self.assertNotEqual(med.statut, 'DELIVREE')

    def test_la_seconde_adresse_a_les_memes_controles(self, _f):
        from core.interne.client import ReponseInterne
        med = self.medicament()
        corps = {'medicament': str(med.id), 'pharmacien_id': '00000000-0000-0000-0000-0000000000a1',
                 'quantite_delivree': '1'}
        self.assertEqual(self.poster('pharmacie/delivrances', corps, 'Receptionniste').status_code, 403)
        MedicamentPrescrit.objects.filter(pk=med.pk).update(paiement_valide=False)
        self.assertEqual(self.poster('pharmacie/delivrances', corps).status_code, 402)
        MedicamentPrescrit.objects.filter(pk=med.pk).update(paiement_valide=True)
        with patch('core.interne.client.appeler', return_value=ReponseInterne(False, 409)):
            self.assertEqual(self.poster('pharmacie/delivrances', corps).data['code'], 'STOCK_INSUFFISANT')
        med.refresh_from_db()
        self.assertEqual((med.statut, med.delivrances.count()), ('EN_ATTENTE', 0))
        with patch('core.interne.client.appeler', return_value=ReponseInterne(True, 201, {})) as appel:
            r = self.poster('pharmacie/delivrances', corps)
        self.assertEqual(r.status_code, 201, r.content)
        appel.assert_called_once()
        url = f"{URL}/pharmacie/delivrances/{r.data['id']}/"
        self.assertEqual(self.client.delete(url, **entetes('Pharmacien')).status_code, 405)

    def test_l_etat_delivree_ne_se_force_pas(self, _f):
        med = self.medicament()
        def modifier(statut):
            return self.client.patch(f'{URL}/prescriptions/{med.id}/', {'statut': statut}, format='json',
                                     **entetes('Pharmacien')).status_code
        self.assertEqual(modifier('VALIDEE'), 200)
        self.assertEqual(modifier('DELIVREE'), 400)
        MedicamentPrescrit.objects.filter(pk=med.pk).update(statut='DELIVREE')
        self.assertEqual(modifier('EN_ATTENTE'), 400)


@patch('core.permissions.functional_service_cache.get', return_value=True)
class AllergieAlaPrescriptionTests(DansUnEtablissementMixin, APITestCase):
    """Le serveur demande une confirmation quand le patient est allergique (CON-3)."""

    def setUp(self):
        super().setUp()
        from patient_informations.models import Allergie
        self.patient = Patient.objects.create(nom="Fouda", prenom="Alain", sexe="M", date_naissance="1980-01-01",
                                              statut_matrimonial="MARIE", numero_securite_sociale="SSN-ALL-1")
        Allergie.objects.create(patient=self.patient, declencheur="Pénicilline", manifestation="Urticaire")
        v = Visite.objects.create(patient=self.patient, motif_visite="Angine", service_id=SERVICE,
                                  paiement_valide=True, reglages=dict(DEFAUTS))
        self.consultation = Consultation.objects.create(visite=v, patient=self.patient, motif="Angine")

    def prescrire(self, nom, chemin=None, **autres):
        chemin = chemin or f'consultations/{self.consultation.id}/prescriptions'
        return self.client.post(f'{URL}/{chemin}/', dict(nom=nom, quantite='1', type_medicament='comprimé',
                                                          posologie='3/j', **autres),
                                format='json', **entetes('Medecin'))

    def test_confirmation_exigee(self, _f):
        for nom in ('Penicilline V', 'AMOXICILLINE 500mg'):
            r = self.prescrire(nom)
            self.assertEqual((r.status_code, r.data['code']), (409, 'ALLERGIE_CONNUE'), nom)
            self.assertEqual(r.json()['allergies'], [{'declencheur': 'Pénicilline', 'manifestation': 'Urticaire'}])
        r = self.prescrire('Amoxicilline', 'prescriptions', consultation=str(self.consultation.id))
        self.assertEqual(r.status_code, 405)  # l'adresse générique ne crée plus de prescription
        self.assertEqual(MedicamentPrescrit.objects.count(), 0)
        r = self.prescrire('Amoxicilline', confirmer_allergie=True)
        self.assertEqual(r.status_code, 201, r.content)

    def test_autre_medicament_et_changement_de_nom(self, _f):
        r = self.prescrire('Paracétamol')
        self.assertEqual(r.status_code, 201, r.content)
        r = self.client.patch(f"{URL}/prescriptions/{r.data['id']}/", {'nom': 'Augmentin'}, format='json',
                              **entetes('Medecin'))
        self.assertEqual(r.status_code, 409)
