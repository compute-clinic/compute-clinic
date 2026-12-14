"""Lectures de la caisse : toutes les pages, tarifs par établissement, urgence facturée après coup."""
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.integration import medical_client as mc


class ToutesLesPagesTests(SimpleTestCase):
    def test_le_onzieme_patient_est_lu(self):
        pages = {
            1: {'results': [{'id': i} for i in range(10)], 'next': 'page=2'},
            2: {'results': [{'id': 10}], 'next': None},
        }

        def faux_get(path, token=None, timeout=None):
            return pages[2 if 'page=2' in path else 1]

        with patch.object(mc, '_get', side_effect=faux_get):
            patients = mc._get_tout('/patients/', token='t')
        self.assertEqual(len(patients), 11)

    def test_route_non_paginee_inchangee(self):
        with patch.object(mc, '_get', return_value=[{'id': 1}]):
            self.assertEqual(mc._get_tout('/visites/', token='t'), [{'id': 1}])


class TarifsParEtablissementTests(SimpleTestCase):
    def test_un_cache_par_etablissement(self):
        mc._TARIF_CACHE.clear()
        with patch.object(mc, '_tenant_courant', return_value='hopital-a'):
            mc._TARIF_CACHE['hopital-a'] = (float('inf'), {'CONSULTATION': 5000})
            self.assertEqual(mc._tarif_consultation(), 5000)
        with patch.object(mc, '_tenant_courant', return_value='hopital-b'):
            mc._TARIF_CACHE['hopital-b'] = (float('inf'), {'CONSULTATION': 9000})
            self.assertEqual(mc._tarif_consultation(), 9000)
        mc._TARIF_CACHE.clear()


class UrgenceFactureeTests(SimpleTestCase):
    def test_consultation_d_urgence_reste_due(self):
        snapshot = {
            'examens': [], 'hospitalisations': [], 'consultation_to_patient': {}, 'consultation_meta': {},
            'visite_dates': {},
            'visites': [{'id': 'v1', 'patient': 'p1', 'statut': 'EN_COURS', 'mode_urgence': True,
                         'paiement_valide': False, 'paiement_requis': True, 'motif_visite': 'Accident'}],
        }
        with patch.object(mc, '_tarif_consultation', return_value=15000):
            prestations = mc._collect_patient_prestations('p1', snapshot)
        visite = [p for p in prestations if p['type'] == 'visite'][0]
        self.assertEqual(visite['montant'], 15000)
        self.assertIn('à régulariser', visite['libelle'])
