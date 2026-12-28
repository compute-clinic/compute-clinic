"""
Paramétrage comptable : quel compte et quel journal pour quel rôle.
Feuille de route compta financière, 1.5 (contrôle du plan de comptes).

C'est le SEUL endroit du module où figurent des numéros de compte par défaut.
Le code métier demande un rôle (« caisse », « produits_prestations »…), jamais
un numéro. Chaque établissement peut remplacer le compte d'un rôle par une
ligne ParametreCompte dans sa propre base.

Contrôles faits à chaque résolution :
- le compte existe et est actif ;
- il appartient à la classe attendue pour ce rôle (un compte de caisse n'est
  jamais utilisé pour une créance client, par exemple).
"""
from django.core.exceptions import ValidationError

# rôle → (numéro par défaut, classe attendue, explication)
COMPTES_PAR_DEFAUT = {
    'caisse':               ('571', '5', "Caisse : argent liquide détenu par l'établissement"),
    'banque':               ('521', '5', "Banque : compte bancaire de l'établissement"),
    'mobile_money':         ('521', '5', "Encaissements Mobile Money (reçus sur le compte bancaire)"),
    'clients':              ('411', '4', "Clients et patients : ce qu'ils doivent à l'établissement"),
    'fournisseurs':         ('401', '4', "Fournisseurs : ce que l'établissement leur doit"),
    'achats':               ('601', '6', "Achats de médicaments et de fournitures"),
    'charges_diverses':     ('62',  '6', "Services extérieurs et autres charges"),
    # Écart relevé (1.5) : en SYSCOHADA, les salaires relèvent de la classe 66
    # (661) et le compte 64 regroupe les impôts et taxes. Le plan de démonstration
    # nomme 641 « Salaires » : conservé ici pour ne pas casser l'existant, à
    # corriger par paramétrage (ParametreCompte) dès que 661 existe dans le plan.
    'salaires':             ('641', '6', "Rémunérations du personnel"),
    'produits_prestations': ('706', '7', "Prestations de services : ce que la clinique facture"),
    'report_a_nouveau':     ('12',  '1', "Report à nouveau : résultat reporté d'un exercice à l'autre"),
    # Clôture de caisse (2.4) : SYSCOHADA, 658 charges diverses et 758 produits divers.
    'ecart_caisse_manquant':  ('658', '6', "Écart de caisse : il manque de l'argent au comptage"),
    'ecart_caisse_excedent':  ('758', '7', "Écart de caisse : il y a trop d'argent au comptage"),
}

# Produit crédité à la facturation d'un patient, par type de recette (2.2). Ces rôles
# sont FACULTATIFS : sans ligne ParametreCompte, le compte est celui des prestations de
# ce type au catalogue de l'établissement, puis le rôle « produits_prestations ».
# Aucun numéro par défaut ici : les plans en place ne donnent pas le même sens à 705 et 706.
TYPES_RECETTE = ('consultation', 'hospitalisation', 'laboratoire', 'pharmacie', 'imagerie', 'chirurgie', 'autre')

# rôle → code du journal
JOURNAUX_PAR_DEFAUT = {
    'caisse': 'JC',
    'banque': 'JB',
    'mobile_money': 'JMM',
    'ventes': 'JV',
    'achats': 'JA',
    'operations_diverses': 'JOD',
    'contre_passation': 'JOD',
    'report_a_nouveau': 'JRN',
}

# Mode de paiement d'une quittance → rôle du compte de trésorerie débité.
TRESORERIE_PAR_MODE_QUITTANCE = {
    'especes': 'caisse',
    'cheque': 'banque',
    'carte': 'banque',
    'mobile_money': 'mobile_money',
    'virement': 'banque',
    'assurance': 'clients',  # la créance sur l'assureur reste à recouvrer
}

# Mode de paiement d'un règlement → rôle du journal qui reçoit l'écriture (2.1).
JOURNAL_PAR_MODE_QUITTANCE = {
    'especes': 'caisse',
    'cheque': 'banque',
    'carte': 'banque',
    'mobile_money': 'mobile_money',
    'virement': 'banque',
    'assurance': 'operations_diverses',
}

# Mode de paiement d'un ordre de paiement → rôle du compte de trésorerie crédité.
TRESORERIE_PAR_MODE_DECAISSEMENT = {
    'caisse': 'caisse',
    'cheque': 'banque',
    'virement': 'banque',
}

