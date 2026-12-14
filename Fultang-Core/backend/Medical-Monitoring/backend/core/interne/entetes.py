"""Lecture des en-têtes d'identité posés par la passerelle.

La passerelle envoie chaque valeur texte deux fois : « X-...-Enc » (UTF-8 encodé
en pourcent, sans perte) et l'en-tête d'origine en latin-1. On lit d'abord la
version encodée, pour que « Hélène » ou « Maternité » arrivent intacts.
"""
from urllib.parse import unquote


def entete(request, nom):
    """entete(request, "X-User-Nom") -> valeur décodée, ou "" si absente."""
    if request is None:
        return ""
    meta = getattr(request, "META", {}) or {}
    cle = "HTTP_" + nom.upper().replace("-", "_")
    encode = meta.get(cle + "_ENC")
    if encode:
        try:
            return unquote(encode, errors="strict")
        except UnicodeDecodeError:
            pass
    return meta.get(cle) or ""
