# Sprint 2 : compte rendu (services Personnel et Infrastructures)

Date : 14 décembre 2026.
Objectif du sprint : des données fiables, c'est-à-dire sans doublon, sans donnée inventée, et avec des liens réels entre les deux services.
Feuille de route : [FEUILLE_DE_ROUTE_infrastructures_personnel.md](FEUILLE_DE_ROUTE_infrastructures_personnel.md). Sprint précédent : [SPRINT1_compte_rendu.md](SPRINT1_compte_rendu.md).

Les chemins de fichiers ci-dessous partent de `Fultang-Core/`.

---

## 1. Service Personnel : matricules

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Matricule attribué à la création | Tiré au hasard : `FULT-INF-4821`. Deux agents pouvaient recevoir le même, et la création échouait alors en erreur 500. | Séquentiel par poste et par établissement, au format des données existantes : `INF005` est suivi de `INF006`, le premier pharmacien reçoit `PHA001`. | `backend/service-personnel/service_personnel/api/registre_personnel.py` : `prochain_matricule()`, `PREFIXE_MATRICULE` ; `api/views.py` : `PersonnelViewSet.create` |
| Matricule du premier administrateur d'un établissement | Tiré au hasard, avec la même fonction. | `ADM001`, `ADM002`… | `api/views.py` : `CreateFirstAdminView.post` |
| Matricule saisi à la main et déjà pris | Accepté pour les comptes sans établissement : la contrainte en base ignore les `tenant_id` vides, et c'est le cas des données de démo. Pour les autres, l'API répondait 500. | Refusé avec une erreur **400** claire : « Le matricule INF010 est déjà attribué. » | `registre_personnel.py` : `matricule_deja_utilise()` ; `api/views.py` : `PersonnelViewSet.create` |

---

## 2. Service Personnel : e-mails

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Un même e-mail pour deux agents | Unicité vérifiée seulement à l'intérieur d'une table. La même adresse pouvait servir à un médecin et à une infirmière, et la connexion prenait alors le premier compte trouvé. | Un e-mail = un seul agent dans l'établissement, tous postes confondus, sans tenir compte des majuscules. Sinon : **400**. | `registre_personnel.py` : `email_deja_utilise()` |
| Où c'est contrôlé | Nulle part entre les tables. | À la création et à la modification sur `/personnel/`, et sur les 11 routes par type (`/infirmieres/`, `/medecins/`…). Un agent peut garder son propre e-mail. | `api/views.py` : `PersonnelViewSet.create`, `PersonnelViewSet.update` ; `api/serializers.py` : `BasePersonnelSerializer.validate_email` |

---

## 3. Service Personnel : liste et données inventées

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Filtre par poste ou catégorie (`?poste=infirmier`, `?categorie=medical`) | Les 12 tables étaient lues en entier, puis filtrées en Python. | Seules les tables du poste demandé sont interrogées. Le service de chaque agent est chargé dans la même requête (`select_related`). | `api/views.py` : `PersonnelViewSet.list`, nouvelle fonction `poste_du_modele()` |
| Pagination | Aucune : toute la liste à chaque fois. | Sur demande, avec `?page=1&page_size=20`, la réponse donne `count`, `next`, `previous` et `results`. Sans `page`, la réponse reste un tableau, ce qu'attend l'interface actuelle. | `PersonnelViewSet.list` |
| Route `GET /personnel/<id>/dependencies/` | Répondait toujours « 0 session, 0 consultation, 0 rendez-vous » sans rien vérifier. Le front l'importait sans jamais l'appeler. | **Supprimée** (404), ainsi que la fonction du front qui l'appelait. | `api/views.py` ; `Frontend/src/services/personnelApi.js` ; `Frontend/src/Pages/AdminViews/AdminPersonnelPage.jsx` (import) |
| Numéro d'ordre d'un médecin, licence d'un pharmacien, quand ils ne sont pas saisis | Numéros inventés (`ONMC-4821-X`, `PH-CMR-12345`) qui ressemblaient à de vrais numéros. | Laissés **vides** tant que le vrai numéro n'est pas saisi. | `api/views.py` : `PersonnelViewSet.create` |
| Liste des 12 types d'agents | Recopiée à la main dans chaque fonction. | Une liste de référence, `MODELES_PERSONNEL`, utilisée par le nouveau code. | `registre_personnel.py` |

