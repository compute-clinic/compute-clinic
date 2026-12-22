# Feuille de route : services Personnel et Infrastructures

Durée : 3 semaines, un sprint par semaine.
Périmètre : `service-personnel/` et `Gestion-Infrastructures/`.
État de départ : branche `essai-correction-compta-matiere`, décembre 2026.

## 1. Constat

### Point commun aux deux services

La passerelle (`api-gateway`) vérifie le jeton de connexion, puis transmet l'identité et les rôles dans les en-têtes `X-User-ID` et `X-User-Roles`. **Elle ne filtre aucune route par rôle.** Chaque service doit donc vérifier lui-même qui a le droit de faire quoi. Or les deux services se contentent presque partout de `IsAuthenticated` : il suffit d'être connecté, quel que soit le rôle.

### Service Personnel

| # | Problème | Gravité | Où |
|---|---|---|---|
| P1 | N'importe quel compte connecté (réceptionniste, infirmière…) peut modifier n'importe quel agent : e-mail, statut et même **mot de passe** (champ `mot_de_passe` accepté par `update`). Il peut aussi **supprimer** n'importe quel compte, administrateur compris. | Critique | `api/views.py`, `PersonnelViewSet.update` / `destroy` |
| P2 | `reset-password` : tout compte connecté peut réinitialiser le mot de passe d'un autre à partir de son seul e-mail, et **reçoit le nouveau mot de passe dans la réponse**. La recherche ne filtre pas par établissement. La page « Mot de passe oublié » appelle cette route sans être connectée : elle reçoit donc un 401. La fonction est en même temps dangereuse et inutilisable. | Critique | `PersonnelViewSet.reset_password` ; `Frontend/src/Pages/Authentication/ForgottenPassword.jsx` |
| P3 | Les routes par type de compte (`/admins/`, `/directeurs/`, `/medecins/`…) et `/primes/` sont ouvertes en création, modification et suppression à tout compte connecté. Créer un administrateur via `/admins/` contourne la règle `POSTES_RESERVES_HR` appliquée sur `/personnel/`. | Critique | `MedecinViewSet` … `AdminViewSet`, `PrimeViewSet` |
| P4 | 12 tables séparées, une par poste (héritage abstrait). Chaque recherche d'un agent parcourt les 12 tables : la liste des 12 modèles est recopiée 5 fois. Un même e-mail peut exister dans deux tables. La liste générale n'est pas paginée. | Haute | `api/models.py`, `api/views.py` |
| P5 | Matricule tiré au hasard sur 4 chiffres (`FULT-MED-4821`) : un doublon déclenche une erreur 500 à cause de la contrainte d'unicité. Les numéros d'ordre et de licence générés sont fictifs. | Moyenne | `generate_matricule`, `PersonnelViewSet.create` |
| P6 | `dependencies` renvoie toujours 0 session, 0 consultation et 0 rendez-vous : le contrôle avant suppression est factice. | Moyenne | `PersonnelViewSet.dependencies` |
| P7 | `views.py` fait 1 549 lignes, avec une sérialisation écrite à la main et une logique par poste dupliquée entre création et modification. | Maintenance | `api/views.py` |

### Service Infrastructures

| # | Problème | Gravité | Où |
|---|---|---|---|
| I1 | Tout compte connecté peut créer, modifier et supprimer bâtiments, étages et salles. | Critique | `infrastructures/views.py` |
| I2 | 7 tests sur 52 échouent (401) : les tests n'envoient pas l'identité attendue de la passerelle. Le conteneur `test_runner` se relance à chaque démarrage. | Haute | `infrastructures/tests.py`, `docker-compose.yml` |
| I3 | `Batiment.responsable_id` est un **entier**, alors que les identifiants du personnel sont des **UUID** : impossible d'y mettre un vrai agent. `Salle.service_id` n'est relié à rien : `service_nom` affiche « Service #3 ». | Haute | `models.py`, `serializers.py` |
| I4 | Aucune contrainte d'unicité : deux étages n°1 dans le même bâtiment, deux salles 101 au même étage. `nb_etages` n'est pas lié aux étages réels. Les places disponibles sont saisies à la main et le statut n'en découle pas. Les lits ne sont qu'un nombre : on ne peut pas affecter un lit à un patient. | Moyenne | `models.py` |
| I5 | Créer une salle sans étage fabrique en silence un bâtiment « Hôpital Central » et son étage. | Moyenne | `SalleSerializer.create` |
| I6 | Configuration de développement : `DEBUG=True`, clé secrète et mot de passe de base de données écrits dans le code, `runserver`. | À traiter avant production | `config/settings.py`, `docker-compose.yml` |

