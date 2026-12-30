"""Chaîne complète : patient -> caisse -> pharmacie -> stock -> comptabilité.

Tout est réel : la passerelle, le suivi médical, la comptabilité financière, la
comptabilité matière et leurs bases (créées pour ce test, puis jetées). Chaque étape
est faite par le compte de son acteur, à travers la passerelle, comme depuis l'écran.

Seul le service des établissements est remplacé (classe Registre ci-dessous) : il
déclare un établissement de test actif, avec tous ses services, dont la pharmacie
fournit les médicaments (REGLAGES) ; les autres réglages sont ceux par défaut. La page de connexion n'est pas couverte : les jetons sont signés ici.

Lancement : ../lancer_tests.sh chaine
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASSERELLE = os.environ['PASSERELLE_URL']
CLE_JETONS = os.environ['CLE_JETONS']
JETON_INTERNE = os.environ['JETON_INTERNE']
CREATION_BASES = {
    'MEDICAL': os.environ['MEDICAL_URL'] + '/api/medical-monitoring/internal/provision-database/',
    'COMPTA': os.environ['COMPTA_URL'] + '/api/internal/provision-database/',
    'COMPTA_MATIERE': os.environ['MATIERE_URL'] + '/api/compta_matiere/internal/provision-database/',
}
ETABLISSEMENT = str(uuid.uuid4())
REGLAGES = {'produits.fournis_par': 'pharmacie'}  # par défaut « famille » : rien ne sort alors du stock


class Registre(BaseHTTPRequestHandler):
    """Service des établissements, réduit à ce que les autres services lui demandent."""
    bases = {}

    def do_GET(self):
        adresse = urllib.parse.urlparse(self.path)
        demande = dict(urllib.parse.parse_qsl(adresse.query))
        corps = None
        if self.headers.get('X-Internal-Service-Token') != JETON_INTERNE:
            return self._repondre(403, {'detail': 'jeton interne refusé'})
        if ETABLISSEMENT in (demande.get('tenant'), demande.get('id')):
            corps = {
                '/api/tenants/resolve/': {'id': ETABLISSEMENT, 'identifier': 'test', 'status': 'ACTIVE'},
                '/api/tenant-databases/resolve/': self.bases.get(demande.get('service')),
                '/api/tenants/functional-services/resolve/': {'enabled': True},
                '/api/tenants/parametres/resolve/': {'version': 1, 'valeurs': REGLAGES, 'surcharges': {}},
            }.get(adresse.path)
        self._repondre(200 if corps else 404, corps or {'detail': 'inconnu'})

    def _repondre(self, statut, corps):
        self.send_response(statut)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(corps).encode())

    def log_message(self, *args):
        pass


def requete(methode, url, corps=None, entetes=None, delai=60):
    """(statut, réponse) ; un refus HTTP est une réponse comme une autre."""
    demande = urllib.request.Request(
        url, method=methode, data=None if corps is None else json.dumps(corps).encode(),
        headers={'Content-Type': 'application/json', **(entetes or {})})
    try:
        with urllib.request.urlopen(demande, timeout=delai) as rep:
            statut, texte = rep.status, rep.read().decode()
    except urllib.error.HTTPError as exc:
        statut, texte = exc.code, exc.read().decode()
    try:
        return statut, json.loads(texte) if texte else None
    except ValueError:
        return statut, texte[:500]


def jeton(role):
    def b64(octets):
        return base64.urlsafe_b64encode(octets).rstrip(b'=').decode()
    charge = {'sub': str(uuid.uuid5(uuid.NAMESPACE_DNS, role)), 'roles': [role], 'tenant_id': ETABLISSEMENT,
              'nom': 'Essai', 'prenom': 'Hélène', 'service_id': 1, 'service_nom': 'Médecine générale',
              'type': 'access', 'exp': int(time.time()) + 3600}
    corps = '.'.join(b64(json.dumps(x).encode()) for x in ({'alg': 'HS256', 'typ': 'JWT'}, charge))
    return corps + '.' + b64(hmac.new(CLE_JETONS.encode(), corps.encode(), hashlib.sha256).digest())


def liste(donnees):
    return donnees['results'] if isinstance(donnees, dict) and 'results' in donnees else donnees


class ChainePaiementTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        threading.Thread(target=ThreadingHTTPServer(('0.0.0.0', 8000), Registre).serve_forever, daemon=True).start()
        for service, url in CREATION_BASES.items():
            for _ in range(90):  # le service démarre : on attend qu'il réponde
                try:
                    statut, corps = requete('POST', url, {'tenant_id': ETABLISSEMENT},
                                            {'X-Internal-Service-Token': JETON_INTERNE}, delai=120)
                    break
                except (urllib.error.URLError, OSError):
                    time.sleep(1)
            else:
                raise AssertionError(f'{service} ne démarre pas ({url})')
            if statut != 200:
                raise AssertionError(f'Base de {service} non créée : {statut} {corps}')
            Registre.bases[service] = {**corps, 'status': 'ACTIVE'}

    def faire(self, role, methode, chemin, corps=None, attendu=200):
        statut, rep = requete(methode, PASSERELLE + chemin, corps, {'Authorization': f'Bearer {jeton(role)}'})
        self.assertEqual(statut, attendu, f'{role} : {methode} {chemin} -> {rep}')
        return rep

    def fiche(self, patient_id):
        rep = self.faire('Caissier', 'GET', f'/compta-financiere/caissier/{patient_id}/fiche-encaissement/')
        actes = {}

        def chercher(x):
            if isinstance(x, dict):
                if x.get('statut_encaissement') and x.get('id'):
                    actes[x['id']] = (x['montant'], x['statut_encaissement'])
                x = list(x.values())
            if isinstance(x, list):
                for y in x:
                    chercher(y)
        chercher(rep['data'])
        return actes

    def payer(self, patient_id, acte, montant, type_recette):
        """Comme la page « Encaissements » : la facture et son reçu, en une seule opération."""
        rep = self.faire('Caissier', 'POST', '/compta-financiere/factures-patient/', {
            'patient_id': patient_id, 'lignes': [
                {'prestation': acte, 'libelle': acte, 'montant': montant, 'type_recette': type_recette}],
            'encaissement': {'montant': montant, 'mode_paiement': 'especes'}}, 201)
        self.assertEqual(float(rep['facture']['reste_du']), 0)
        return rep['recu']

    def stock(self, article):
        return self.faire('Pharmacien', 'GET', f'/compta-matiere/materiels-medicaux/{article}/')['quantite_stock']

    def test_du_patient_a_la_comptabilite(self):
        # --- L'établissement : plan comptable, tarif de la consultation, stock de la pharmacie
        compta, annee = 'ComptableFinancier', date.today().year
        comptes = {}
        for numero, libelle, genre in (('571', 'Caisse principale', 'tresorerie'), ('411', 'Clients', 'actif'),
                                       ('701', 'Consultations', 'produit'), ('706', 'Pharmacie', 'produit')):
            comptes[numero] = self.faire(compta, 'POST', '/compta-financiere/comptes-comptables/', {
                'numero_compte': numero, 'libelle': libelle, 'classe': numero[0], 'type_compte': genre}, 201)['id']
        for code, libelle in (('JC', 'Journal de caisse'), ('JV', 'Journal des ventes')):
            self.faire(compta, 'POST', '/compta-financiere/journaux/', {'code': code, 'libelle': libelle}, 201)
        self.faire(compta, 'POST', '/compta-financiere/exercices/', {
            'annee': annee, 'date_debut': f'{annee}-01-01', 'date_fin': f'{annee}-12-31', 'statut': 'ouvert'}, 201)
        self.faire(compta, 'POST', '/compta-financiere/prestations-de-service/', {
            'code': 'CONS', 'libelle': 'Consultation générale', 'type_prestation': 'consultation',
            'tarif': 5000, 'compte_comptable': comptes['701']}, 201)
        self.faire('ComptableMatiere', 'POST', '/compta-matiere/materiels-medicaux/', {
            'code_materiel': 'PARA500', 'nom_Materiel': 'Paracétamol 500mg', 'prix_achat_unitaire': 100,
            'prix_vente_unitaire': 150, 'quantite_stock': 10, 'categorie': 'MEDICAMENT', 'unite_mesure': 'BOITE'}, 201)
        article = next(m['idMateriel'] for m in liste(self.faire('Pharmacien', 'GET', '/compta-matiere/materiels-medicaux/'))
                       if m['code_materiel'] == 'PARA500')

        # --- L'accueil enregistre le patient, puis son adresse, et ouvre la visite
        patient = self.faire('Receptionniste', 'POST', '/medical/patients/', {
            'nom': 'Mbarga', 'prenom': 'Joseph', 'sexe': 'M', 'date_naissance': '1979-03-14',
            'statut_matrimonial': 'MARIE'}, 201)
        adresse = self.faire('Receptionniste', 'POST', '/medical/adresses/', {
            'pays': 'Cameroun', 'ville': 'Yaoundé', 'quartier': 'Mvog-Ada'}, 201)
        modifie = self.faire('Receptionniste', 'PATCH', f"/medical/patients/{patient['id']}/", {'adresse': adresse['id']})
        self.assertEqual(modifie['adresse']['ville'], 'Yaoundé')
        self.assertEqual(modifie['numero_securite_sociale'], patient['numero_securite_sociale'])
        visite = self.faire('Receptionniste', 'POST', '/medical/visites/', {
            'patient': patient['id'], 'motif_visite': 'Fièvre', 'service_id': 1, 'service_nom': 'Médecine générale'}, 201)

        # --- La caisse réclame la consultation ; payée, le suivi médical le sait sans l'écran
        acte_visite = f"visite-{visite['id']}"
        self.faire('Caissier', 'POST', '/compta-financiere/caisse-journaliere/ouvrir/', {'solde_ouverture': 10000}, 201)
        self.assertEqual(self.fiche(patient['id']), {acte_visite: (5000, 'impaye')})
        self.payer(patient['id'], acte_visite, 5000, 'consultation')
        self.assertTrue(self.faire('Receptionniste', 'GET', f"/medical/visites/{visite['id']}/")['paiement_valide'])

        # --- Le médecin consulte et prescrit
        consultation = self.faire('Medecin', 'POST', f"/medical/visites/{visite['id']}/consultations/",
                                  {'motif': 'Fièvre'}, 201)
        medicament = self.faire('Medecin', 'POST', f"/medical/consultations/{consultation['id']}/prescriptions/", {
            'nom': 'Paracetamol 500mg', 'quantite': '2', 'posologie': '3/j', 'type_medicament': 'comprimé'}, 201)

        # --- La pharmacie ne remet rien avant le paiement
        remise = f"/medical/prescriptions/{medicament['id']}/delivrer/"
        self.faire('Pharmacien', 'POST', remise, {'quantite_delivree': '2'}, 402)
        self.assertEqual(self.stock(article), 10)
        acte_medicament = f"medicament-{medicament['id']}"
        self.assertEqual(self.fiche(patient['id']), {acte_visite: (5000, 'paye'), acte_medicament: (300, 'impaye')})
        self.payer(patient['id'], acte_medicament, 300, 'pharmacie')

        # --- Payé : le médicament est remis, le stock baisse une seule fois
        self.faire('Pharmacien', 'POST', remise, {'quantite_delivree': '2'}, 201)
        self.assertEqual(self.stock(article), 8)
        self.faire('Pharmacien', 'POST', remise, {'quantite_delivree': '2'}, 400)
        self.assertEqual(self.stock(article), 8)
        self.assertEqual({etat for _, etat in self.fiche(patient['id']).values()}, {'paye'})

        # --- La caisse et la comptabilité ont les mêmes montants
        caisse = self.faire('Caissier', 'GET', '/compta-financiere/caisse-journaliere/ouverte/')
        self.assertIn('15300', json.dumps(caisse).replace('.00', ''))
        # Écritures passées par l'encaissement lui-même : le comptable n'a rien à ressaisir.
        self.assertEqual(self.faire(compta, 'GET', '/compta-financiere/quittances/a_comptabiliser/')['nombre'], 0)
        self.assertEqual(self.faire(compta, 'GET', '/compta-financiere/quittances/comptabilisees/')['nombre'], 2)
        soldes = {}
        for ecriture in liste(self.faire(compta, 'GET', '/compta-financiere/ecritures/')):
            detail = self.faire(compta, 'GET', f"/compta-financiere/ecritures/{ecriture['id']}/")
            for ligne in detail['lignes']:
                debit, credit = soldes.get(ligne['compte'], (0, 0))
                soldes[ligne['compte']] = (debit + float(ligne['montant_debit'] or 0), credit + float(ligne['montant_credit'] or 0))
        self.assertEqual(soldes, {comptes['571']: (5300, 0), comptes['411']: (5300, 5300),
                                  comptes['701']: (0, 5000), comptes['706']: (0, 300)})

        # --- Le médecin ne clôture pas la visite, l'accueil si
        sortie = f"/medical/visites/{visite['id']}/"
        self.faire('Medecin', 'PATCH', sortie, {'statut': 'TERMINE'}, 403)
        self.assertEqual(self.faire('Receptionniste', 'PATCH', sortie, {'statut': 'TERMINE'})['statut'], 'TERMINE')


if __name__ == '__main__':
    unittest.main(verbosity=2)
