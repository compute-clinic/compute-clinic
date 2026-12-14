# Sprint 3 : compte rendu (services Personnel et Infrastructures)

Date : 14 décembre 2026.
Objectif du sprint : la structure et les fonctions qui manquaient. Il s'agit des lits réellement occupés et libérés, du « mot de passe oublié » qui fonctionne, d'un code du personnel rangé et de réglages prêts pour la production.
Feuille de route : [FEUILLE_DE_ROUTE_infrastructures_personnel.md](FEUILLE_DE_ROUTE_infrastructures_personnel.md). Sprints précédents : [SPRINT1_compte_rendu.md](SPRINT1_compte_rendu.md), [SPRINT2_compte_rendu.md](SPRINT2_compte_rendu.md).

Les chemins de fichiers ci-dessous partent de `Fultang-Core/`.

---

## 1. Infrastructures : les lits

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Lits d'une salle | Un nombre saisi à la main (`nb_lits`). Aucun lit n'existait réellement. | Chaque lit existe en base : numéro, statut (libre, occupé, hors service), hospitalisation qui l'occupe, date d'entrée. | `backend/Gestion-Infrastructures/infrastructures/models.py` : `Lit`, `StatutLit` |
| Places disponibles | Un second nombre saisi à la main (`nb_places_disponibles`), que personne ne mettait à jour quand un patient entrait ou sortait. | **Calculées** : c'est le nombre de lits libres. Une valeur envoyée par l'interface est ignorée. | `models.py` : propriétés `Salle.nb_lits`, `Salle.nb_places_disponibles` |
| Créer ou agrandir une salle | Les deux nombres étaient enregistrés tels quels. | Une nouvelle chambre reçoit un lit par place, ou le nombre de lits demandé. Changer `nb_lits` ajoute des lits numérotés à la suite ou retire des lits libres. Un lit occupé ne peut pas être retiré (**400**). | `infrastructures/lits.py` : `ajuster_nombre_de_lits()` ; `serializers.py` : `SalleSerializer.create/update` |
| Occuper un lit | Impossible. | `POST /infrastructure/salles/<id>/occuper-lit/` avec `hospitalisation_id` et, en option, `numero_lit`. Sans numéro, le premier lit libre est pris. Refus clair (**409**) si le lit est pris, si la salle est pleine, ou si elle est en maintenance ou hors service. Rappeler avec les mêmes valeurs ne change rien. Un changement de chambre libère l'ancien lit dans la même transaction. | `lits.py` : `occuper()` ; `views.py` : `SalleViewSet.occuper_lit` |
| Libérer un lit | Impossible. | `POST /infrastructure/lits/liberer-hospitalisation/` (sortie du patient) ou `POST /infrastructure/lits/<id>/liberer/` (correction manuelle). | `lits.py` : `liberer()`, `liberer_hospitalisation()` ; `views.py` : `LitViewSet` |
| Deux infirmières prennent le même lit en même temps | Sans objet. | Impossible : les lignes sont verrouillées (`select_for_update`), et une hospitalisation n'occupe qu'un seul lit (contrainte en base). | `lits.py` ; `models.py` : contrainte `lit_une_hospitalisation_un_lit` |
| Qui peut occuper ou libérer | Sans objet. | Infirmier(ère), médecin, réceptionniste et direction. Les autres rôles peuvent lire mais reçoivent **403** s'ils tentent d'occuper ou de libérer. Créer, supprimer ou mettre un lit hors service reste réservé à la direction. Un lit occupé ne se supprime pas (**409**). | `config/permissions.py` : `ROLES_AFFECTATION_LITS` ; `views.py` : `AffectationLitsMixin` |
| Liste des salles « avec places » | Filtre sur le compteur saisi à la main. | `?places_disponibles=true` : salles qui ont au moins un lit libre. Chaque salle renvoie aussi la liste de ses lits. | `views.py` : `SalleViewSet.get_queryset` ; `serializers.py` : `LitResumeSerializer` |
| Données existantes | — | La migration a créé 12 lits pour les 5 chambres de démonstration, tous libres comme l'indiquaient les anciens compteurs. Le retour arrière remet les compteurs. | `migrations/0007_lits_et_comptes_calcules.py` |