## 2. Plan sur 3 semaines

### Sprint 1 (semaine 1) : verrouiller les droits et retrouver des tests verts

Objectif : plus aucun compte ne peut faire ce que son rôle ne permet pas.

1. **Permissions par rôle**, dans un module `permissions.py` pour chaque service :
   - Personnel :
     - créer, modifier ou supprimer un agent est réservé à Admin, Directeur et ResponsableRH, avec les limites déjà prévues pour le RH (pas de compte admin, directeur ou RH) ;
     - la lecture reste ouverte aux comptes connectés, car le front lit la liste des médecins depuis l'accueil et les soins ;
     - un agent ne peut changer que **son propre** mot de passe : l'e-mail est pris dans l'identité transmise par la passerelle, pas dans le corps de la requête.
   - Infrastructures : écriture réservée à Admin et Directeur, lecture ouverte aux comptes connectés.
2. **`reset-password`** : réservé à Admin et Directeur, limité à leur établissement. La route ne renvoie le mot de passe temporaire qu'à eux. La page « Mot de passe oublié » affiche « contactez votre administrateur » en attendant le sprint 3.
3. **Tests** :
   - corriger les 7 tests d'infrastructures ;
   - ajouter un test par règle de droit (« la réceptionniste reçoit 403 sur… »).
   - sortir `test_runner` du démarrage normal (profil Compose `tests`).
4. Vérifier dans l'interface que chaque tableau de bord fonctionne encore avec les 5 comptes de test.

Terminé quand : tous les tests passent, chaque règle a son test, et `./demarrer.sh tester` est vert.

**Avancement du sprint 1 (14 décembre 2026)**

- [x] Permissions par rôle : `EcritureReservee`, `ROLES_DIRECTION` et `ROLES_GESTION_PERSONNEL` dans `api/permissions.py` (Personnel) et `config/permissions.py` (Infrastructures).
- [x] Personnel :
  - routes par type (`/admins/`, `/medecins/`…), `/services/` et `/primes/` en écriture réservée ;
  - sur `/personnel/`, le RH ne touche ni aux comptes de direction/RH, ni aux mots de passe ;
  - personne ne peut supprimer son propre compte.
