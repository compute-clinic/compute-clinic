# Sprint 1 : compte rendu (services Personnel et Infrastructures)

Date : 14 décembre 2026.
Objectif du sprint : qu'aucun compte ne puisse faire ce que son rôle ne permet pas, et retrouver des tests verts.
Feuille de route : [FEUILLE_DE_ROUTE_infrastructures_personnel.md](FEUILLE_DE_ROUTE_infrastructures_personnel.md).

Les chemins de fichiers ci-dessous partent de `Fultang-Core/`.

---

## 1. Une règle de droits commune aux deux services

**Avant :** la passerelle vérifiait que l'utilisateur était connecté, mais ne regardait jamais son rôle. Les deux services se contentaient de « être connecté » (`IsAuthenticated`). N'importe quel compte (réceptionniste, infirmière, médecin…) pouvait donc créer, modifier et supprimer.

**Maintenant :** chaque service vérifie le rôle de l'appelant avec une nouvelle permission, `EcritureReservee` :

- lecture (GET) : tout compte connecté ;
- écriture (POST, PUT, PATCH, DELETE) : seulement les rôles autorisés, sinon **403**.

Deux groupes de rôles sont définis :

- `ROLES_DIRECTION` : Admin, Directeur, PLATFORM_ADMIN ;
- `ROLES_GESTION_PERSONNEL` : la direction et le ResponsableRH.

| Fichier | Ajout |
|---|---|
| `backend/service-personnel/service_personnel/api/permissions.py` | `ROLES_DIRECTION`, `ROLES_GESTION_PERSONNEL`, `roles_de()`, `est_direction()`, classe `EcritureReservee` |
| `backend/Gestion-Infrastructures/config/permissions.py` | `ROLES_DIRECTION`, `roles_de()`, classe `EcritureReservee` |

---

## 2. Service Personnel : gestion des comptes

Fichier : `backend/service-personnel/service_personnel/api/views.py`

