"""Lot 1 des réglages de l'Axe 1 : paramètres, jours de consultation et rendez-vous obligatoire."""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from core.interne.parametres import DEFAUTS
from medical_workflow.models import Visite
from medical_workflow.regles_parcours import JOURS
from patient.models.patient import Patient
from patient_informations.models import RendezVous

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST

MEDECIN = "4b0c6d1e-1111-2222-3333-444455556666"
GENERALISTE = {"id": MEDECIN, "nom": "Kengne", "prenom": "Paul", "specialite": "", "poste": "medecin"}
SPECIALISTE = dict(GENERALISTE, nom="Dupont", specialite="Chirurgie cardiaque")
ENTETES = dict(HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID="r1", HTTP_X_USER_ROLES="Receptionniste")
AUJOURD_HUI = JOURS[timezone.localdate().weekday()]


def config(surcharges=None, **valeurs):
    v = dict(DEFAUTS)
    v.update({k.replace("__", "."): x for k, x in valeurs.items()})
    return {"version": 7, "valeurs": v, "surcharges": surcharges or {}, "source": "etablissement"}


class ReglesDuParcoursTests(DansUnEtablissementMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Ndzi", sexe="M", date_naissance="1988-07-07",
            statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-PARC-1",
        )

    def ouvrir(self, conf, fiche=GENERALISTE, urgence=False, medecin=MEDECIN):
        corps = {"patient": str(self.patient.pk), "motif_visite": "Consultation", "mode_urgence": urgence}
        if medecin:
            corps["medecin_oriente_id"] = medecin
        with patch("core.interne.parametres.en_vigueur", return_value=conf), \
                patch("medical_workflow.personnel_names.agent", return_value=fiche):
            return self.client.post("/api/medical-monitoring/visites/", corps, format="json", **ENTETES)

    def visite(self, r):
        self.assertEqual(r.status_code, 201, r.content)
        return Visite.objects.get(pk=r.data["id"])

    # ------------------------------------------------------------ prise des paramètres
    def test_par_defaut_les_parametres_sont_pris(self):
        v = self.visite(self.ouvrir(config()))
        self.assertFalse(v.parametres_dispenses)
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_CAISSE")
        v.paiement_valide, v.date_paiement = True, timezone.now()
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_INFIRMIER")

    def test_jamais_la_visite_va_du_paiement_au_medecin(self):
        v = self.visite(self.ouvrir(config(parametres__regle="jamais")))
        self.assertTrue(v.parametres_dispenses)
        self.assertTrue(v.parametres_complets)
        v.paiement_valide, v.date_paiement = True, timezone.now()
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_MEDECIN")

    def test_selon_le_type_de_consultation(self):
        conf = config(parametres__regle="par_type_consultation")
        self.assertTrue(self.visite(self.ouvrir(conf, fiche=SPECIALISTE)).parametres_dispenses)
        Visite.objects.update(statut="TERMINE")
        self.assertFalse(self.visite(self.ouvrir(conf, fiche=GENERALISTE)).parametres_dispenses)

    def test_valeur_propre_au_medecin(self):
        surcharges = {"praticien": {MEDECIN: {"libelle": "Dr Kengne", "valeurs": {"parametres.regle": "jamais"}}}}
        conf = config(surcharges=surcharges, parametres__regle="selon_medecin")
        v = self.visite(self.ouvrir(conf))
        self.assertTrue(v.parametres_dispenses)
        self.assertEqual(v.reglages_surcharges, surcharges)
        Visite.objects.update(statut="TERMINE")
        autre = self.visite(self.ouvrir(conf, medecin="4b0c6d1e-1111-2222-3333-777788889999"))
        self.assertFalse(autre.parametres_dispenses)

    def test_en_urgence_les_parametres_sont_toujours_pris(self):
        v = self.visite(self.ouvrir(config(parametres__regle="jamais"), urgence=True))
        self.assertFalse(v.parametres_dispenses)

    # ------------------------------------------------------------ jours de consultation
    def test_medecin_qui_ne_consulte_pas_aujourd_hui(self):
        autres_jours = [j for j in JOURS if j != AUJOURD_HUI]
        surcharges = {"praticien": {MEDECIN: {"libelle": "Dr Kengne", "valeurs": {"planning.jours_medecin": autres_jours}}}}
        r = self.ouvrir(config(surcharges=surcharges))
        self.assertEqual(r.status_code, 400)
        self.assertIn(f"ne consulte pas le {AUJOURD_HUI}", str(r.data))
        self.assertEqual(Visite.objects.count(), 0)
        # en urgence, le patient est reçu
        self.visite(self.ouvrir(config(surcharges=surcharges), urgence=True))

    # ------------------------------------------------------------ rendez-vous obligatoire
    def test_rendez_vous_obligatoire(self):
        surcharges = {"praticien": {MEDECIN: {"libelle": "Dr Kengne", "valeurs": {"planning.rdv_obligatoire": True}}}}
        r = self.ouvrir(config(surcharges=surcharges))
        self.assertEqual(r.status_code, 400)
        self.assertIn("uniquement sur rendez-vous", str(r.data))
        RendezVous.objects.create(patient=self.patient, motif="Suivi", personnel_concerne=MEDECIN,
                                  personnel_id=MEDECIN, date_heure=timezone.now())
        self.visite(self.ouvrir(config(surcharges=surcharges)))

    def test_sans_medecin_designe_rien_ne_bloque(self):
        conf = config(planning__rdv_obligatoire=True, planning__jours_medecin=["dimanche"] if AUJOURD_HUI != "dimanche" else ["lundi"])
        self.visite(self.ouvrir(conf, medecin=None))

    # ------------------------------------------------------------ prise de rendez-vous
    def test_pas_de_rendez_vous_un_jour_sans_consultation(self):
        demain = timezone.localtime() + timedelta(days=1)
        jour = JOURS[demain.weekday()]
        conf = config(planning__jours_medecin=[j for j in JOURS if j != jour])
        with patch("core.interne.parametres.en_vigueur", return_value=conf), \
                patch("medical_workflow.personnel_names.agent", return_value=GENERALISTE):
            r = self.client.post(reverse("rendez-vous-list"), {
                "patient": str(self.patient.id), "motif": "Contrôle", "personnel_concerne": MEDECIN,
                "date_heure": demain.replace(hour=10, minute=0, second=0, microsecond=0).isoformat(),
            }, format="json", **ENTETES)
        self.assertEqual(r.status_code, 400)
        self.assertIn(f"ne consulte pas le {jour}", r.data["date_heure"][0])