---

## 4. Service Infrastructures : unicité

| Sujet | Avant | Maintenant | Fichier |
|---|---|---|---|
| Deux étages de même numéro dans un bâtiment | Acceptés. | Refusés (**400**). Contrainte en base `etage_numero_unique_par_batiment`. | `backend/Gestion-Infrastructures/infrastructures/models.py` (`Etage.Meta`) ; migration `0006_responsable_uuid_et_unicite.py` |
| Deux salles de même numéro au même étage | Acceptées. | Refusées (**400**), y compris quand l'étage est choisi par défaut. Le même numéro reste possible à un autre étage. Contrainte en base `salle_numero_unique_par_etage`. | `models.py` (`Salle.Meta`) ; `infrastructures/serializers.py` : `SalleSerializer.validate` ; migration `0006` |

Avant d'ajouter ces contraintes, j'ai vérifié que les données de démo ne contenaient aucun doublon.

---

## 5. Service Infrastructures : liens avec le service Personnel

| Sujet | Avant | Maintenant | Fichier, fonction |
|---|---|---|---|
| Nom du service d'une salle | Affiché « Service #6 » : rien ne reliait la salle au service Personnel. | Le vrai nom : « Maternité », « Chirurgie », « Radiologie ». Un seul appel au service Personnel par page de résultats. | nouveau `backend/Gestion-Infrastructures/config/personnel_client.py` : `noms_des_services()` ; `serializers.py` : `SalleSerializer.get_service_nom` |
| Service affecté à une salle | N'importe quel nombre était accepté. | Le service doit exister dans le service Personnel, sinon **400**. | `serializers.py` : `SalleSerializer.validate_service` |
| Responsable d'un bâtiment (`responsable_id`) | Un **entier** (`1`), alors que les agents sont identifiés par des UUID : aucun vrai agent ne pouvait être désigné. | Un **UUID**, qui doit correspondre à un agent existant du service Personnel. Sinon : **400**. | `models.py` (`Batiment`) ; `serializers.py` : `BatimentSerializer.validate_responsable_id` ; `personnel_client.py` : `agent_existe()` |
| Service Personnel en panne | Sans objet. | Lecture : la liste s'affiche quand même, avec « Service #6 ». Écriture : refusée (**503**, « réessayez dans un instant ») plutôt qu'enregistrée sans vérification. | `serializers.py` : `ServicePersonnelIndisponible` |
| Adresse du service Personnel | Sans objet. | Réglages `PERSONNEL_SERVICE_URL` et `PERSONNEL_SERVICE_TIMEOUT_SECONDS`, lus dans l'environnement. Valeurs par défaut : `http://fultang-personnel:8000` et 3 s. | `config/settings.py` |

**Effet sur les données existantes :** la migration `0006` a vidé le responsable de « Hôpital Central ». L'ancienne valeur, `1`, ne désignait aucun agent : il faut désormais choisir un vrai responsable.

---

## 6. Service Infrastructures : plus de création silencieuse

Fichier : `backend/Gestion-Infrastructures/infrastructures/serializers.py`, `SalleSerializer`