- [x] `reset-password` réservé à la direction, limité à son établissement. `change-password` vise le compte connecté (`X-User-ID`) : l'e-mail envoyé dans le corps est ignoré.
- [x] Infrastructures : écriture réservée à Admin, Directeur et PLATFORM_ADMIN.
- [x] Tests :
  - Personnel : 102 tests OK, dont 18 nouveaux. Les 5 qui échouaient déjà (date d'embauche manquante) sont corrigés.
  - Infrastructures : 58 tests OK, dont 6 nouveaux. Les 7 qui échouaient en 401 sont corrigés.
- [x] `test_runner` des infrastructures déplacé dans le profil Compose `tests` : `docker compose --profile tests run --rm test_runner`.
- [x] Page « Mot de passe oublié » : affiche « contactez votre administrateur ».
- [x] Corrigé au passage :
  - le compte RH ne pouvait pas se connecter (`ResponsableRH` absent de la recherche par e-mail) ;
  - créer une salle sans capacité répondait 500 au lieu de 400.
- [x] Vérifié à travers la passerelle avec les comptes réceptionniste, admin et RH : 15 contrôles OK.
- [ ] Reconstruire l'image du front pour publier la nouvelle page « Mot de passe oublié » (manque de place sur le disque).
- [ ] Parcourir à la main les tableaux de bord Admin et RH dans l'interface.

### Sprint 2 (semaine 2) : des données fiables

1. **Personnel** :
   - matricule séquentiel par établissement et par poste (`FULT-MED-0001`), sans doublon possible ;
   - e-mail unique tous postes confondus ;
   - pagination et filtres faits en base ;
   - `dependencies` interroge vraiment le suivi médical, ou disparaît.
2. **Infrastructures** :
   - contraintes d'unicité étage/bâtiment et numéro/étage ;
   - plus de création silencieuse d'« Hôpital Central » ;
   - `responsable_id` passe en UUID (migration) ;
   - `service_id` est validé auprès du service Personnel, et `service_nom` affiche le vrai nom.
3. Mettre à jour les données de démonstration et les tests.

Terminé quand : les migrations passent sur une base de démonstration, et aucun doublon ni « Service #3 » ne reste visible dans l'interface.

**Avancement du sprint 2 (14 décembre 2026).** Détail dans [SPRINT2_compte_rendu.md](SPRINT2_compte_rendu.md).

- [x] Matricule séquentiel par poste (`INF006`, `PHA001`), refus clair d'un matricule déjà pris.
- [x] E-mail unique tous postes confondus, sur `/personnel/` et sur les 11 routes par type.
- [x] Liste : filtres poste et catégorie appliqués avant la requête, pagination sur demande (`?page=`).
- [x] Route factice `dependencies` supprimée, ainsi que les numéros d'ordre et de licence inventés.
- [x] Infrastructures :
  - unicité étage/bâtiment et numéro de salle/étage ;
  - plus de bâtiment ni de type fabriqué en silence ;
  - `responsable_id` en UUID vérifié auprès du service Personnel (migration `0006`) ;
  - le service d'une salle est vérifié, et son vrai nom est affiché.
- [x] Tests : Personnel 115 OK, Infrastructures 71 OK. Vérifié en lecture seule sur le projet qui tourne.
- [ ] Reporté au sprint 3 :
  - `nb_etages` calculé à partir des étages réels ;
  - sélecteur d'étage et choix du responsable dans l'interface (reconstruction du front).

### Sprint 3 (semaine 3) : structure et fonctions manquantes

1. **Personnel** :
   - découper `views.py` en modules ;
   - une seule table de correspondance entre poste, modèle et service fonctionnel au lieu de 5 listes ;
   - « Mot de passe oublié » par lien à usage unique, sur le modèle de l'activation admin qui existe déjà.
2. **Infrastructures** :
   - entité **Lit** (numéro, statut, salle), avec occupation et libération appelées par le suivi médical ;
   - places disponibles calculées au lieu d'être saisies.
3. **Réglages de production** pour les deux services : clé secrète et mots de passe en variables d'environnement, `DEBUG` désactivé, serveur gunicorn.
4. Documentation des routes et démonstration de fin de sprint.

Terminé quand : un lit peut être affecté puis libéré depuis l'interface, et la page « Mot de passe oublié » fonctionne de bout en bout.

**Avancement du sprint 3 (14 décembre 2026).** Détail dans [SPRINT3_compte_rendu.md](SPRINT3_compte_rendu.md).

- [x] Personnel : `views.py` découpé en 6 modules (`api/views/`).
- [x] Personnel : table unique `POSTES` (`registre_personnel.py`) au lieu de 6 listes.
- [x] Personnel : « Mot de passe oublié » par lien à usage unique (1 heure, empreinte seule en base, 3 demandes par heure).
- [x] Infrastructures : entité `Lit`, occupation et libération appelées par le Suivi médical (affectation de chambre, sortie).
- [x] Infrastructures : places disponibles et nombre d'étages calculés.
- [x] Suivi médical : `room_id` en entier (l'affectation de chambre échouait).
- [x] Réglages de production : `DJANGO_ENV=production`, clé et mots de passe obligatoires dans l'environnement, `DEBUG` coupé, gunicorn.
- [x] Interface : page Chambres refaite (bâtiment puis étage, création de bâtiment et d'étage, lits), vrais lits libres pour l'infirmière, pages mot de passe oublié et réinitialisation.
- [x] Tests : Personnel 132 OK, Infrastructures 94 OK, Suivi médical 12 nouveaux OK.
- [ ] Reconstruire les images frontend, Personnel et Infrastructures (place disque) : nécessaire pour voir l'interface et pour gunicorn.
- [ ] Démonstration dans l'interface : affecter puis libérer un lit, réinitialiser un mot de passe.
- [ ] Mot de passe oublié depuis un sous-domaine d'établissement : la passerelle doit transmettre l'établissement pour cette route publique.

## 3. Risques

- **Le front suppose des droits larges.** Certaines pages lisent ou écrivent avec un compte qui n'aura plus le droit après le sprint 1. Pour chaque règle ajoutée, on cherche dans `Frontend/src` les appels concernés avant de fusionner.
- **Disque de la machine de développement presque plein.** Une reconstruction complète ne passe pas sans libérer de la place.
- **Passage à une table unique du personnel.** C'est hors périmètre : la migration de données est trop lourde pour 3 semaines. On se contente de centraliser l'accès aux 12 tables (sprint 3).
