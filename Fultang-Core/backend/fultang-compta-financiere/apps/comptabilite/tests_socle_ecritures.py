"""
Tests du socle comptable — feuille de route compta financière, package 1.

  F1  Moteur d'écritures : équilibre, exercice ouvert, intangibilité (1.1, 1.5)
      — écarts API-1 et ECR-1 du cahier d'analyse.
  F2  Numérotation continue par journal et par exercice, contrôle de continuité (1.2, 1.3).
  F3  Contre-passation (1.4).

Les tests tournent dans un établissement de test (règle du groupe,
commun/memoire/2026-12-14-tests-dans-un-etablissement.md) : contexte
d'établissement fixé, en-tête X-Tenant-ID sur chaque requête, seule la base
est simulée par le routeur.
"""
import importlib
import threading
from datetime import date, timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.apps import apps as registre_django
from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from apps.caisse.models import Quittance
from apps.comptabilite import moteur, parametrage
from apps.comptabilite.models import (
    AuditLog, CompteComptable, EcritureComptable, EcritureIntangibleError,
    ExerciceComptable, Journal, LigneEcriture, ParametreCompte, SequencePiece,
)
from config.tenant_routing.context import reset_tenant_context, set_tenant_context

ETABLISSEMENT_TEST = '5e7a1c00-0000-4000-8000-00000000e7ab'
ANNEE = date.today().year
JOUR = date(ANNEE, 3, 10)

PLAN = [
    ('12', 'Report à nouveau', '1', 'passif'),
    ('401', 'Fournisseurs', '4', 'passif'),
    ('411', 'Clients', '4', 'actif'),
    ('521', 'Banque', '5', 'tresorerie'),
    ('571', 'Caisse', '5', 'tresorerie'),
    ('601', 'Achats de médicaments', '6', 'charge'),
    ('62', 'Services extérieurs', '6', 'charge'),
    ('641', 'Salaires', '6', 'charge'),
    ('658', 'Écarts de caisse (manquants)', '6', 'charge'),
    ('706', 'Prestations de services', '7', 'produit'),
    ('707', 'Ventes de médicaments', '7', 'produit'),
    ('758', 'Écarts de caisse (excédents)', '7', 'produit'),
]
JOURNAUX = ['JA', 'JV', 'JC', 'JB', 'JMM', 'JOD', 'JRN']


class DansUnEtablissement:
    """Place chaque test dans l'établissement de test et prépare un plan de comptes minimal."""

    def setUp(self):
        super().setUp()
        self._routeur = patch(
            'config.tenant_routing.router.ensure_connection_alias',
            side_effect=lambda t: 'default' if str(t) == ETABLISSEMENT_TEST else 1 / 0,
        )
        self._routeur.start()
        self._services = patch('config.permissions.functional_service_cache.get', return_value=True)
        self._services.start()
        self._jeton = set_tenant_context(ETABLISSEMENT_TEST)

        self.comptes = {
            numero: CompteComptable.objects.create(
                numero_compte=numero, libelle=libelle, classe=classe, type_compte=type_c,
            )
            for numero, libelle, classe, type_c in PLAN
        }
        self.journaux = {code: Journal.objects.create(code=code, libelle=f'Journal {code}') for code in JOURNAUX}
        self.exercice = ExerciceComptable.objects.create(
            annee=ANNEE, date_debut=date(ANNEE, 1, 1), date_fin=date(ANNEE, 12, 31), statut='ouvert',
        )
        self.exercice_clos = ExerciceComptable.objects.create(
            annee=ANNEE - 1, date_debut=date(ANNEE - 1, 1, 1), date_fin=date(ANNEE - 1, 12, 31), statut='cloture',
        )

        self.client = APIClient()
        self.client.credentials(
            HTTP_X_USER_ID='9b7c0000-0000-4000-8000-0000000c0f01',
            HTTP_X_USER_ROLES='comptable',
            HTTP_X_TENANT_ID=ETABLISSEMENT_TEST,
            HTTP_X_USER_NOM='Njoya',
            HTTP_X_USER_PRENOM='Isabelle',
        )

    def tearDown(self):
        reset_tenant_context(self._jeton)
        self._services.stop()
        self._routeur.stop()
        super().tearDown()

    # ── Aides ────────────────────────────────────────────────────────
    def encaissement(self, montant=10000, jour=JOUR, valider=True, journal='JC'):
        """Un patient paie `montant` FCFA en caisse pour une consultation."""
        return moteur.enregistrer_ecriture(
            journal=journal,
            date_ecriture=jour,
            libelle=f'Consultation payée en espèces — {montant} FCFA',
            lignes=[
                moteur.debit(self.comptes['571'], montant),
                moteur.credit(self.comptes['706'], montant),
            ],
            valider=valider,
        )

    def solde(self, numero):
        """Solde (débit − crédit) d'un compte sur les écritures validées."""
        total = Decimal('0')
        for ligne in LigneEcriture.objects.filter(compte__numero_compte=numero, ecriture__statut='validee'):
            total += (ligne.montant_debit or 0) - (ligne.montant_credit or 0)
        return total


