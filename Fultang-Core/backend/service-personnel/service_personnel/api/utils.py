"""
utils.py — Petits utilitaires partagés du module `api`, sans dépendance
circulaire entre `serializers.py` et `views.py`.
"""
import secrets
import string


def generate_temporary_password():
    """
    Mot de passe temporaire — même style que celui déjà utilisé par
    `reset_password` (views.py) et par la création du compte administrateur
    initial d'un tenant (`CreateFirstAdminView`) : un seul mécanisme de
    génération de mot de passe temporaire dans tout ce service, jamais
    dupliqué avec une logique différente.
    """
    # Avant : « Fultang@ » + 3 chiffres, soit 900 valeurs, devinable malgré la
    # limite de connexions. Tirage cryptographique : 6 caractères alphanumériques
    # et un chiffre (plus de 10^11 valeurs), en gardant le style connu de l'équipe
    # et les règles de la fenêtre de changement (majuscule, minuscule, chiffre,
    # caractère spécial, 8 caractères au moins).
    alphabet = string.ascii_letters + string.digits
    corps = ''.join(secrets.choice(alphabet) for _ in range(6))
    return f"Fultang@{corps}{secrets.randbelow(10)}"