## 2. Infrastructures : étages calculés

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Nombre d'étages d'un bâtiment | Saisi à la main. « Hôpital Central » annonçait 5 étages et n'en avait que 3. | **Compté** à partir des étages réels : il affiche maintenant 3. | `models.py` : propriété `Batiment.nb_etages` |
| Créer un bâtiment | Créait le bâtiment, sans aucun étage. | `nb_etages: 3` crée aussi les étages 1, 2 et 3. En modification, les étages manquants sont ajoutés, ou les derniers étages retirés s'ils sont vides (sinon **400**). | `serializers.py` : `BatimentSerializer.create/update/_ajuster_etages` |

## 3. Suivi médical : affectation de chambre reliée aux lits

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Affecter une chambre (infirmière) | **Ne marchait pas.** Le champ `room_id` était un UUID alors que les salles ont des numéros entiers : « 3 » envoyé par l'écran était refusé. Rien n'était transmis au service Infrastructures. | `room_id` est un entier. Le lit est **réellement occupé** dans Infrastructures avant d'enregistrer l'affectation. Si le lit est pris ou la salle pleine, le message exact s'affiche et rien n'est enregistré. Si le service ne répond pas : **503**. | `backend/Medical-Monitoring/backend/medical_workflow/models/hospitalization.py` ; `migrations/0018_hospitalisation_room_id_entier.py` ; `views.py` : `HospitalisationViewSet._affecter_lit`, `assigner_chambre`, `confirmer` |
| Sortie du patient | Le lit restait compté comme pris, ou plutôt rien ne bougeait. | Quand la sortie est complète (validations médicale et financière), le lit est **libéré**. Si Infrastructures ne répond pas, la sortie n'est pas bloquée : la réponse contient un `avertissement` et le lit peut être libéré depuis la page Chambres. | `views.py` : `_liberer_lit`, `valider_sortie_medicale`, `valider_sortie_financiere` |
| Appels entre services | — | Client HTTP qui transmet l'identité reçue de la passerelle, sur le même modèle que celui du sprint 2. | `medical_workflow/infrastructure_client.py` ; `core/settings.py` : `INFRASTRUCTURE_SERVICE_URL` |

## 4. Personnel : « Mot de passe oublié » par lien à usage unique

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Page « Mot de passe oublié » | Un message « contactez votre administrateur ». L'administrateur obtenait un nouveau mot de passe en clair et devait le transmettre. | L'agent saisit son adresse et reçoit par e-mail un lien **valable 1 heure, utilisable une seule fois**. | `api/mot_de_passe_oublie.py` : `MotDePasseOublieView` ; `Frontend/src/Pages/Authentication/ForgottenPassword.jsx` |
| Ce que révèle la réponse | — | Toujours la même réponse, que l'adresse existe ou non : on ne peut pas tester quels comptes existent. | `MotDePasseOublieView.post` |
| Stockage du lien | — | Seule l'empreinte SHA-256 du jeton est en base, jamais le jeton lui-même. Un nouveau lien annule les précédents. | `api/models.py` : `JetonReinitialisationMotDePasse` ; `migrations/0012_jeton_reinitialisation_mot_de_passe.py` |
| Abus | — | Au plus 3 demandes par heure et par adresse (**429** au-delà). Le compte se fait par adresse et non par IP, car tout arrive de la passerelle. | `_trop_de_demandes()` |
| Ouvrir le lien | — | Nouvelle page `/reinitialiser-mot-de-passe`. Elle vérifie le lien (inconnu **404**, déjà utilisé **409**, expiré **410**), puis demande le nouveau mot de passe : 8 caractères au moins, pas uniquement des chiffres. Deux envois simultanés du même lien ne passent pas tous les deux. | `VerifierReinitialisationView`, `ReinitialiserMotDePasseView` ; `Frontend/src/Pages/Authentication/ReinitialiserMotDePasse.jsx` ; `Frontend/src/services/motDePasseOublieApi.js` ; `Router/AppRouter.jsx` |
| Envoi des e-mails | Aucun réglage : Django tentait un serveur local inexistant. | Réglable par l'environnement (`EMAIL_BACKEND`, `EMAIL_HOST`…). Par défaut, en développement, l'e-mail et son lien s'affichent dans le journal : `docker logs fultang-personnel`. Une messagerie en panne ne change pas la réponse. | `service_personnel/settings.py` : `FRONTEND_URL`, `EMAIL_*` |