| Sujet | Avant | Maintenant | Où dans le fichier |
|---|---|---|---|
| Modifier un agent (`PATCH /personnel/personnel/<id>/`) | Tout compte connecté pouvait modifier n'importe qui, administrateur compris : nom, e-mail, statut… | Réservé à Admin, Directeur et RH. Les autres reçoivent 403. | `PersonnelViewSet.get_permissions`, `PersonnelViewSet.update` |
| Supprimer un agent (`DELETE /personnel/personnel/<id>/`) | Tout compte connecté pouvait supprimer n'importe quel compte, administrateur compris. | Réservé à Admin, Directeur et RH. Personne ne peut supprimer son propre compte. | `PersonnelViewSet.destroy` |
| Créer un agent (`POST /personnel/personnel/`) | Tout compte connecté pouvait créer un agent, sauf les postes admin, directeur et RH. | Réservé à Admin, Directeur et RH. Les limites du RH restent en place. | `PersonnelViewSet.get_permissions` |
| Ce que le RH peut toucher | Rien ne l'empêchait de modifier ou de supprimer un administrateur, un directeur ou un autre RH. | Le RH reçoit 403 sur ces comptes : seule la direction peut les modifier. | `PersonnelViewSet._refus_si_compte_reserve`, `MODELES_RESERVES_DIRECTION` |
| Définir le mot de passe d'un autre (champ `mot_de_passe` dans une modification) | Accepté pour tout compte connecté. Une réceptionniste pouvait changer le mot de passe de l'administrateur, puis se connecter à sa place. | Seuls l'administrateur et le directeur peuvent le faire. Le RH et les autres reçoivent 403. | `PersonnelViewSet.update` |
| Routes par type de compte (`/admins/`, `/directeurs/`, `/medecins/`, `/infirmieres/`… 11 routes) | Création, modification et suppression ouvertes à tout compte connecté. Créer un administrateur via `/admins/` contournait les règles de `/personnel/`. | Lecture ouverte aux comptes connectés (l'accueil lit la liste des médecins). Écriture réservée à la direction. | nouvelle classe `EcritureDirectionMixin`, ajoutée aux 11 vues (`MedecinViewSet` … `AdminViewSet`) |
| Services hospitaliers (`/services/`) | Modification ouverte à tout compte connecté. La création et la suppression étaient déjà interdites. | Modification réservée à la direction. | `ServiceViewSet.permission_classes` |
| Primes (`/primes/`) | Création, modification et suppression ouvertes à tout compte connecté. | Réservées à Admin, Directeur et RH. | `PrimeViewSet.permission_classes` |

---

## 3. Service Personnel : mots de passe

Fichier : `backend/service-personnel/service_personnel/api/views.py`

| Sujet | Avant | Maintenant | Où dans le fichier |
|---|---|---|---|
| Réinitialiser un mot de passe (`POST /personnel/personnel/reset-password/`) | Tout compte connecté pouvait réinitialiser le mot de passe de n'importe qui à partir de son seul e-mail, et **recevait le nouveau mot de passe dans la réponse**. La recherche se faisait dans tous les établissements. | Réservé à l'administrateur et au directeur, et limité aux comptes de leur établissement. Les autres reçoivent 403. | `PersonnelViewSet.get_permissions`, `PersonnelViewSet.reset_password` |
| Changer son mot de passe (`POST /personnel/personnel/change-password/`) | Le compte visé était désigné par l'e-mail envoyé dans la requête. Connaître l'e-mail et l'ancien mot de passe d'un autre suffisait pour changer le sien. | Le compte visé est **toujours le compte connecté**, identifié par la passerelle (`X-User-ID`). L'e-mail envoyé par le front est ignoré. | `PersonnelViewSet.change_password` (réécrite) |
| Page « Mot de passe oublié » | Le formulaire appelait `reset-password` sans être connecté. Il recevait toujours une erreur 401, donc la page ne fonctionnait pas. | La page explique de contacter l'administrateur, qui remet un mot de passe temporaire. Un vrai lien de réinitialisation est prévu au sprint 3. | `Frontend/src/Pages/Authentication/ForgottenPassword.jsx` (réécrite) |

---

## 4. Service Infrastructures

Fichier : `backend/Gestion-Infrastructures/infrastructures/views.py`

| Sujet | Avant | Maintenant | Où dans le fichier |
|---|---|---|---|
| Bâtiments, étages, salles, types de bâtiment, types de salle | Tout compte connecté pouvait créer, modifier et supprimer, par exemple supprimer un bâtiment depuis un compte de réceptionniste. | Lecture ouverte aux comptes connectés (accueil, soins). Écriture réservée à Admin, Directeur et PLATFORM_ADMIN. Les autres reçoivent 403. | nouvelle liste `PERMISSIONS_INFRASTRUCTURES`, appliquée aux 5 vues |

---

## 5. Bugs corrigés au passage

| Bug | Avant | Maintenant | Fichier |
|---|---|---|---|
| Le compte RH ne se connectait pas | La recherche par e-mail à la connexion parcourait 11 types de comptes, mais pas `ResponsableRH`. `rh@fultang.local` recevait « identifiants invalides ». | `ResponsableRH` est ajouté à la recherche, et le compte RH se connecte. | `backend/service-personnel/service_personnel/api/views.py`, `AuthVerifyView.post` |
| Créer une salle sans capacité | La base refusait l'enregistrement et l'API répondait **500** (erreur serveur). | L'API répond **400**, avec le message « La capacité (nombre de places) est obligatoire. » | `backend/Gestion-Infrastructures/infrastructures/serializers.py`, `SalleSerializer.validate` |

---

## 6. Tests

| Service | Avant | Maintenant | Fichier |
|---|---|---|---|
| Personnel | 84 tests, dont 5 en échec : ces tests n'envoyaient pas la date d'embauche, devenue obligatoire. | **102 tests, tous OK.** Les 5 sont corrigés, et 18 nouveaux tests couvrent les droits et la connexion RH. | `backend/service-personnel/service_personnel/api/tests.py` : classes `DroitsParRoleTests` et `ConnexionResponsableRHTests` |
| Infrastructures | 52 tests, dont 7 en échec (401) : ces tests n'envoyaient pas l'identité attendue de la passerelle. | **58 tests, tous OK.** Les 7 sont corrigés, et 6 nouveaux tests couvrent les droits et la capacité obligatoire. | `backend/Gestion-Infrastructures/infrastructures/tests.py` : classe `DroitsParRoleTests` et test `test_create_salle_sans_capacite_renvoie_400` |
| Conteneur de tests des infrastructures | Il se lançait à chaque démarrage du projet et s'arrêtait en erreur. | Il ne démarre plus avec le projet. On lance les tests à la demande : `docker compose --profile tests run --rm test_runner`. | `backend/Gestion-Infrastructures/docker-compose.yml` |

Vérifications faites en plus :

- **15 contrôles à travers la passerelle** avec les comptes de démo réceptionniste, administrateur et RH, tous OK. Les essais d'écriture visaient un agent inexistant ou envoyaient une requête vide, pour qu'aucune donnée de démo ne puisse être modifiée.
- **`./demarrer.sh tester`** : les 5 comptes de démonstration fonctionnent.

---

## 7. Liste des fichiers modifiés

| Fichier | Nature de la modification |
|---|---|
| `backend/service-personnel/service_personnel/api/permissions.py` | Ajout des groupes de rôles et de la permission `EcritureReservee` |
| `backend/service-personnel/service_personnel/api/views.py` | Droits sur toutes les routes d'écriture, `reset-password`, `change-password`, connexion RH |
| `backend/service-personnel/service_personnel/api/tests.py` | 5 tests corrigés, 18 tests ajoutés |
| `backend/Gestion-Infrastructures/config/permissions.py` | Ajout du groupe de rôles et de la permission `EcritureReservee` |
| `backend/Gestion-Infrastructures/infrastructures/views.py` | Droits sur les 5 routes |
| `backend/Gestion-Infrastructures/infrastructures/serializers.py` | Capacité obligatoire à la création d'une salle |
| `backend/Gestion-Infrastructures/infrastructures/tests.py` | 7 tests corrigés, 6 tests ajoutés |
| `backend/Gestion-Infrastructures/docker-compose.yml` | Conteneur de tests rangé dans le profil `tests` |
| `Frontend/src/Pages/Authentication/ForgottenPassword.jsx` | Page remplacée par un message « contactez votre administrateur » |
| `backend/FEUILLE_DE_ROUTE_infrastructures_personnel.md` | Feuille de route, avec l'avancement du sprint 1 |

Ne fait pas partie du sprint 1 : l'allongement des délais de téléchargement dans les `Dockerfile`, fait pour réussir l'installation sur une connexion lente.

---

## 8. Reste à faire pour clore le sprint

- Reconstruire l'image du front pour publier la nouvelle page « Mot de passe oublié ». Cela demande de libérer de la place sur le disque.
- Parcourir à la main les tableaux de bord Admin et RH dans l'interface, pour repérer une action devenue refusée qui y serait encore proposée.
- Commiter le sprint sur la branche `essai-correction-compta-matiere`.