class OrientationVersUnSpecialisteTests(DansUnEtablissementMixin, APITestCase):
    """L'orientation prescrite par le médecin arrive à l'accueil, qui ouvre la visite chez le spécialiste."""

    def setUp(self):
        super().setUp()
        from medical_workflow.models import Consultation, OrientationSpecialiste
        self.patient = Patient.objects.create(nom="Oriente", sexe="F", date_naissance="1985-05-05",
                                              statut_matrimonial="MARIEE", numero_securite_sociale="SSN-ORI-1")
        self.source = Visite.objects.create(patient=self.patient, motif_visite="Douleur thoracique", statut="TERMINE",
                                            paiement_valide=True, date_paiement=timezone.now(), quittance_id="QT-9",
                                            reglages=dict(DEFAUTS, **{"consultation.validite": 0}))
        c = Consultation.objects.create(visite=self.source, patient=self.patient, motif="Douleur thoracique")
        self.orientation = OrientationSpecialiste.objects.create(consultation=c, specialite="Cardiologie",
                                                                 motif="Avis cardiologique")

    def ouvrir(self, conf, patient=None):
        corps = {"patient": str((patient or self.patient).pk), "motif_visite": "Avis cardiologique",
                 "orientation_id": str(self.orientation.id)}
        with patch("core.interne.parametres.en_vigueur", return_value=conf), \
                patch("medical_workflow.personnel_names.agent", return_value=None):
            return self.client.post("/api/medical-monitoring/visites/", corps, format="json", **ENTETES)

    def test_l_accueil_voit_les_orientations_a_organiser(self):
        r = self.client.get("/api/medical-monitoring/orientations/?a_organiser=1", **ENTETES)
        self.assertEqual(r.status_code, 200)
        donnees = r.data.get("results", r.data) if isinstance(r.data, dict) else r.data
        self.assertEqual([o["specialite"] for o in donnees], ["Cardiologie"])
        self.assertEqual(donnees[0]["patient_info"]["nom"], "Oriente")

    def test_la_visite_honore_l_orientation_une_seule_fois(self):
        r = self.ouvrir(config(consultation__validite=0))
        self.assertEqual(r.status_code, 201, r.content)
        self.orientation.refresh_from_db()
        self.assertEqual(str(self.orientation.visite_creee), r.data["id"])
        self.assertFalse(Visite.objects.get(pk=r.data["id"]).paiement_valide)  # orientation payante (défaut)
        Visite.objects.filter(pk=r.data["id"]).update(statut="TERMINE")
        r = self.ouvrir(config(consultation__validite=0))
        self.assertEqual(r.status_code, 400)
        self.assertIn("déjà sa visite", str(r.data))

    def test_orientation_non_payante_couverte_par_la_visite_d_origine(self):
        r = self.ouvrir(config(consultation__validite=0, consultation__orientation_payante=False))
        self.assertEqual(r.status_code, 201, r.content)
        v = Visite.objects.get(pk=r.data["id"])
        self.assertTrue(v.paiement_valide)
        self.assertEqual(v.consultation_reprise_de, self.source.pk)

    def test_orientation_d_un_autre_patient_refusee(self):
        autre = Patient.objects.create(nom="Autre", sexe="M", date_naissance="1980-01-01",
                                       statut_matrimonial="MARIE", numero_securite_sociale="SSN-ORI-2")
        self.assertEqual(self.ouvrir(config(), patient=autre).status_code, 400)
