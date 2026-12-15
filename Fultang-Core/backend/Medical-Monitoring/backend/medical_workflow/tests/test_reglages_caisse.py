"""Lot 2 des réglages de l'Axe 1, côté suivi médical : carnet, actes infirmiers facturés, examens payés plus tard."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from core.interne.parametres import DEFAUTS
from medical_workflow.models import Consultation, Examen, SoinAdministre, Visite
from medical_workflow.views import actes_impayes_visite
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST

JETON = 'jeton-interne-test'
URL = '/api/medical-monitoring'
SERVICE = 9


def entetes(role):
    return dict(HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID='00000000-0000-0000-0000-0000000000c1',
                HTTP_X_USER_ROLES=role, HTTP_X_USER_SERVICE_ID=str(SERVICE))


def config(**valeurs):
    return {"version": 3, "valeurs": dict(DEFAUTS, **{k.replace('__', '.'): v for k, v in valeurs.items()}),
            "surcharges": {}, "source": "etablissement"}


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN=JETON)
@patch('core.permissions.functional_service_cache.get', return_value=True)
class ReglagesCaisseCoteMedicalTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(nom="Eyenga", prenom="Paul", sexe="M", date_naissance="1980-02-02",
                                              statut_matrimonial="MARIE", numero_securite_sociale="SSN-CAI-1")

    def ouvrir(self, conf):
        with patch("core.interne.parametres.en_vigueur", return_value=conf):
            r = self.client.post(f"{URL}/visites/", {"patient": str(self.patient.pk), "motif_visite": "Fièvre",
                                                     "service_id": SERVICE}, format="json", **entetes("Receptionniste"))
        self.assertEqual(r.status_code, 201, r.content)
        return Visite.objects.get(pk=r.data["id"])

    def confirmer(self, *actes):
        return self.client.post(f'{URL}/internal/actes/paiement-confirme/',
                                {'quittance_id': 'q-9', 'prestations': list(actes)}, format='json',
                                HTTP_X_INTERNAL_SERVICE_TOKEN=JETON, HTTP_X_TENANT_ID=ETABLISSEMENT_TEST)

    # ------------------------------------------------------------ carnet
    def test_carnet_du_a_la_premiere_visite_seulement(self, _f):
        v = self.ouvrir(config(patient__carnet=1000))
        self.assertEqual(v.carnet_montant, 1000)
        self.assertIn('le carnet', actes_impayes_visite(v))
        self.assertEqual(self.confirmer(f'carnet-{v.id}').data['actes'][f'carnet-{v.id}'], 'paye')
        v.refresh_from_db()
        self.assertTrue(v.carnet_paye)
        self.assertNotIn('le carnet', actes_impayes_visite(v))
        Visite.objects.filter(pk=v.pk).update(statut='TERMINE')
        self.assertEqual(self.ouvrir(config(patient__carnet=1000)).carnet_montant, 0)

    def test_sans_carnet(self, _f):
        self.assertEqual(self.ouvrir(config()).carnet_montant, 0)

    # ------------------------------------------------------------ actes infirmiers
    def soigner(self, visite_explicite=None):
        corps = {"responsible_person_id": "00000000-0000-0000-0000-0000000000c2", "motif": "Plaie",
                 "type_soin": "PANSEMENT", "nom": "Pansement simple"}
        if visite_explicite:
            corps["visite"] = str(visite_explicite.id)
        r = self.client.post(f"{URL}/patients/{self.patient.pk}/soins/", corps, format="json", **entetes("Infirmiere"))
        self.assertEqual(r.status_code, 201, r.content)
        return SoinAdministre.objects.get(pk=r.data["id"])

    def test_soin_facture_selon_le_reglage_et_rattache_a_la_visite(self, _f):
        v = self.ouvrir(config(soins__actes_factures=True))
        soin = self.soigner()
        self.assertEqual(soin.visite_id, v.id)
        self.assertTrue(soin.facture)
        self.assertIn('le soin « Pansement simple »', actes_impayes_visite(v))
        r = self.client.get(f"{URL}/visites/{v.id}/", **entetes("Receptionniste"))
        self.assertEqual([s['nom'] for s in r.data['soins_factures']], ['Pansement simple'])
        self.assertEqual(self.confirmer(f'soin-{soin.id}').data['actes'][f'soin-{soin.id}'], 'paye')
        self.assertEqual(actes_impayes_visite(v), ['la consultation'])

    def test_soin_non_facture(self, _f):
        v = self.ouvrir(config(soins__actes_factures=False))
        self.assertFalse(self.soigner().facture)
        self.assertNotIn('Pansement', ' '.join(actes_impayes_visite(v)))

    # ------------------------------------------------------------ examens payés plus tard
    def examen(self, **reglages):
        v = Visite.objects.create(patient=self.patient, motif_visite="Bilan", service_id=SERVICE, paiement_valide=True,
                                  reglages=dict(DEFAUTS, **{k.replace('__', '.'): x for k, x in reglages.items()}))
        c = Consultation.objects.create(visite=v, patient=self.patient, motif="Bilan")
        return Examen.objects.create(consultation=c, nom="NFS")

    def test_examen_paye_plus_tard(self, _f):
        attendu = self.examen()
        r = self.client.post(f'{URL}/examens/{attendu.id}/prelevement/', {}, format='json', **entetes('Laborantin'))
        self.assertEqual(r.status_code, 402)
        differe = self.examen(examens__paiement_differe=True)
        r = self.client.post(f'{URL}/examens/{differe.id}/prelevement/',
                             {'type_prelevement': 'SANG', 'laborantin_id': '00000000-0000-0000-0000-000000000000'},
                             format='json', **entetes('Laborantin'))
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn("l'examen « NFS »", actes_impayes_visite(differe.consultation.visite))


@patch('core.permissions.functional_service_cache.get', return_value=True)
class TicketDuJourTests(DansUnEtablissementMixin, APITestCase):
    """Réglage « accueil.ticket_file » : ticket numéroté du jour avant la caisse."""

    def setUp(self):
        super().setUp()
        self.patients = [Patient.objects.create(nom=f"Ticket{i}", sexe="F", date_naissance="1990-01-01",
                                                statut_matrimonial="CELIBATAIRE", numero_securite_sociale=f"SSN-TIC-{i}")
                         for i in range(3)]

    def ouvrir(self, patient, conf, urgence=False):
        with patch("core.interne.parametres.en_vigueur", return_value=conf):
            r = self.client.post(f"{URL}/visites/", {"patient": str(patient.pk), "motif_visite": "Fièvre",
                                                     "mode_urgence": urgence}, format="json", **entetes("Receptionniste"))
        self.assertEqual(r.status_code, 201, r.content)
        return r.data

    def test_tickets_numerotes_dans_l_ordre(self, _f):
        conf = config(accueil__ticket_file=True)
        self.assertEqual([self.ouvrir(p, conf)['ticket_numero'] for p in self.patients[:2]], [1, 2])

    def test_pas_de_ticket_en_urgence_ni_sans_le_reglage(self, _f):
        self.assertIsNone(self.ouvrir(self.patients[0], config(accueil__ticket_file=True), urgence=True)['ticket_numero'])
        self.assertIsNone(self.ouvrir(self.patients[1], config())['ticket_numero'])
