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
        v = self.visite(mode_urgence=True, reglages=reglages(urgences__paiement="soins_d_abord"))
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
        v = self.visite(reglages=reglages(consultation__validite=2),
                        paiement_valide=True, date_paiement=timezone.now() - timedelta(hours=30))
        self.assertTrue(v.paiement_est_actif())
        v.reglages = reglages(consultation__validite=1)
        self.assertFalse(v.paiement_est_actif())
        self.assertEqual(v.etape_parcours, "PAIEMENT_EXPIRE")

    def test_validite_zero_le_paiement_vaut_pour_toute_la_visite(self):
        v = self.visite(reglages=reglages(consultation__validite=0),
                        paiement_valide=True, date_paiement=timezone.now() - timedelta(days=40))
        self.assertTrue(v.paiement_est_actif())
        self.assertIsNone(v.paiement_expire_le)

    def test_copie_ancienne_en_heures_toujours_lue(self):
        ancienne = {k: v for k, v in reglages().items() if k != "consultation.validite"}
        ancienne["consultation.validite_heures"] = 48
        v = self.visite(reglages=ancienne, paiement_valide=True,
                        date_paiement=timezone.now() - timedelta(hours=30))
        self.assertTrue(v.paiement_est_actif())
        v.date_paiement = timezone.now() - timedelta(hours=50)
        self.assertFalse(v.paiement_est_actif())


class CopieDesReglagesALOuvertureTests(DansUnEtablissementMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Fouda", sexe="F", date_naissance="1985-01-20",
            statut_matrimonial="MARIEE", numero_securite_sociale="SSN-REG-2",
        )

    def test_la_visite_recoit_les_reglages_en_vigueur(self):
        from rest_framework.test import APIClient
        en_vigueur = {"version": 3, "valeurs": reglages(consultation__validite=3), "source": "etablissement"}
        client = APIClient()
        with patch("core.interne.parametres.en_vigueur", return_value=en_vigueur):
            r = client.post("/api/medical-monitoring/visites/",
                            {"patient": str(self.patient.pk), "motif_visite": "Contrôle",
                             "reglages": {"parcours.ordre": "pirate"}},
                            format="json", HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID="u1", HTTP_X_USER_ROLES="Receptionniste")
        self.assertEqual(r.status_code, 201, r.content)
        v = Visite.objects.get(pk=r.data["id"])
        self.assertEqual(v.reglages_version, 3)
        self.assertEqual(v.reglages["consultation.validite"], 3)
        # l'interface ne peut pas fixer elle-même les réglages
        self.assertEqual(v.reglages["parcours.ordre"], "paiement_puis_parametres")


class ConsultationEncoreValableTests(DansUnEtablissementMixin, TestCase):
    """Socle n° 6 de l'Axe 1 : une consultation payée reste valable pour revoir le médecin sans repayer."""

    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            nom="Mbarga", sexe="M", date_naissance="1979-03-11",
            statut_matrimonial="MARIE", numero_securite_sociale="SSN-REG-3",
        )

    def payee_il_y_a(self, jours, **kw):
        kw.setdefault("reglages", reglages())
        return Visite.objects.create(
            patient=self.patient, motif_visite="Première consultation", statut="TERMINE",
            paiement_valide=True, date_paiement=timezone.now() - timedelta(days=jours), quittance_id="QT-1", **kw)

    def nouvelle(self, **kw):
        kw.setdefault("reglages", reglages())
        return Visite(patient=self.patient, motif_visite="Retour avec les résultats", paiement_requis=True, **kw)

    def test_consultation_encore_valable_reprise(self):
        source = self.payee_il_y_a(3)
        v = self.nouvelle()
        self.assertEqual(v.reprendre_consultation_valable(), source)
        self.assertTrue(v.paiement_valide)
        self.assertEqual((v.date_paiement, v.quittance_id, v.consultation_reprise_de),
                         (source.date_paiement, "QT-1", source.pk))
        self.assertEqual(v.paiement_expire_le, source.date_paiement + timedelta(days=14))

    def test_consultation_expiree_non_reprise(self):
        self.payee_il_y_a(20)
        v = self.nouvelle()
        self.assertIsNone(v.reprendre_consultation_valable())
        self.assertFalse(v.paiement_valide)

    def test_validite_zero_chaque_visite_est_payee(self):
        self.payee_il_y_a(0)
        self.assertIsNone(self.nouvelle(reglages=reglages(consultation__validite=0)).reprendre_consultation_valable())

    def test_portee_service(self):
        self.payee_il_y_a(2, service_id=4)
        r = reglages(consultation__portee="service")
        self.assertIsNone(self.nouvelle(reglages=r, service_id=9).reprendre_consultation_valable())
        self.assertIsNotNone(self.nouvelle(reglages=r, service_id=4).reprendre_consultation_valable())

    def test_portee_medecin(self):
        import uuid
        medecin, autre = uuid.uuid4(), uuid.uuid4()
        self.payee_il_y_a(2, medecin_oriente_id=medecin)
        r = reglages(consultation__portee="medecin")
        self.assertIsNone(self.nouvelle(reglages=r, medecin_oriente_id=autre).reprendre_consultation_valable())
        self.assertIsNone(self.nouvelle(reglages=r).reprendre_consultation_valable())
        self.assertIsNotNone(self.nouvelle(reglages=r, medecin_oriente_id=medecin).reprendre_consultation_valable())

    def test_rien_en_urgence(self):
        self.payee_il_y_a(1)
        self.assertIsNone(self.nouvelle(mode_urgence=True).reprendre_consultation_valable())

    def test_a_l_ouverture_la_visite_ne_repasse_pas_par_la_caisse(self):
        from rest_framework.test import APIClient
        source = self.payee_il_y_a(5)
        en_vigueur = {"version": 4, "valeurs": reglages(), "source": "etablissement"}
        with patch("core.interne.parametres.en_vigueur", return_value=en_vigueur):
            r = APIClient().post("/api/medical-monitoring/visites/",
                                 {"patient": str(self.patient.pk), "motif_visite": "Retour avec les résultats"},
                                 format="json", HTTP_X_TENANT_ID=ETABLISSEMENT_TEST, HTTP_X_USER_ID="u1",
                                 HTTP_X_USER_ROLES="Receptionniste")
        self.assertEqual(r.status_code, 201, r.content)
        v = Visite.objects.get(pk=r.data["id"])
        self.assertEqual(v.consultation_reprise_de, source.pk)
        self.assertEqual(v.etape_parcours, "EN_ATTENTE_INFIRMIER")


class InvalidationDesReglagesTests(TestCase):
    def test_le_service_des_etablissements_vide_le_cache(self):
        from django.test import override_settings
        from rest_framework.test import APIClient
        from core.interne import parametres
        parametres._CACHE["t-1"] = (10 ** 12, {"version": 1})
        parametres._CACHE["t-2"] = (10 ** 12, {"version": 1})
        with override_settings(TENANT_SERVICE_INTERNAL_TOKEN="jeton"):
            client = APIClient()
            r = client.post("/api/medical-monitoring/internal/parametres/invalidate/", {"tenant_id": "t-1"},
                            format="json")
            self.assertIn(r.status_code, (401, 403))
            r = client.post("/api/medical-monitoring/internal/parametres/invalidate/", {"tenant_id": "t-1"},
                            format="json", HTTP_X_INTERNAL_SERVICE_TOKEN="jeton")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("t-1", parametres._CACHE)
        self.assertIn("t-2", parametres._CACHE)
        parametres.vider_cache()