# Type de sortie d'un ordre de paiement → rôle du compte débité.
CHARGE_PAR_TYPE_SORTIE = {
    'fournisseur': 'fournisseurs',
    'salaire': 'salaires',
    'remboursement': 'clients',
    'charge': 'charges_diverses',
}


class ParametrageIncomplet(ValidationError):
    """Le compte ou le journal d'un rôle est introuvable ou mal classé."""


def compte(cle):
    """Compte comptable à utiliser pour un rôle (paramétrage de l'établissement, sinon défaut)."""
    from apps.comptabilite.models import CompteComptable, ParametreCompte

    if cle not in COMPTES_PAR_DEFAUT:
        raise ParametrageIncomplet(f"Rôle comptable inconnu : « {cle} ».")
    numero, classe_attendue, _ = COMPTES_PAR_DEFAUT[cle]

    parametre = ParametreCompte.objects.select_related('compte').filter(cle=cle).first()
    if parametre:
        choisi = parametre.compte
        origine = "paramétré"
    else:
        choisi = (
            CompteComptable.objects.filter(numero_compte=numero, actif=True).first()
            or CompteComptable.objects.filter(numero_compte__startswith=numero, actif=True)
            .order_by('numero_compte').first()
        )
        origine = "par défaut"

    if choisi is None:
        raise ParametrageIncomplet(
            f"Plan comptable incomplet : aucun compte actif {numero} pour le rôle « {cle} »."
        )
    if not choisi.actif:
        raise ParametrageIncomplet(
            f"Le compte {choisi.numero_compte} ({origine}) du rôle « {cle} » est désactivé."
        )
    if choisi.classe != classe_attendue:
        raise ParametrageIncomplet(
            f"Le compte {choisi.numero_compte} ({origine}) est de classe {choisi.classe} : "
            f"le rôle « {cle} » exige un compte de classe {classe_attendue}."
        )
    return choisi


def compte_produit(type_recette):
    """Compte de produit (classe 7) crédité pour un type de recette facturé à un patient."""
    from apps.comptabilite.models import ParametreCompte, PrestationDeService

    parametre = ParametreCompte.objects.select_related('compte').filter(cle=f'produits_{type_recette}').first()
    if parametre:
        choisi = parametre.compte
        if not choisi.actif or choisi.classe != '7':
            raise ParametrageIncomplet(
                f"Le compte {choisi.numero_compte} du rôle « produits_{type_recette} » doit être un compte "
                "de produit (classe 7) actif."
            )
        return choisi
    prestation = (
        PrestationDeService.objects.select_related('compte_comptable')
        .filter(type_prestation=type_recette, actif=True, compte_comptable__classe='7', compte_comptable__actif=True)
        .order_by('code').first()
    )
    return prestation.compte_comptable if prestation else compte('produits_prestations')


def journal(cle):
    """Journal à utiliser pour un rôle."""
    from apps.comptabilite.models import Journal

    if cle not in JOURNAUX_PAR_DEFAUT:
        raise ParametrageIncomplet(f"Rôle de journal inconnu : « {cle} ».")
    code = JOURNAUX_PAR_DEFAUT[cle]
    trouve = Journal.objects.filter(code=code).first()
    if trouve is None:
        raise ParametrageIncomplet(f"Le journal {code} (rôle « {cle} ») n'existe pas.")
    return trouve


def etat_de_conformite():
    """
    État de conformité du paramétrage (feuille de route 1.5) : pour chaque rôle,
    le compte retenu, son origine et l'éventuelle anomalie.
    """
    from apps.comptabilite.models import ParametreCompte

    parametres = set(ParametreCompte.objects.values_list('cle', flat=True))
    resultat = []
    for cle, (numero, classe, explication) in COMPTES_PAR_DEFAUT.items():
        ligne = {
            'cle': cle,
            'explication': explication,
            'numero_par_defaut': numero,
            'classe_attendue': classe,
            'origine': 'paramétré' if cle in parametres else 'par défaut',
        }
        try:
            c = compte(cle)
            ligne.update({'compte': c.numero_compte, 'libelle': c.libelle, 'conforme': True, 'anomalie': None})
        except ParametrageIncomplet as exc:
            ligne.update({'compte': None, 'libelle': None, 'conforme': False, 'anomalie': exc.messages[0]})
        resultat.append(ligne)
    return resultat
