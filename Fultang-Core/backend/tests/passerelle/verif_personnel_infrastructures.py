"""Vérification du personnel et des infrastructures à travers la passerelle (ticket IP-S1-01).

À lancer sur une pile démarrée (./demarrer.sh), depuis n'importe quel dossier :
    python3 Fultang-Core/backend/tests/passerelle/verif_personnel_infrastructures.py

- Partie A : ce qui marche déjà. Un échec ici est une régression : le script se termine avec le code 1.
- Partie B : ce qui reste à corriger (droits par rôle, nom du service des salles). Le script dit seulement
  « OUVERT » ou « FERMÉ » ; il ne compte pas comme un échec tant que le ticket n'est pas livré.

Aucune donnée n'est modifiée : les sondes d'écriture visent un identifiant ou une adresse qui n'existent pas.
La passerelle accepte 5 connexions par minute : le script attend une minute entre deux séries,
et il faut attendre une minute après ./demarrer.sh (qui en utilise 5).
Comptes : ceux de démonstration (Fultang-Core/credentials.md).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

PASSERELLE = os.environ.get("PASSERELLE", "http://127.0.0.1:8080")
MDP = "Fultang@123"
MDP_ADMIN = "adminpass"
LIMITE_CONNEXIONS = 5

regressions = []


def appel(methode, chemin, jeton=None, corps=None):
    donnees = json.dumps(corps).encode() if corps is not None else None
    requete = urllib.request.Request(PASSERELLE + chemin, data=donnees, method=methode)
    requete.add_header("Content-Type", "application/json")
    if jeton:
        requete.add_header("Authorization", f"Bearer {jeton}")
    try:
        with urllib.request.urlopen(requete, timeout=20) as reponse:
            brut = reponse.read()
            return reponse.status, (json.loads(brut) if brut else None)
    except urllib.error.HTTPError as erreur:
        brut = erreur.read()
        try:
            return erreur.code, json.loads(brut)
        except ValueError:
            return erreur.code, brut[:200].decode(errors="replace")
    except OSError as erreur:
        return None, str(erreur)


def verifier(libelle, condition, detail=""):
    print(f"  [{'OK' if condition else 'RÉGRESSION'}] {libelle}" + (f" : {detail}" if detail else ""))
    if not condition:
        regressions.append(libelle)


def constat(libelle, ferme, detail=""):
    print(f"  [{'FERMÉ' if ferme else 'OUVERT'}] {libelle}" + (f" : {detail}" if detail else ""))


def liste(corps):
    return corps if isinstance(corps, list) else (corps or {}).get("results", [])


# (adresse, mot de passe, appel métier qui suit la connexion, libellé)
COMPTES = [
    ("rh@fultang.local", MDP, "/personnel/personnel/", "RH"),
    ("admin@fultang.local", MDP_ADMIN, "/infrastructure/salles/", "Administrateur"),
    ("dg@fultang.local", MDP, "/personnel/services/", "Directeur"),
    ("claire.b@fultang.local", MDP, "/medical/patients/", "Réception (service accentué)"),
    ("alain.kengne@fultang.local", MDP, "/medical/visites/", "Généraliste (service accentué)"),
    ("marie.ateba@fultang.local", MDP, "/medical/patients/", "Infirmière de Maternité"),
    ("paul.talla@fultang.local", MDP, "/compta-financiere/api/quittances/", "Caissier"),
    ("i.njoya@fultang.local", MDP, "/compta-financiere/api/quittances/", "Comptable financière"),
    ("a.matiere@fultang.local", MDP, "/personnel/services/", "Comptable matière"),
]


def main():
    print(f"Passerelle : {PASSERELLE}\n")
    print("A. Connexion de chaque profil, suivie d'un appel métier")
    sessions = {}
    for rang, (adresse, mdp, chemin, libelle) in enumerate(COMPTES):
        if rang and rang % LIMITE_CONNEXIONS == 0:
            print("  (attente d'une minute : 5 connexions par minute à la passerelle)")
            time.sleep(61)
        code, corps = appel("POST", "/auth/login", corps={"email": adresse, "password": mdp})
        if code != 200:
            verifier(f"{libelle} se connecte", False, f"{code} {corps}")
            continue
        sessions[adresse] = corps
        code_metier, _ = appel("GET", chemin, corps["access_token"])
        roles = corps.get("user", {}).get("roles")
        verifier(f"{libelle} se connecte et travaille", code_metier == 200, f"rôles {roles}, GET {chemin} : {code_metier}")

    rh = sessions.get("rh@fultang.local")
    if rh:
        print("\nA. Personnel")
        code, corps = appel("GET", "/personnel/postes/", rh["access_token"])
        verifier("Catalogue des postes", code == 200 and bool(corps), f"{code}, {len(corps) if isinstance(corps, list) else corps}")
        code, corps = appel("GET", "/personnel/personnel/", rh["access_token"])
        agents = {a.get("email"): a for a in liste(corps)}
        verifier("Le RH voit le personnel", code == 200 and bool(agents), f"{len(agents)} agents")
        attendus = {"i.njoya@fultang.local": "comptable", "paul.talla@fultang.local": "caissier",
                    "a.matiere@fultang.local": "comptable_matiere"}
        for adresse, poste in attendus.items():
            agent = agents.get(adresse, {})
            verifier(f"Poste de {adresse}", agent.get("poste") == poste,
                     f"{agent.get('poste')} ({agent.get('poste_libelle')})")
        code, _ = appel("POST", "/auth/refresh", corps={"refresh_token": rh["refresh_token"]})
        verifier("Renouvellement du jeton", code == 200, str(code))
    admin = sessions.get("admin@fultang.local")
    if admin:
        # IP-S1-06 : l'arborescence répond toujours, même vide.
        code, corps = appel("GET", "/infrastructure/arborescence/", admin["access_token"])
        totaux = corps.get("totaux", {}) if isinstance(corps, dict) else {}
        verifier("Arborescence des infrastructures", code == 200 and "batiments" in (corps or {}),
                 f"{code}, {totaux.get('batiments')} bâtiment(s), {totaux.get('salles')} salle(s)")

    print("\nB. Reste à corriger (ne compte pas comme un échec)")
    accueil = sessions.get("claire.b@fultang.local")
    if accueil:
        jeton = accueil["access_token"]
        code, _ = appel("PATCH", f"/personnel/personnel/{uuid.uuid4()}/", jeton, {"nom": "x"})
        constat("Réception refusée en modification d'un agent (AH-29)", code == 403, f"réponse {code}, 403 attendu")
        code, _ = appel("DELETE", "/infrastructure/salles/999999/", jeton)
        constat("Réception refusée en suppression d'une salle (AH-29)", code == 403, f"réponse {code}, 403 attendu")
        code, _ = appel("POST", "/personnel/personnel/reset-password/", jeton,
                        {"email": "personne-inexistante@exemple.invalid"})
        constat("Réception refusée en réinitialisation d'un mot de passe", code == 403, f"réponse {code}, 403 attendu")
    if admin:
        code, corps = appel("GET", "/infrastructure/salles/", admin["access_token"])
        noms = sorted({str(s.get("service_nom")) for s in liste(corps)})
        constat("Les salles portent le nom de leur service (IP-S1-06)",
                code == 200 and not any(n.startswith("Service #") for n in noms), ", ".join(noms))

    print()
    if regressions:
        print(f"RÉGRESSION : {len(regressions)} point(s) : " + " ; ".join(regressions))
        return 1
    print("Rien de cassé dans la partie A.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