| Sujet | Avant | Maintenant |
|---|---|---|
| Créer une salle sans type | Un type « Chambre d'hospitalisation » était créé en silence. | Refusé : « Le type de salle est obligatoire. » |
| Créer une salle sans étage | Un bâtiment « Hôpital Central » et son étage 1 étaient créés en silence. | Plus rien n'est fabriqué. Le formulaire « Chambres » de l'interface n'envoie pas encore d'étage, donc un seul cas reste accepté : s'il existe **un seul** bâtiment, la salle va à son étage le plus bas. Sinon, erreur claire : « Précisez l'étage de la salle » ou « Créez d'abord un bâtiment et un étage ». |
| Données de démonstration | `responsable_id: 1` | `responsable_id: None` (fichier `seed_infrastructure.py`) |

---

## 7. Tests et vérifications

| Service | Avant le sprint 2 | Maintenant | Fichier, classe |
|---|---|---|---|
| Personnel | 102 tests | **115 tests, tous OK** (13 nouveaux) | `api/tests.py` : `DonneesFiablesPersonnelTests` |
| Infrastructures | 58 tests | **71 tests, tous OK** (13 nouveaux) | `infrastructures/tests.py` : `DonneesFiablesTests` (le service Personnel y est simulé) |

Vérifié aussi sur le projet qui tourne, à travers la passerelle et en lecture seule :

- les 5 salles affichent le vrai nom de leur service ;
- le filtre `?poste=infirmier` renvoie les 5 infirmières ;
- la pagination annonce 19 agents ;
- sans `page`, la réponse reste un tableau de 19 agents.

La migration `0006` s'est appliquée sans erreur sur la base de démonstration.

---

## 8. Liste des fichiers modifiés

| Fichier | Nature de la modification |
|---|---|
| `backend/service-personnel/service_personnel/api/registre_personnel.py` | **Nouveau** : liste des 12 modèles, matricules séquentiels, contrôles e-mail et matricule |
| `backend/service-personnel/service_personnel/api/views.py` | Création, modification, liste, premier admin ; route `dependencies` et générateur aléatoire supprimés |
| `backend/service-personnel/service_personnel/api/serializers.py` | `validate_email` sur les routes par type |
| `backend/service-personnel/service_personnel/api/tests.py` | 13 tests ajoutés |
| `backend/Gestion-Infrastructures/infrastructures/models.py` | `responsable_id` en UUID, deux contraintes d'unicité |
| `backend/Gestion-Infrastructures/infrastructures/migrations/0006_responsable_uuid_et_unicite.py` | **Nouveau** : migration correspondante |
| `backend/Gestion-Infrastructures/config/personnel_client.py` | **Nouveau** : appels au service Personnel |
| `backend/Gestion-Infrastructures/config/settings.py` | Adresse et délai du service Personnel |
| `backend/Gestion-Infrastructures/infrastructures/serializers.py` | Vrai nom de service, validations, plus de création silencieuse |
| `backend/Gestion-Infrastructures/seed_infrastructure.py` | Plus de responsable `1` inventé |
| `backend/Gestion-Infrastructures/infrastructures/tests.py` | 13 tests ajoutés, fixture sans responsable entier |
| `Frontend/src/services/personnelApi.js` | Fonction `getPersonnelDependencies` supprimée |
| `Frontend/src/Pages/AdminViews/AdminPersonnelPage.jsx` | Import correspondant retiré |

---

## 9. Pas fait dans ce sprint, et pourquoi

- **Cohérence entre `nb_etages` et les étages réels.** « Hôpital Central » annonce 5 étages et n'en a que 3. Imposer la règle bloquerait le bouton « ajouter un étage » de l'interface, qui crée des bâtiments à 1 étage. Proposition : faire calculer `nb_etages` à partir des étages réels, au sprint 3.
- **Sélecteur d'étage dans le formulaire « Chambres ».** Il faut reconstruire l'image du front, ce qui demande de la place sur le disque. L'image doit aussi être reconstruite pour la page « Mot de passe oublié » du sprint 1.
- **Choix d'un responsable de bâtiment dans l'interface.** L'API l'accepte maintenant, mais l'écran n'a pas encore de champ pour le choisir.
