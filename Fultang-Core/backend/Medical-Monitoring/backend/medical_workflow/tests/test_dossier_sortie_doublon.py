"""Dossier complet (DOS-A1), paiement expiré (TRI-1), sortie par l'accueil (CLO-2), doublons (ACC-3)."""
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from core.interne.parametres import DEFAUTS
from medical_workflow.models import Consultation, Visite
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST
from .test_paiement_par_acte import JETON, SERVICE, URL, entetes


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
@patch('core.permissions.functional_service_cache.get', return_value=True)
class ParcoursTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.n = 0
        self.patient = self.creer_patient("Ateba")

    def creer_patient(self, nom, **champs):
        self.n += 1
        return Patient.objects.create(**dict(dict(
            nom=nom, prenom="Carine", sexe="F", date_naissance="1990-01-01", statut_matrimonial="MARIE",
            numero_securite_sociale=f"SSN-DOS-{self.n}"), **champs))

    def visite(self, patient=None, **champs):
        reglages = dict(DEFAUTS, **{'parcours.ordre': 'paiement_puis_parametres', 'consultation.validite': 1,
                                    'sortie.solde_exige': champs.pop('solde_exige', False)})
        champs = dict(dict(service_id=SERVICE, paiement_valide=True, date_paiement=timezone.now()), **champs)
        return Visite.objects.create(patient=patient or self.patient, motif_visite="Fièvre", reglages=reglages,
                                     **champs)

    def lister(self, role, ressource='visites', **filtres):
        r = self.client.get(f'{URL}/{ressource}/', filtres, **entetes(role))
        self.assertEqual(r.status_code, 200, r.content)
        donnees = r.json()
        return {e['id'] for e in (donnees['results'] if isinstance(donnees, dict) else donnees)}

    # ------------------------------------------------------------ DOS-A1
    def test_dossier_complet_pour_le_patient_suivi(self, _f):
        ici = self.visite()
        ailleurs = self.visite(service_id=77, statut='TERMINE')
        sans_service = self.visite(service_id=None, statut='TERMINE')
        impayee = self.visite(service_id=77, paiement_valide=False, date_paiement=None)
        c = Consultation.objects.create(visite=ailleurs, patient=self.patient, motif="Suivi")
        toutes = {str(v.id) for v in (ici, ailleurs, sans_service)}
        for role in ('Medecin', 'Infirmier'):
            self.assertEqual(self.lister(role, patient=str(self.patient.id)), toutes, role)
            self.assertNotIn(str(impayee.id), self.lister(role, patient=str(self.patient.id)))
            for filtre in ({'visite': str(ailleurs.id)}, {'patient': str(self.patient.id)}):
                self.assertEqual(self.lister(role, 'consultations', **filtre), {str(c.id)}, role)
            # Hors du dossier, la salle d'attente reste celle du service, et on n'agit pas ailleurs.
            self.assertNotIn(str(ailleurs.id), self.lister(role))
            r = self.client.patch(f'{URL}/visites/{ailleurs.id}/', {'motif_visite': 'x'}, format='json',
                                  **entetes(role))
            self.assertEqual(r.status_code, 404)

    def test_dossier_ferme_pour_un_patient_non_suivi(self, _f):
        v = self.visite(service_id=77)
        Consultation.objects.create(visite=v, patient=self.patient, motif="Suivi")
        for role in ('Medecin', 'Infirmier'):
            self.assertEqual(self.lister(role, patient=str(self.patient.id)), set())
            self.assertEqual(self.lister(role, 'consultations', visite=str(v.id)), set())

    # ------------------------------------------------------------ TRI-1
    def payer(self, visite, quittance):
        return self.client.post(f'{URL}/internal/actes/paiement-confirme/',
                                {'quittance_id': quittance, 'prestations': [f'visite-{visite.id}']}, format='json',
                                HTTP_X_INTERNAL_SERVICE_TOKEN=JETON, HTTP_X_TENANT_ID=ETABLISSEMENT_TEST
                                ).data['actes'][f'visite-{visite.id}']

    def test_paiement_expire_quitte_la_file_puis_revient_une_fois_renouvele(self, _f):
        v = self.visite(date_paiement=timezone.now() - timedelta(days=3), quittance_id='q-1')
        a_jour = self.visite(self.creer_patient("Belle"))
        file = dict(statut='EN_COURS', parametres_complets='false')
        self.assertEqual(self.lister('Infirmier', **file), {str(a_jour.id)})
        self.assertIn(str(v.id), self.lister('Receptionniste', statut='EN_COURS'))
        # La même quittance renvoyée ne prolonge rien ; une nouvelle quittance renouvelle.
        self.assertEqual(self.payer(v, 'q-1'), 'deja_paye')
        self.assertNotIn(str(v.id), self.lister('Infirmier', **file))
        self.assertEqual(self.payer(v, 'q-2'), 'renouvele')
        self.assertIn(str(v.id), self.lister('Infirmier', **file))
        self.assertEqual(self.payer(v, 'q-3'), 'deja_paye')
        v.refresh_from_db()
        self.assertEqual(v.quittance_id, 'q-2')

    # ------------------------------------------------------------ CLO-2
    def test_reste_du_connu_avant_la_sortie(self, _f):
        for exige in (False, True):
            v = self.visite(self.creer_patient(f"Essomba{exige}"), paiement_valide=False, date_paiement=None,
                            solde_exige=exige)
            r = self.client.get(f'{URL}/visites/{v.id}/reste-du/', **entetes('Receptionniste'))
            self.assertEqual(r.json(), {'reste_du': ['la consultation'], 'sortie_bloquee': exige})
            v.refresh_from_db()
            self.assertEqual(v.statut, 'EN_COURS')
        r = self.client.get(f'{URL}/visites/{self.visite().id}/reste-du/', **entetes('Receptionniste'))
        self.assertEqual(r.json(), {'reste_du': [], 'sortie_bloquee': False})

    def modifier(self, visite, role, **champs):
        return self.client.patch(f'{URL}/visites/{visite.id}/', champs, format='json', **entetes(role))

    def test_seul_l_accueil_cloture(self, _f):
        v = self.visite()
        for role in ('Medecin', 'Infirmier', 'Pharmacien', 'Caissier'):
            for statut in ('TERMINE', 'ANNULE'):
                r = self.modifier(v, role, statut=statut)
                self.assertEqual((r.status_code, r.data['code']), (403, 'ROLE_NON_AUTORISE'), role)
        # PUT suit les mêmes règles que PATCH.
        r = self.client.put(f'{URL}/visites/{v.id}/', {'statut': 'TERMINE', 'motif_visite': 'x'}, format='json',
                            **entetes('Medecin'))
        self.assertEqual(r.status_code, 403)
        v.refresh_from_db()
        self.assertEqual(v.statut, 'EN_COURS')
        self.assertEqual(self.modifier(v, 'Receptionniste', statut='TERMINE').status_code, 200)
        r = self.modifier(v, 'Receptionniste', statut='EN_COURS')
        self.assertEqual((r.status_code, r.data['code']), (409, 'VISITE_CLOSE'))

    def test_annuler_ne_contourne_pas_le_solde(self, _f):
        v = self.visite(paiement_valide=False, date_paiement=None, solde_exige=True)
        for statut in ('TERMINE', 'ANNULE'):
            r = self.modifier(v, 'Receptionniste', statut=statut)
            self.assertEqual((r.status_code, r.data['code']), (402, 'FRAIS_RESTANT_DUS'))

    def test_le_paiement_ne_se_contourne_pas_par_une_modification(self, _f):
        v = self.visite(paiement_valide=False, date_paiement=None)
        for champs in ({'paiement_requis': False}, {'mode_urgence': True}, {'parametres_complets': True}):
            r = self.modifier(v, 'Receptionniste', **champs)
            self.assertEqual((r.status_code, r.data['code']), (400, 'CHAMP_PROTEGE'), champs)
        r = self.client.delete(f'{URL}/visites/{v.id}/', **entetes('Receptionniste'))
        self.assertEqual(r.status_code, 405)
        self.assertTrue(Visite.objects.filter(pk=v.pk, paiement_requis=True).exists())
        self.assertEqual(self.modifier(v, 'Receptionniste', motif_visite='Toux').status_code, 200)

    def test_produit_de_la_famille_non_du_en_urgence(self, _f):
        from core.interne.client import ReponseInterne
        for fournis_par, reponse, attendu in (
                ('famille', None, []),
                ('les_deux', ReponseInterne(False, 404), []),
                ('pharmacie', ReponseInterne(True, 201, {}), ['le médicament « Sérum »'])):
            v = self.visite(self.creer_patient(f"Mbarga{fournis_par}"), mode_urgence=True)
            v.reglages.update({'produits.fournis_par': fournis_par, 'urgences.paiement': 'soins_d_abord'})
            v.save()
            c = Consultation.objects.create(visite=v, patient=v.patient, motif="Choc")
            med = c.prescriptions.create(nom="Sérum", quantite="1", type_medicament="perfusion", posologie="1")
            with patch('core.interne.client.appeler', return_value=reponse):
                r = self.client.post(f'{URL}/prescriptions/{med.id}/delivrer/', {'quantite_delivree': '1'},
                                     format='json', **entetes('Pharmacien'))
            self.assertEqual(r.status_code, 201, r.content)
            r = self.client.get(f'{URL}/visites/{v.id}/reste-du/', **entetes('Receptionniste'))
            self.assertEqual(r.json()['reste_du'], attendu, fournis_par)

    # ------------------------------------------------------------ Visite sans service ni médecin
    def test_visite_sans_service_ni_medecin_vue_puis_prise_par_un_medecin(self, _f):
        v = self.visite(service_id=None, parametres_complets=True)
        close = self.visite(self.creer_patient("Close"), service_id=None, statut='TERMINE')
        impayee = self.visite(self.creer_patient("Impayee"), service_id=None, paiement_valide=False, date_paiement=None)
        confrere = self.visite(self.creer_patient("Confrere"), service_id=None,
                               medecin_oriente_id='00000000-0000-0000-0000-0000000000b2')
        vues = self.lister('Medecin')
        self.assertIn(str(v.id), vues)
        for cachee in (close, impayee, confrere):
            self.assertNotIn(str(cachee.id), vues)
        # Une visite close sans service n'ouvre pas le dossier du patient.
        self.assertEqual(self.lister('Medecin', patient=str(close.patient_id)), set())
        r = self.client.post(f'{URL}/visites/{v.id}/consultations/', {'motif': 'Fièvre'}, format='json',
                             **entetes('Medecin'))
        self.assertEqual(r.status_code, 201, r.content)
        v.refresh_from_db()
        self.assertEqual((str(v.medecin_oriente_id)[-2:], v.service_id), ('a1', SERVICE))
        autre = dict(entetes('Medecin', '00000000-0000-0000-0000-0000000000b2'), HTTP_X_USER_SERVICE_ID='77')
        self.assertEqual(self.client.get(f'{URL}/visites/{v.id}/', **autre).status_code, 404)

    def test_le_service_de_l_accueil_n_est_pas_celui_du_patient(self, _f):
        fiche = {'id': 'x', 'nom': 'Kengne', 'prenom': 'Alain', 'service': 12, 'service_nom': 'Médecine'}
        for medecin, service in ((None, None), ('00000000-0000-0000-0000-0000000000b2', 12)):
            corps = {'patient': str(self.creer_patient(f"Accueil{service}").id), 'motif_visite': 'Toux'}
            if medecin:
                corps['medecin_oriente_id'] = medecin
            with patch('medical_workflow.personnel_names.agent', return_value=fiche):
                r = self.client.post(f'{URL}/visites/', corps, format='json', **entetes('Receptionniste'))
            self.assertEqual(r.status_code, 201, r.content)
            self.assertEqual(r.data['service_id'], service)

    # ------------------------------------------------------------ ACC-3
    def inscrire(self, nom, **champs):
        return self.client.post(f'{URL}/patients/', dict(nom=nom, prenom='Cécile', sexe='F',
                                                         statut_matrimonial='CELIBATAIRE', **champs),
                                format='json', **entetes('Receptionniste'))

    def test_doublon_sans_date_de_naissance(self, _f):
        self.assertEqual(self.inscrire('Edoa').status_code, 201)
        for champs in ({}, {'date_naissance': '1990-02-02'}):
            r = self.inscrire('EDOA ', **champs)
            self.assertEqual((r.status_code, r.data['code']), (409, 'DOSSIER_PROBABLE'))
        r = self.inscrire('Edoa', date_naissance='1990-02-02', confirmer_doublon=True)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn('confirmer_doublon', r.data)

    def test_meme_date_refuse_et_dates_differentes_acceptees(self, _f):
        self.assertEqual(self.inscrire('Edoa', date_naissance='1990-02-02').status_code, 201)
        r = self.inscrire('Edoa', date_naissance='1990-02-02', confirmer_doublon=True)
        self.assertEqual((r.status_code, str(r.data['code'][0])), (400, 'DOSSIER_EXISTANT'))
        self.assertEqual(self.inscrire('Edoa', date_naissance='2001-03-03').status_code, 201)
        self.assertEqual(self.inscrire('Edoa').status_code, 409)
