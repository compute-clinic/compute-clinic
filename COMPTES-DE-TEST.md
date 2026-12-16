# Comptes de test de ComputeClinic

Tous ces comptes sont créés par les données de démonstration (`./demarrer.sh`, ou `demarrer.bat` sous Windows).
Ils appartiennent à l'hôpital principal, **Hôpital Fultang**.

- Interface : <http://localhost:5173>
- Mot de passe : **`Fultang@123`**, sauf les trois comptes signalés dans les tableaux.
- La passerelle accepte **5 connexions par minute**. Au-delà, elle répond « Rate limit exceeded » : attendez une minute.

## Parcours patient

| Étape | Nom | Compte | Service |
|---|---|---|---|
| Accueil | Claire Biyogo | `claire.b@fultang.local` | Consultation générale |
| Accueil des urgences | Nelly Nkomo | `nelly@recept.com` | Urgences |
| Caisse | Paul Talla | `paul.talla@fultang.local` | Administration |
| Infirmière | Grace Owona | `grace.owona@fultang.local` | Consultation générale |
| Infirmière | Fatou Ndongo | `fatou.ndongo@fultang.local` | Chirurgie |
| Infirmière | Marie Ateba | `marie.ateba@fultang.local` | Maternité |
| Infirmière | Aimée Fouda | `aimee.fouda@fultang.local` | Neurologie |
| Infirmière | Inès Menga | `ines.menga@fultang.local` | Urgences |
| Médecin généraliste | Dr Alain Kengne | `alain.kengne@fultang.local` | Consultation générale |
| Médecin spécialiste | Dr Jean Dupont | `jean.dupont@fultang.local` — mot de passe **`password123`** | Chirurgie (chirurgie cardiaque) |
| Médecin spécialiste | Dr Sophie Mballa | `sophie.mballa@fultang.local` | Neurologie |
| Laboratoire | Luc Kamga | `luc.kamga@fultang.local` | Laboratoire |
| Pharmacie | Sylvie Ekani | `sylvie.ekani@fultang.local` | Pharmacie |
| Pharmacie | Pierre Dupont | `pharmacien@fultang.local` | Pharmacie |

Une infirmière ne voit que les patients de son service : pour un patient orienté vers la chirurgie, connectez-vous avec Fatou Ndongo.

## Gestion de l'établissement

| Rôle | Nom | Compte |
|---|---|---|
| Directeur | Directeur Fultang | `dg@fultang.local` |
| Administrateur de l'établissement | Admin Global | `admin@fultang.local` — mot de passe **`adminpass`** |
| Comptable financière | Isabelle Njoya | `i.njoya@fultang.local` |
| Comptable matière | Alice Manga | `a.matiere@fultang.local` |
| Ressources humaines | Sandrine Mvondo | `rh@fultang.local` |

## Plateforme

| Rôle | Compte |
|---|---|
| Administrateur de la plateforme (tous les établissements) | `platform-admin@fultang.local` — mot de passe **`PlatformAdmin2026!`** |

Ces mots de passe ne servent qu'aux essais : ils ne doivent jamais être utilisés sur une installation réelle.
