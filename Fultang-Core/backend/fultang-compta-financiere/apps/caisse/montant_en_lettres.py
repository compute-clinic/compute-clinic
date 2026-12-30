"""Montant en toutes lettres, en français, pour les reçus (feuille de route 2.1)."""
from decimal import Decimal

UNITES = ['zéro', 'un', 'deux', 'trois', 'quatre', 'cinq', 'six', 'sept', 'huit', 'neuf', 'dix', 'onze',
          'douze', 'treize', 'quatorze', 'quinze', 'seize', 'dix-sept', 'dix-huit', 'dix-neuf']
DIZAINES = {2: 'vingt', 3: 'trente', 4: 'quarante', 5: 'cinquante', 6: 'soixante', 8: 'quatre-vingt'}


def _moins_de_cent(n):
    if n < 20:
        return UNITES[n]
    dizaine, unite = divmod(n, 10)
    if dizaine in (7, 9):  # soixante-dix, quatre-vingt-dix : on compte à partir de la dizaine d'avant
        dizaine, unite = dizaine - 1, unite + 10
    base = DIZAINES[dizaine]
    if unite == 0:
        return base + ('s' if dizaine == 8 else '')
    if unite in (1, 11) and dizaine != 8:
        return f"{base} et {UNITES[unite]}"
    return f"{base}-{UNITES[unite]}"


def _moins_de_mille(n, final=True):
    """`final` : rien ne suit dans le même nombre ; « cent » et « vingt » prennent alors leur s."""
    centaines, reste = divmod(n, 100)
    mots = []
    if centaines:
        mot = 'cent' if centaines == 1 else f"{UNITES[centaines]} cent"
        if centaines > 1 and reste == 0 and final:
            mot += 's'
        mots.append(mot)
    if reste:
        texte = _moins_de_cent(reste)
        if reste == 80 and not final:
            texte = 'quatre-vingt'
        mots.append(texte)
    return ' '.join(mots)


def nombre_en_lettres(n):
    n = int(n)
    if n < 0:
        return 'moins ' + nombre_en_lettres(-n)
    if n == 0:
        return UNITES[0]
    milliards, reste = divmod(n, 10 ** 9)
    millions, reste = divmod(reste, 10 ** 6)
    milliers, reste = divmod(reste, 1000)
    mots = []
    # « milliard » et « million » sont des noms : ils s'accordent, et cent/vingt gardent leur s devant eux.
    if milliards:
        mots.append(f"{nombre_en_lettres(milliards)} milliard{'s' if milliards > 1 else ''}")
    if millions:
        mots.append(f"{_moins_de_mille(millions)} million{'s' if millions > 1 else ''}")
    if milliers:
        mots.append('mille' if milliers == 1 else f"{_moins_de_mille(milliers, final=False)} mille")
    if reste:
        mots.append(_moins_de_mille(reste))
    return ' '.join(mots)


def montant_en_lettres(montant, devise='francs CFA'):
    """10000 → « Dix mille francs CFA » ; 1000000 → « Un million de francs CFA »."""
    valeur = Decimal(str(montant or 0))
    entier = int(valeur)
    texte = nombre_en_lettres(entier)
    if entier in (0, 1):
        devise = devise.replace('francs', 'franc')
    lien = ' de ' if entier >= 10 ** 6 and entier % 10 ** 6 == 0 else ' '
    centimes = int((valeur - entier) * 100)
    suite = f" et {nombre_en_lettres(centimes)} centime{'s' if centimes > 1 else ''}" if centimes else ''
    texte = f"{texte}{lien}{devise}{suite}"
    return texte[0].upper() + texte[1:]
