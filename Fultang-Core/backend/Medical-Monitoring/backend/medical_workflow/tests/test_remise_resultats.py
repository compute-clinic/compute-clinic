"""Remise des résultats au patient selon les réglages de l'Axe 1 (« resultats.remise_externe » et « .remise_hospitalise »)."""
from unittest.mock import patch

from rest_framework.test import APITestCase

from core.interne.parametres import DEFAUTS
from medical_workflow.models import Consultation, Examen, Hospitalisation, Visite
from medical_workflow.models.choices import StatutExamen, StatutHospitalisation
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST

SERVICE = 9


def entetes(role):
    return dict(HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID='00000000-0000-0000-0000-0000000000b1',
                HTTP_X_USER_ROLES=role, HTTP_X_USER_SERVICE_ID=str(SERVICE))


@patch('core.permissions.functional_service_cache.get', return_value=True)
class RemiseDesResultatsTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(nom="Abena", prenom="Rose", sexe="F", date_naissance="1991-01-01",
                                              statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-RES-1")

    def examen(self, paye=True, urgence=False, **reglages):
        visite = Visite.objects.create(patient=self.patient, motif_visite="Bilan", service_id=SERVICE,
                                       paiement_valide=True, mode_urgence=urgence,
                                       reglages=dict(DEFAUTS, **{k.replace('__', '.'): v for k, v in reglages.items()}))
        consultation = Consultation.objects.create(visite=visite, patient=self.patient, motif="Bilan")
        return Examen.objects.create(consultation=consultation, nom="NFS", statut=StatutExamen.VALIDE,
                                     paiement_valide=paye)

    def remettre(self, examen, role='Laborantin'):
        return self.client.post(f'/api/medical-monitoring/examens/{examen.id}/remettre-au-patient/', {},
                                format='json', **entetes(role))

    def test_au_laboratoire_sur_presentation_du_recu(self, _f):
        self.assertEqual(self.remettre(self.examen(paye=False)).status_code, 402)
        examen = self.examen(paye=True)
        r = self.remettre(examen)
        self.assertEqual(r.status_code, 200, r.data)
        examen.refresh_from_db()
        self.assertIsNotNone(examen.remis_au_patient_le)

    def test_au_laboratoire_sans_recu(self, _f):
        self.assertEqual(self.remettre(self.examen(paye=False, resultats__remise_externe='laboratoire')).status_code, 200)

    def test_remis_par_le_medecin_seulement(self, _f):
        examen = self.examen(resultats__remise_externe='medecin')
        self.assertEqual(self.remettre(examen).status_code, 403)
        self.assertEqual(self.remettre(examen, role='Medecin').status_code, 200)

    def test_patient_hospitalise_resultats_au_medecin_seulement(self, _f):
        examen = self.examen()
        Hospitalisation.objects.create(patient=self.patient, visite=examen.consultation.visite,
                                       statut=StatutHospitalisation.EN_COURS)
        r = self.remettre(examen)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data['code'], 'RESULTATS_MEDECIN_SEULEMENT')

    def test_urgence_resultats_au_patient_si_l_etablissement_le_permet(self, _f):
        self.assertEqual(self.remettre(self.examen(urgence=True)).status_code, 403)
        self.assertEqual(self.remettre(self.examen(urgence=True, resultats__remise_hospitalise='patient')).status_code, 200)

    def test_resultats_non_valides(self, _f):
        examen = self.examen()
        Examen.objects.filter(pk=examen.pk).update(statut=StatutExamen.REALISE)
        self.assertEqual(self.remettre(examen).status_code, 400)

    def test_autre_role_refuse(self, _f):
        self.assertEqual(self.remettre(self.examen(), role='Receptionniste').status_code, 403)