## 5. Personnel : code rangé

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Correspondance poste → modèle, catégorie, service fonctionnel, droits | 6 listes séparées : `POSTE_MODEL_MAP`, `CATEGORIE_POSTES`, `POSTES_RESERVES_HR`, `POSTE_TO_FUNCTIONAL_SERVICE`, `MODELES_RESERVES_DIRECTION`, plus une liste dans le serializer des services. Cette dernière oubliait le caissier et le RH et utilisait d'autres codes. | **Une seule table** `POSTES`, une ligne par poste. Les anciennes listes en sont déduites, avec des valeurs identiques (vérifié par un test). | `api/registre_personnel.py` : `Poste`, `POSTES` |
| Listes des 12 tables écrites à la main | 7 copies : connexion, recherche d'un agent, réinitialisation, personnel d'un service, chef de service… Plusieurs oubliaient le RH. | Toutes lisent `MODELES_PERSONNEL`. Le chef d'un service caissier s'affiche maintenant (avant : vide). | `views/…`, `serializers.py` ; `registre_personnel.py` : `trouver_agent()` |
| Route `/api/infirmieres/` | Ne vérifiait pas que le service SOINS_INFIRMIERS était activé, alors que la création par `/api/personnel/` le vérifiait. | Même contrôle, tiré de la table. | `api/views/par_poste.py` : `InfirmiereViewSet` |
| Fichier des vues | Un seul `views.py` de 1 640 lignes. | Un dossier `api/views/` en 6 modules. `commun.py` regroupe les outils partagés, `par_poste.py` les routes par poste et les services, `authentification.py` la connexion, `personnel.py` la liste et les primes, `interne.py` les appels de tenant-service, `activation.py` l'activation admin. Les noms restent importables depuis `api.views`. | `backend/service-personnel/service_personnel/api/views/` |
| Journal de connexion | Chaque tentative écrivait l'adresse saisie et des comptages dans le journal (`print`). | Supprimé. | `api/views/authentification.py` |

## 6. Réglages de production (Personnel et Infrastructures)

| Sujet | Avant | Maintenant | Fichier |
|---|---|---|---|
| Clé secrète, DEBUG, hôtes | Écrits en dur : clé « insecure », `DEBUG = True`, tous les hôtes acceptés. | Avec `DJANGO_ENV=production`, `DEBUG` est coupé. Le service **refuse de démarrer** sans `DJANGO_SECRET_KEY` et `DJANGO_ALLOWED_HOSTS`. Sans `DJANGO_ENV`, le développement est inchangé. | `service_personnel/settings.py` ; `Gestion-Infrastructures/config/settings.py` |
| Mots de passe des bases | Infrastructures : nom, utilisateur et mot de passe écrits en dur. Personnel : `password` par défaut. | Lus dans l'environnement (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `TENANT_DB_PASSWORD`, `POSTGRES_PASSWORD`). En production, un mot de passe manquant empêche le démarrage. | mêmes fichiers |
| Serveur | `runserver`, serveur de développement de Django. | En production : **gunicorn** (3 processus par défaut, `GUNICORN_WORKERS`). En développement : toujours `runserver`. Le service Personnel n'injecte plus de données de démonstration en production. | `service-personnel/entrypoint.sh` ; `Gestion-Infrastructures/lancer_serveur.sh` (nouveau) et `docker-compose.yml` ; `requirements.txt` (`gunicorn==23.0.0`) |

Vérifié : sans variables, les deux services s'arrêtent avec un message clair. Avec les variables, gunicorn a servi les salles, une page 404 sans détails de débogage, et a refusé un hôte non autorisé (400). Cet essai a été fait avec un gunicorn installé temporairement, puis supprimé. L'image définitive l'aura à la prochaine reconstruction.

## 7. Interface (frontend)