# =====================================================================
#  F1 — Moteur d'écritures : équilibre, exercice, intangibilité
# =====================================================================

class MoteurEcrituresTests(DansUnEtablissement, TestCase):

    def test_encaissement_de_10000_genere_deux_lignes_equilibrees(self):
        """Feuille de route 1.1, exemple chiffré : 571 au débit, 706 au crédit, 10 000 FCFA."""
        ecriture = self.encaissement(10000)
        lignes = list(ecriture.lignes.order_by('id'))
        self.assertEqual(len(lignes), 2)
        self.assertEqual((lignes[0].compte.numero_compte, lignes[0].montant_debit, lignes[0].montant_credit),
                         ('571', Decimal('10000.00'), None))
        self.assertEqual((lignes[1].compte.numero_compte, lignes[1].montant_debit, lignes[1].montant_credit),
                         ('706', None, Decimal('10000.00')))
        self.assertEqual(ecriture.statut, 'validee')
        self.assertEqual(ecriture.journal.code, 'JC')
        self.assertEqual(ecriture.exercice, self.exercice)
        self.assertTrue(ecriture.est_equilibree)

    def test_ecriture_desequilibree_refusee_et_rien_n_est_enregistre(self):
        with self.assertRaises(moteur.EcritureRefusee) as erreur:
            moteur.enregistrer_ecriture(
                journal='JC', date_ecriture=JOUR, libelle='Erreur de saisie',
                lignes=[moteur.debit(self.comptes['571'], 10000), moteur.credit(self.comptes['706'], 9000)],
            )
        self.assertIn('déséquilibrée', erreur.exception.messages[0])
        self.assertEqual(EcritureComptable.objects.count(), 0)
        self.assertEqual(LigneEcriture.objects.count(), 0)
        self.assertFalse(SequencePiece.objects.filter(dernier_numero__gt=0).exists())

    def test_regles_des_lignes(self):
        c571, c706 = self.comptes['571'], self.comptes['706']
        cas = {
            'une seule ligne': [moteur.debit(c571, 100)],
            'débit et crédit sur la même ligne': [
                moteur.LignePrevue(compte=c571, debit=Decimal('100'), credit=Decimal('100')),
                moteur.credit(c706, 100)],
            'ligne sans montant': [moteur.LignePrevue(compte=c571), moteur.credit(c706, 100)],
            'montant négatif': [moteur.debit(c571, -100), moteur.credit(c706, -100)],
            'aucun crédit': [moteur.debit(c571, 100), moteur.debit(c706, 100)],
        }
        for nom, lignes in cas.items():
            with self.subTest(nom), self.assertRaises(moteur.EcritureRefusee):
                moteur.enregistrer_ecriture(journal='JC', date_ecriture=JOUR, libelle=nom, lignes=lignes)
        self.assertEqual(EcritureComptable.objects.count(), 0)

    def test_ecriture_refusee_dans_un_exercice_cloture(self):
        with self.assertRaises(moteur.EcritureRefusee) as erreur:
            self.encaissement(jour=date(ANNEE - 1, 6, 1))
        self.assertIn('clôturé', erreur.exception.messages[0])

    def test_date_hors_de_l_exercice_refusee(self):
        with self.assertRaises(moteur.EcritureRefusee):
            moteur.enregistrer_ecriture(
                journal='JC', date_ecriture=date(ANNEE + 1, 1, 5), exercice=self.exercice, libelle='Hors exercice',
                lignes=[moteur.debit(self.comptes['571'], 100), moteur.credit(self.comptes['706'], 100)],
            )

    def test_modification_d_une_ecriture_validee_refusee(self):
        """Feuille de route 1.1 : une écriture validée ne peut être ni modifiée…"""
        ecriture = self.encaissement()
        ecriture.libelle = 'Libellé maquillé'
        with self.assertRaises(EcritureIntangibleError):
            ecriture.save()
        self.assertNotEqual(EcritureComptable.objects.get(pk=ecriture.pk).libelle, 'Libellé maquillé')

    def test_suppression_d_une_ecriture_validee_refusee(self):
        """… ni supprimée."""
        ecriture = self.encaissement()
        with self.assertRaises(EcritureIntangibleError):
            ecriture.delete()
        self.assertTrue(EcritureComptable.objects.filter(pk=ecriture.pk).exists())

    def test_lignes_d_une_ecriture_validee_figees(self):
        ecriture = self.encaissement()
        ligne = ecriture.lignes.first()
        ligne.montant_debit = Decimal('1')
        with self.assertRaises(EcritureIntangibleError):
            ligne.save()
        with self.assertRaises(EcritureIntangibleError):
            ligne.delete()
        with self.assertRaises(EcritureIntangibleError):
            LigneEcriture.objects.create(ecriture=ecriture, compte=self.comptes['521'], montant_debit=5)

    def test_brouillon_reste_modifiable(self):
        brouillon = self.encaissement(valider=False)
        brouillon.libelle = 'Libellé corrigé'
        brouillon.save()
        self.assertEqual(EcritureComptable.objects.get(pk=brouillon.pk).libelle, 'Libellé corrigé')


