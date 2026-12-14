"""Tests du client interne (core.interne) : en-têtes, erreurs signalées, aucune valeur inventée."""
import json
import urllib.error
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from core.interne import routes
from core.interne.client import appeler, entetes_internes
from core.interne.entetes import entete


def requete(**meta):
    return SimpleNamespace(META=meta)


class _Reponse:
    def __init__(self, corps, status=200):
        self._corps = json.dumps(corps).encode("utf-8")
        self.status = status
        self.headers = {}

    def read(self):
        return self._corps

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class EnteteTests(SimpleTestCase):
    def test_version_encodee_lue_en_priorite(self):
        r = requete(HTTP_X_USER_SERVICE_NOM="Maternit?", HTTP_X_USER_SERVICE_NOM_ENC="Maternit%C3%A9")
        self.assertEqual(entete(r, "X-User-Service-Nom"), "Maternité")

    def test_repli_sur_l_entete_d_origine(self):
        self.assertEqual(entete(requete(HTTP_X_USER_NOM="Talla"), "X-User-Nom"), "Talla")
        self.assertEqual(entete(None, "X-User-Nom"), "")


@override_settings(TENANT_SERVICE_INTERNAL_TOKEN="jeton-test")
class ClientInterneTests(SimpleTestCase):
    def test_etablissement_utilisateur_et_jeton_transmis(self):
        r = requete(HTTP_X_TENANT_ID="t-1", HTTP_X_USER_ID="u-1", HTTP_X_USER_ROLES="Medecin",
                    HTTP_X_USER_NOM_ENC="Ngou%C3%A9")
        h = entetes_internes(r)
        self.assertEqual(h["X-Tenant-ID"], "t-1")
        self.assertEqual(h["X-User-ID"], "u-1")
        self.assertEqual(h["X-User-Roles"], "Medecin")
        self.assertEqual(h["X-Internal-Service-Token"], "jeton-test")
        self.assertEqual(h["X-User-Nom-Enc"], "Ngou%C3%A9")

    def test_reponse_ok(self):
        with patch("urllib.request.urlopen", return_value=_Reponse({"nom": "Talla"})) as appel:
            rep = appeler(routes.PERSONNEL, "/api/personnel/1/", tenant_id="t-1")
        self.assertTrue(rep.ok)
        self.assertEqual(rep.donnees, {"nom": "Talla"})
        self.assertEqual(appel.call_args.args[0].get_header("X-tenant-id"), "t-1")

    def test_service_injoignable_signale(self):
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("refus")):
            rep = appeler(routes.PERSONNEL, "/api/personnel/1/")
        self.assertFalse(rep.ok)
        self.assertIn("injoignable", rep.erreur)

    def test_refus_signale_avec_son_code(self):
        erreur = urllib.error.HTTPError("http://x", 404, "absent", {}, None)
        with patch("urllib.request.urlopen", side_effect=erreur):
            rep = appeler(routes.PERSONNEL, "/api/personnel/1/")
        self.assertFalse(rep.ok)
        self.assertEqual(rep.statut, 404)


class AucuneValeurInventeeTests(SimpleTestCase):
    def test_nom_vide_si_personnel_injoignable(self):
        from medical_workflow import personnel_names
        personnel_names._CACHE.clear()
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("refus")):
            self.assertIsNone(personnel_names.agent("3fa2b1c0-0000-0000-0000-000000000000"))
            self.assertEqual(personnel_names.nom_personnel("3fa2b1c0-0000-0000-0000-000000000000"), "")