| Écran | Avant | Maintenant | Fichier |
|---|---|---|---|
| Page Chambres | Utilisait des composants qu'elle n'importait pas (page cassée). Le formulaire n'envoyait pas d'étage. « + Étage » visait toujours le premier bâtiment. « + Bâtiment » passait par une invite `prompt()` (premier type, date du jour, 1 étage). Les places disponibles se saisissaient à la main. | Mise en page commune (admin ou directeur). Le formulaire de salle fait choisir le bâtiment puis l'étage. Fenêtre de création de bâtiment : type, date, nombre d'étages créés automatiquement, responsable choisi dans la liste du personnel. Fenêtre de création d'étage : bâtiment au choix, numéro suivant proposé. Disponibilité affichée en lits libres. Chaque salle se déplie pour montrer ses lits, avec les actions « Libérer », « Mettre hors service » et « Remettre en service ». Les erreurs de l'API s'affichent en clair. | `Frontend/src/Pages/AdminViews/AdminChambresPage.jsx` ; `EtablissementLayout.jsx` ; `services/infrastructureApi.js` |
| Affecter salle et lit (infirmière) | Proposait « Lit 1 à N » d'après un compteur, y compris des lits occupés. | Propose les vrais lits libres de la salle. En cas de refus, affiche le message exact (« Le lit 2… n'est pas libre ») et recharge les salles. | `Frontend/src/Pages/Nurse/NurseAssignRoomModal.jsx` |
| Finaliser l'hospitalisation (accueil) | Proposait aussi les salles pleines. | Seulement les salles qui ont un lit libre ; message d'erreur exact. | `Frontend/src/Pages/Receptionist/FinalizeHospitalizationModal.jsx` |
| Mot de passe oublié | Message « contactez l'administrateur ». | Formulaire d'envoi du lien, et nouvelle page de réinitialisation. | voir section 4 |

Les 10 fichiers modifiés passent l'analyse syntaxique (esbuild). **L'interface en service ne les montre pas encore** : il faut reconstruire l'image du frontend (voir section 10).

---

## 8. Tests et vérifications

