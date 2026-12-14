"""Le parcours suit les réglages de l'établissement copiés dans la visite à son ouverture."""
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from core.interne.parametres import DEFAUTS, REGLES_HISTORIQUES
from medical_workflow.models import Visite
from medical_workflow.scope import filtre_acces_soins
from patient.models.patient import Patient

from .contexte import DansUnEtablissementMixin, ETABLISSEMENT_TEST


def reglages(**changes):
    r = dict(DEFAUTS)
    for cle, valeur in changes.items():
        r[cle.replace("__", ".")] = valeur
    return r


class ReglagesVisiteTests(DansUnEtablissementMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Ateba", sexe="F", date_naissance="1990-05-02",
            statut_matrimonial="CELIBATAIRE", numero_securite_sociale="SSN-REG-1",
        )

    def visite(self, **kw):
        kw.setdefault("reglages", reglages())
        return Visite.objects.create(patient=self.patient, motif_visite="Fièvre", **kw)

    # ------------------------------------------------------------ ordre du parcours
    def test_par_defaut_la_caisse_passe_avant_l_infirmier(self):
        v = self.visite()
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_CAISSE")
        v.paiement_valide, v.date_paiement = True, timezone.now()
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_INFIRMIER")
        v.parametres_complets = True
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_MEDECIN")

    def test_ordre_infirmier_d_abord_si_l_etablissement_le_regle(self):
        v = self.visite(reglages=reglages(parcours__ordre="parametres_puis_paiement"))
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_INFIRMIER")
        v.parametres_complets = True
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_CAISSE")

    def test_visite_ancienne_sans_copie_garde_les_regles_historiques(self):
        v = self.visite(reglages={})
        self.assertEqual(v.regle("parcours.ordre"), REGLES_HISTORIQUES["parcours.ordre"])
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_INFIRMIER")

    def test_file_de_l_infirmier_selon_l_ordre(self):
        caisse_d_abord = self.visite()
        infirmier_d_abord = self.visite(reglages=reglages(parcours__ordre="parametres_puis_paiement"))
        ancienne = self.visite(reglages={})
        visibles = set(filtre_acces_soins(Visite.objects.all(), pour_infirmier=True))
        self.assertNotIn(caisse_d_abord, visibles)
        self.assertIn(infirmier_d_abord, visibles)
        self.assertIn(ancienne, visibles)

    # ------------------------------------------------------------ urgences
    def test_urgence_soins_d_abord(self):
        v = self.visite(mode_urgence=True)
        self.assertTrue(v.acces_soins_autorise())
        self.assertIn(v, filtre_acces_soins(Visite.objects.all()))

    def test_urgence_paiement_d_abord(self):
        v = self.visite(mode_urgence=True, reglages=reglages(urgences__paiement="paiement_d_abord"))
        self.assertFalse(v.acces_soins_autorise())
        self.assertNotIn(v, filtre_acces_soins(Visite.objects.all()))

    def test_urgence_selon_gravite(self):
        r = reglages(urgences__paiement="selon_gravite")
        grave = self.visite(mode_urgence=True, urgence_grave=True, reglages=r)
        legere = self.visite(mode_urgence=True, reglages=r)
        self.assertTrue(grave.acces_soins_autorise())
        self.assertFalse(legere.acces_soins_autorise())
        visibles = set(filtre_acces_soins(Visite.objects.all()))
        self.assertIn(grave, visibles)
        self.assertNotIn(legere, visibles)

    # ------------------------------------------------------------ validité du paiement
    def test_delai_de_validite_regle_par_l_etablissement(self):
        v = self.visite(reglages=reglages(consultation__validite_heures=48),
                        paiement_valide=True, date_paiement=timezone.now() - timedelta(hours=30))
        self.assertTrue(v.paiement_est_actif())
        v.reglages = reglages(consultation__validite_heures=24)
        self.assertFalse(v.paiement_est_actif())
        self.assertEqual(v.etape_parcours, "PAIEMENT_EXPIRE")


class CopieDesReglagesALOuvertureTests(DansUnEtablissementMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Fouda", sexe="F", date_naissance="1985-01-20",
            statut_matrimonial="MARIEE", numero_securite_sociale="SSN-REG-2",
        )

    def test_la_visite_recoit_les_reglages_en_vigueur(self):
        from rest_framework.test import APIClient
        en_vigueur = {"version": 3, "valeurs": reglages(consultation__validite_heures=72), "source": "etablissement"}
        client = APIClient()
        with patch("core.interne.parametres.en_vigueur", return_value=en_vigueur):
            r = client.post("/api/medical-monitoring/visites/",
                            {"patient": str(self.patient.pk), "motif_visite": "Contrôle",
                             "reglages": {"parcours.ordre": "pirate"}},
                            format="json", HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID="u1", HTTP_X_USER_ROLES="Receptionniste")
        self.assertEqual(r.status_code, 201, r.content)
        v = Visite.objects.get(pk=r.data["id"])
        self.assertEqual(v.reglages_version, 3)
        self.assertEqual(v.reglages["consultation.validite_heures"], 72)
        # l'interface ne peut pas fixer elle-même les réglages
        self.assertEqual(v.reglages["parcours.ordre"], "paiement_puis_parametres")