class IntangibiliteApiTests(DansUnEtablissement, TestCase):
    """Écart API-1 : l'API acceptait PUT, PATCH et DELETE sur une écriture validée."""

    def test_patch_put_delete_refuses_sur_ecriture_validee(self):
        ecriture = self.encaissement()
        url = f'/api/ecritures/{ecriture.pk}/'
        reponses = {
            'PATCH': self.client.patch(url, {'libelle': 'maquillé'}, format='json'),
            'PUT': self.client.put(url, {'libelle': 'maquillé'}, format='json'),
            'DELETE': self.client.delete(url),
        }
        for methode, reponse in reponses.items():
            with self.subTest(methode):
                self.assertEqual(reponse.status_code, 409, reponse.content)
                self.assertIn('contre-passation', reponse.json()['error'])
        ecriture.refresh_from_db()
        self.assertEqual(ecriture.statut, 'validee')
        self.assertNotEqual(ecriture.libelle, 'maquillé')

    def test_brouillon_supprimable_par_l_api(self):
        brouillon = self.encaissement(valider=False)
        reponse = self.client.delete(f'/api/ecritures/{brouillon.pk}/')
        self.assertEqual(reponse.status_code, 204, reponse.content)
        self.assertFalse(EcritureComptable.objects.filter(pk=brouillon.pk).exists())

    def test_saisie_desequilibree_refusee_avec_message(self):
        """Écart ECR-1 : une écriture déséquilibrée est refusée et l'utilisateur voit le message."""
        reponse = self.client.post('/api/ecritures/', {
            'date_ecriture': JOUR.isoformat(), 'libelle': 'Saisie manuelle', 'journal': self.journaux['JOD'].pk,
            'lignes': [
                {'compte': self.comptes['571'].pk, 'montant_debit': '10000'},
                {'compte': self.comptes['706'].pk, 'montant_credit': '9000'},
            ],
        }, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('déséquilibrée', str(reponse.json()))
        self.assertEqual(EcritureComptable.objects.count(), 0)

    def test_saisie_puis_validation_attribue_le_numero(self):
        reponse = self.client.post('/api/ecritures/', {
            'date_ecriture': JOUR.isoformat(), 'libelle': 'Régularisation', 'journal': self.journaux['JOD'].pk,
            'statut': 'validee',  # ignoré : le statut ne se saisit jamais
            'lignes': [
                {'compte': self.comptes['571'].pk, 'montant_debit': '2500'},
                {'compte': self.comptes['706'].pk, 'montant_credit': '2500'},
            ],
        }, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)
        self.assertEqual(reponse.json()['statut'], 'brouillon')
        self.assertIsNone(reponse.json()['numero_piece'])

        validation = self.client.patch(f"/api/ecritures/{reponse.json()['id']}/valider/")
        self.assertEqual(validation.status_code, 200, validation.content)
        self.assertEqual(validation.json()['numero_piece'], f'JOD-{ANNEE}-000001')
        self.assertEqual(validation.json()['valide_par_nom'], 'Isabelle Njoya')


class ParametrageComptesTests(DansUnEtablissement, TestCase):
    """Feuille de route 1.5 : les comptes viennent du paramétrage et sont contrôlés."""

    def test_compte_par_defaut(self):
        self.assertEqual(parametrage.compte('caisse').numero_compte, '571')

    def test_parametrage_de_l_etablissement_prioritaire(self):
        banque_2 = CompteComptable.objects.create(
            numero_compte='5211', libelle='Banque secondaire', classe='5', type_compte='tresorerie')
        ParametreCompte.objects.create(cle='banque', compte=banque_2)
        self.assertEqual(parametrage.compte('banque').numero_compte, '5211')

    def test_compte_de_mauvaise_classe_refuse(self):
        """Un compte de caisse n'est jamais un compte de produit (classe 7)."""
        ParametreCompte.objects.create(cle='caisse', compte=self.comptes['706'])
        with self.assertRaises(parametrage.ParametrageIncomplet) as erreur:
            parametrage.compte('caisse')
        self.assertIn('classe 5', erreur.exception.messages[0])

    def test_compte_absent_du_plan_refuse(self):
        self.comptes['641'].delete()
        with self.assertRaises(parametrage.ParametrageIncomplet):
            parametrage.compte('salaires')

    def test_etat_de_conformite_par_l_api(self):
        reponse = self.client.get('/api/ecritures/conformite-plan/')
        self.assertEqual(reponse.status_code, 200, reponse.content)
        self.assertTrue(reponse.json()['conforme'])
        self.assertEqual({r['cle'] for r in reponse.json()['roles']}, set(parametrage.COMPTES_PAR_DEFAUT))


class OperationDeCaisseVersGrandLivreTests(DansUnEtablissement, TestCase):
    """Feuille de route 1.1, test d'intégration : une opération de la caisse arrive au grand livre."""

    def test_quittance_comptabilisee_visible_au_grand_livre(self):
        quittance = Quittance.objects.create(
            montant=10000, motif='Consultation', type_recette='consultation', mode_paiement='especes',
            est_validee=True, exercice=self.exercice, journal=self.journaux['JC'],
        )
        # Le comptable passe l'écriture : la règle « qui encaisse » (lot 3) exige un rôle de caisse.
        from types import SimpleNamespace
        comptable = SimpleNamespace(is_authenticated=True, roles=['ComptableFinancier'], id='u-comptable', pk='u-comptable')
        self.client.force_authenticate(user=comptable)
        reponse = self.client.post(
            f'/api/quittances/{quittance.pk}/generer_ecriture/',
            {'compte_produit_id': self.comptes['706'].pk}, format='json',
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)
        self.assertEqual(reponse.json()['numero_piece'], f'JC-{ANNEE}-000001')

        grand_livre = self.client.get(f"/api/ecritures/grand-livre/{self.comptes['571'].pk}/")
        self.assertEqual(grand_livre.status_code, 200, grand_livre.content)
        self.assertEqual(Decimal(str(grand_livre.json()['total_debit'])), Decimal('10000'))
        quittance.refresh_from_db()
        self.assertTrue(quittance.est_comptabilisee)


# =====================================================================
#  F2 — Numérotation continue et contrôle de continuité
# =====================================================================

class NumerotationContinueTests(DansUnEtablissement, TestCase):

    def test_la_serie_progresse_de_1_a_chaque_validation(self):
        numeros = [self.encaissement(1000 * i).numero_piece for i in range(1, 4)]
        self.assertEqual(numeros, [f'JC-{ANNEE}-000001', f'JC-{ANNEE}-000002', f'JC-{ANNEE}-000003'])

    def test_une_serie_par_journal(self):
        self.encaissement(journal='JC')
        vente = self.encaissement(journal='JV')
        self.assertEqual(vente.numero_piece, f'JV-{ANNEE}-000001')

    def test_la_serie_repart_a_1_au_nouvel_exercice(self):
        ExerciceComptable.objects.create(
            annee=ANNEE + 1, date_debut=date(ANNEE + 1, 1, 1), date_fin=date(ANNEE + 1, 12, 31), statut='ouvert')
        self.encaissement(jour=JOUR)
        suivante = self.encaissement(jour=date(ANNEE + 1, 1, 2))
        self.assertEqual(suivante.numero_piece, f'JC-{ANNEE + 1}-000001')

    def test_numero_attribue_a_la_validation_et_non_a_la_saisie(self):
        brouillon = self.encaissement(valider=False)
        self.assertIsNone(brouillon.numero_piece)
        self.encaissement()  # validée avant le brouillon : prend le n° 1
        brouillon = moteur.valider_ecriture(brouillon)
        self.assertEqual(brouillon.numero_piece, f'JC-{ANNEE}-000002')

    def test_un_brouillon_abandonne_ne_laisse_pas_de_trou(self):
        self.encaissement()
        self.encaissement(valider=False).delete()
        self.encaissement()
        self.assertTrue(moteur.controle_continuite()['conforme'])

    def test_une_ecriture_validee_ne_se_valide_pas_deux_fois(self):
        ecriture = self.encaissement()
        with self.assertRaises(moteur.EcritureRefusee):
            moteur.valider_ecriture(ecriture)
        self.assertEqual(SequencePiece.objects.get(journal__code='JC').dernier_numero, 1)

    def test_le_controle_detecte_un_numero_supprime(self):
        """Feuille de route 1.3 : le contrôle de continuité détecte un numéro volontairement supprimé."""
        for montant in (1000, 2000, 3000):
            self.encaissement(montant)
        self.assertTrue(moteur.controle_continuite()['conforme'])

        # Suppression frauduleuse directement en base (contourne l'application).
        LigneEcriture.objects.filter(ecriture__numero_piece=f'JC-{ANNEE}-000002').delete()
        EcritureComptable.objects.filter(numero_piece=f'JC-{ANNEE}-000002').delete()

        controle = moteur.controle_continuite()
        self.assertFalse(controle['conforme'])
        self.assertEqual(controle['nombre_ruptures'], 1)
        serie = controle['series'][0]
        self.assertEqual(serie['manquants'], [f'JC-{ANNEE}-000002'])
        self.assertEqual((serie['nombre_attribues'], serie['nombre_presents']), (3, 2))

    def test_controle_de_continuite_par_l_api(self):
        self.encaissement()
        reponse = self.client.get('/api/ecritures/controle-continuite/', {'journal': 'JC'})
        self.assertEqual(reponse.status_code, 200, reponse.content)
        self.assertTrue(reponse.json()['conforme'])
        self.assertEqual(reponse.json()['series'][0]['dernier_numero'], f'JC-{ANNEE}-000001')

    def test_migration_numerote_les_ecritures_deja_validees(self):
        """Les écritures validées avant la numérotation reçoivent des numéros continus, par ordre de date."""
        tardive = self.encaissement(jour=JOUR + timedelta(days=5))
        precoce = self.encaissement(jour=JOUR)
        EcritureComptable.objects.filter(pk__in=[tardive.pk, precoce.pk]).update(numero_piece=None)
        SequencePiece.objects.all().delete()

        migration = importlib.import_module('apps.comptabilite.migrations.0009_numeroter_ecritures_validees_existantes')

        class EditeurSimule:
            connection = connection

        migration.numeroter(registre_django, EditeurSimule())

        precoce.refresh_from_db()
        tardive.refresh_from_db()
        self.assertEqual((precoce.numero_piece, tardive.numero_piece), (f'JC-{ANNEE}-000001', f'JC-{ANNEE}-000002'))
        self.assertEqual(SequencePiece.objects.get(journal__code='JC').dernier_numero, 2)
        self.assertTrue(moteur.controle_continuite()['conforme'])


@skipUnless(connection.vendor == 'postgresql', 'Verrou de ligne réel : à lancer sur PostgreSQL.')
class ValidationsSimultaneesTests(DansUnEtablissement, TransactionTestCase):
    """Feuille de route 1.3, test de charge : deux validations simultanées → deux numéros différents."""

    def test_validations_simultanees_numeros_distincts(self):
        brouillons = [self.encaissement(1000 + i, valider=False) for i in range(8)]
        depart = threading.Barrier(len(brouillons))
        erreurs = []

        def valider(ecriture):
            jeton = set_tenant_context(ETABLISSEMENT_TEST)
            try:
                depart.wait()
                moteur.valider_ecriture(ecriture)
            except Exception as exc:  # noqa: BLE001 — remonté par l'assertion ci-dessous
                erreurs.append(exc)
            finally:
                reset_tenant_context(jeton)
                connection.close()

        fils = [threading.Thread(target=valider, args=(b,)) for b in brouillons]
        for f in fils:
            f.start()
        for f in fils:
            f.join()

        self.assertEqual(erreurs, [])
        numeros = list(EcritureComptable.objects.filter(statut='validee').values_list('numero_piece', flat=True))
        self.assertEqual(len(numeros), len(set(numeros)), 'deux validations ont reçu le même numéro')
        self.assertEqual(sorted(numeros), [f'JC-{ANNEE}-{i:06d}' for i in range(1, 9)])
        self.assertTrue(moteur.controle_continuite()['conforme'])


# =====================================================================
#  F3 — Contre-passation
# =====================================================================

class ContrePassationTests(DansUnEtablissement, TestCase):

    def test_la_contre_passation_donne_le_solde_inverse_exact(self):
        """Feuille de route 1.4 : le solde revient à ce qu'il était sans l'erreur."""
        avant = (self.solde('571'), self.solde('706'))
        erreur = self.encaissement(10000)
        inverse = moteur.contre_passer(erreur, motif='Consultation enregistrée au mauvais patient')

        self.assertEqual((self.solde('571'), self.solde('706')), avant)
        lignes = {l.compte.numero_compte: l for l in inverse.lignes.all()}
        self.assertEqual(lignes['571'].montant_credit, Decimal('10000.00'))
        self.assertEqual(lignes['706'].montant_debit, Decimal('10000.00'))

    def test_l_inverse_est_liee_numerotee_et_datee_comme_l_origine(self):
        erreur = self.encaissement()
        inverse = moteur.contre_passer(erreur, motif='Mauvais compte de produit', par_nom='Isabelle Njoya')

        self.assertEqual(inverse.contre_passation_de, erreur)
        erreur.refresh_from_db()
        self.assertTrue(erreur.est_contre_passee)
        self.assertEqual(inverse.journal.code, 'JOD')
        self.assertEqual(inverse.numero_piece, f'JOD-{ANNEE}-000001')
        self.assertEqual(inverse.date_ecriture, erreur.date_ecriture)
        self.assertEqual(inverse.statut, 'validee')
        self.assertEqual(inverse.motif_contre_passation, 'Mauvais compte de produit')
        self.assertEqual(inverse.valide_par_nom, 'Isabelle Njoya')
        self.assertIn(f'Contre-passation de {erreur.numero_piece}', inverse.libelle)
        # L'écriture d'origine n'est pas modifiée.
        self.assertEqual(erreur.statut, 'validee')

    def test_une_seconde_contre_passation_est_refusee(self):
        erreur = self.encaissement()
        moteur.contre_passer(erreur, motif='Première correction')
        with self.assertRaises(moteur.EcritureRefusee) as refus:
            moteur.contre_passer(erreur, motif='Seconde correction')
        self.assertIn('déjà été contre-passée', refus.exception.messages[0])
        self.assertEqual(EcritureComptable.objects.filter(contre_passation_de=erreur).count(), 1)

    def test_une_contre_passation_sans_motif_est_refusee(self):
        erreur = self.encaissement()
        for motif in ('', '   ', 'ok'):
            with self.subTest(motif=motif), self.assertRaises(moteur.EcritureRefusee):
                moteur.contre_passer(erreur, motif=motif)
        self.assertFalse(erreur.__class__.objects.filter(contre_passation_de=erreur).exists())

    def test_un_brouillon_ne_se_contre_passe_pas(self):
        with self.assertRaises(moteur.EcritureRefusee):
            moteur.contre_passer(self.encaissement(valider=False), motif='Brouillon erroné')

    def test_une_contre_passation_ne_se_contre_passe_pas(self):
        inverse = moteur.contre_passer(self.encaissement(), motif='Erreur de patient')
        with self.assertRaises(moteur.EcritureRefusee):
            moteur.contre_passer(inverse, motif='Annuler l’annulation')

    def test_exercice_cloture_refuse_la_contre_passation(self):
        erreur = self.encaissement()
        ExerciceComptable.objects.filter(pk=self.exercice.pk).update(statut='cloture')
        with self.assertRaises(moteur.EcritureRefusee) as refus:
            moteur.contre_passer(erreur, motif='Trop tard')
        self.assertIn('clôturé', refus.exception.messages[0])

    def test_la_quittance_redevient_a_comptabiliser(self):
        """Après l'annulation, le comptable peut générer l'écriture correcte."""
        quittance = Quittance.objects.create(
            montant=10000, motif='Consultation', type_recette='consultation', mode_paiement='especes',
            est_validee=True, est_comptabilisee=True, exercice=self.exercice,
        )
        erreur = moteur.enregistrer_ecriture(
            journal='JC', date_ecriture=JOUR, libelle='Quittance au mauvais compte', quittance_id=quittance.pk,
            lignes=[moteur.debit(self.comptes['571'], 10000), moteur.credit(self.comptes['707'], 10000)],
        )
        moteur.contre_passer(erreur, motif='Produit 707 au lieu de 706')
        quittance.refresh_from_db()
        self.assertFalse(quittance.est_comptabilisee)


class ContrePassationApiTests(DansUnEtablissement, TestCase):

    def test_contre_passer_par_l_api(self):
        erreur = self.encaissement()
        reponse = self.client.post(f'/api/ecritures/{erreur.pk}/contre-passer/',
                                   {'motif': 'Consultation au mauvais patient'}, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)
        corps = reponse.json()
        self.assertEqual(corps['numero_piece'], f'JOD-{ANNEE}-000001')
        self.assertEqual(corps['contre_passation_de'], erreur.pk)
        self.assertEqual(corps['contre_passation_de_reference'], erreur.numero_piece)

        origine = self.client.get(f'/api/ecritures/{erreur.pk}/').json()
        self.assertTrue(origine['est_contre_passee'])
        self.assertEqual(origine['contre_passation']['reference'], f'JOD-{ANNEE}-000001')

        trace = AuditLog.objects.filter(action='annulation', module='ecriture').first()
        self.assertIsNotNone(trace)
        self.assertIn('Consultation au mauvais patient', trace.description)

    def test_refus_par_l_api_sans_motif_et_en_double(self):
        erreur = self.encaissement()
        url = f'/api/ecritures/{erreur.pk}/contre-passer/'
        sans_motif = self.client.post(url, {}, format='json')
        self.assertEqual(sans_motif.status_code, 400)
        self.assertIn('motif', sans_motif.json()['error'])

        self.assertEqual(self.client.post(url, {'motif': 'Première correction'}, format='json').status_code, 201)
        double = self.client.post(url, {'motif': 'Seconde correction'}, format='json')
        self.assertEqual(double.status_code, 400)
        self.assertIn('déjà été contre-passée', double.json()['error'])