| Service | Avant le sprint | Après |
|---|---|---|
| Personnel | 115 tests OK | **132 OK**. Nouveaux : 14 pour le mot de passe oublié, 2 pour la table des postes, 1 pour le chef de service. |
| Infrastructures | 71 tests OK | **94 OK**. Nouveaux : 23 pour les lits, les places calculées, les étages calculés et les droits. |
| Suivi médical | 37 tests, **tous en échec** avant ce sprint (contexte d'établissement absent dans les tests : problème existant, non traité ici) | **12 nouveaux tests OK** pour l'affectation et la libération des lits, et pour le client HTTP. |

Vérifications réelles à travers la passerelle :
- liste des salles avec leurs lits ;
- bâtiment à 3 étages ;
- 12 lits ;
- occupation refusée sans hospitalisation (400) et pour le comptable matière (403) ;
- aller-retour occuper puis libérer un lit, remis libre ensuite (0 lit occupé sur 12) ;
- routes publiques du mot de passe oublié (200 et 404) ;
- `demarrer.sh tester` : 5 comptes connectés, « ComputeClinic fonctionne ».

## 9. Liste des fichiers modifiés

| Fichier | Changement |
|---|---|
| `backend/Gestion-Infrastructures/infrastructures/models.py` | Entité `Lit`, compteurs calculés |
| `backend/Gestion-Infrastructures/infrastructures/lits.py` | **Nouveau** : occuper, libérer, ajuster le nombre de lits |
| `backend/Gestion-Infrastructures/infrastructures/migrations/0007_lits_et_comptes_calcules.py` | **Nouveau** |
| `backend/Gestion-Infrastructures/infrastructures/serializers.py`, `views.py`, `urls.py` | Lits, étages calculés, actions et route `/lits/` |
| `backend/Gestion-Infrastructures/config/permissions.py` | `ROLES_AFFECTATION_LITS` |
| `backend/Gestion-Infrastructures/config/settings.py` | Mode production, base lue dans l'environnement |
| `backend/Gestion-Infrastructures/lancer_serveur.sh` | **Nouveau** : runserver ou gunicorn |
| `backend/Gestion-Infrastructures/docker-compose.yml`, `requirements.txt` | Commande de démarrage, gunicorn |
| `backend/Gestion-Infrastructures/seed_infrastructure.py`, `infrastructures/management/commands/seed_tenant_demo.py` | Lits créés avec les salles |
| `backend/Gestion-Infrastructures/infrastructures/tests.py` | 23 tests ajoutés |
| `backend/Medical-Monitoring/backend/medical_workflow/models/hospitalization.py` | `room_id` entier |
| `backend/Medical-Monitoring/backend/medical_workflow/migrations/0018_hospitalisation_room_id_entier.py` | **Nouveau** |
| `backend/Medical-Monitoring/backend/medical_workflow/infrastructure_client.py` | **Nouveau** |
| `backend/Medical-Monitoring/backend/medical_workflow/views.py` | Occupation et libération des lits |
| `backend/Medical-Monitoring/backend/core/settings.py` | Adresse du service Infrastructures |
| `backend/Medical-Monitoring/backend/medical_workflow/tests/test_lits_hospitalisation.py` | **Nouveau** : 12 tests ; 3 anciens tests passés à des `room_id` entiers |
| `backend/service-personnel/service_personnel/api/mot_de_passe_oublie.py` | **Nouveau** |
| `backend/service-personnel/service_personnel/api/models.py`, `migrations/0012_jeton_reinitialisation_mot_de_passe.py` | Jeton de réinitialisation |
| `backend/service-personnel/service_personnel/api/urls.py` | 3 routes publiques |
| `backend/service-personnel/service_personnel/api/registre_personnel.py` | Table unique `POSTES` |
| `backend/service-personnel/service_personnel/api/views.py` → `api/views/` | Découpé en 6 modules |
| `backend/service-personnel/service_personnel/api/serializers.py` | Listes remplacées par la table |
| `backend/service-personnel/service_personnel/service_personnel/settings.py` | Mode production, e-mails, `FRONTEND_URL` |
| `backend/service-personnel/entrypoint.sh`, `requirements.txt` | gunicorn en production |
| `backend/service-personnel/service_personnel/api/tests.py` | 17 tests ajoutés |
| `Frontend/src/Pages/AdminViews/AdminChambresPage.jsx`, `EtablissementLayout.jsx` | Page Chambres refaite |
| `Frontend/src/Pages/Nurse/NurseAssignRoomModal.jsx`, `Frontend/src/Pages/Receptionist/FinalizeHospitalizationModal.jsx` | Vrais lits libres |
| `Frontend/src/Pages/Authentication/ForgottenPassword.jsx`, `ReinitialiserMotDePasse.jsx` (nouveau) | Mot de passe oublié |
| `Frontend/src/services/infrastructureApi.js`, `motDePasseOublieApi.js` (nouveau) | Appels API |
| `Frontend/src/Router/AppRouter.jsx`, `appRouterPaths.js` | Route `/reinitialiser-mot-de-passe` |

---

## 10. Pas fait dans ce sprint, et pourquoi

- **Reconstruire les images.**
  - Frontend : pour voir les nouvelles pages.
  - Personnel et Infrastructures : pour installer gunicorn.
  - Le disque n'a qu'environ 0,9 Go de libre. Les images de base du frontend ont été supprimées pour gagner de la place, et une reconstruction risque de remplir le disque.
- **« Mot de passe oublié » sur l'adresse d'un établissement** (sous-domaine). La page publique ne connaît pas l'identifiant de l'établissement : l'adresse publique ne le fournit pas, et la passerelle ne le transmet que pour les requêtes avec jeton. La demande marche donc pour les comptes sans établissement (démonstration locale). Le lien reçu, lui, contient l'établissement. Correctif proposé : que la passerelle transmette l'établissement résolu par le nom d'hôte aussi pour ces routes publiques.
- **Limite de 3 demandes par heure.** Elle est comptée par processus. En production avec plusieurs processus gunicorn, il faudra un cache partagé (Redis, par exemple).
- **Tests du Suivi médical existants.** Les 37 tests échouent pour une raison sans lien avec ce sprint : les tests ne fixent pas de contexte d'établissement. Ils sont à réparer à part.
- **Écarts de migration antérieurs.** Les services Personnel et Suivi médical signalent des modifications de modèles non migrées, sans lien avec ce sprint. Mes migrations ont été écrites à la main pour ne pas les embarquer.
