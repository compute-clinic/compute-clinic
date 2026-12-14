# Récapitulatif des 3 sprints : avant / maintenant

Services Personnel et Infrastructures de ComputeClinic, travail du 14 décembre 2026.
Le détail, fichier par fichier, est dans les comptes rendus : [sprint 1](SPRINT1_compte_rendu.md), [sprint 2](SPRINT2_compte_rendu.md), [sprint 3](SPRINT3_compte_rendu.md).
Le plan d'origine est dans la [feuille de route](FEUILLE_DE_ROUTE_infrastructures_personnel.md).

---

## En une phrase par sprint

| Sprint | Objectif | Résultat |
|---|---|---|
| 1 | Verrouiller les droits | Chaque rôle ne peut plus faire que ce qui lui revient. Les tests qui échouaient sont réparés. |
| 2 | Des données fiables | Plus de doublons, plus de données inventées. Les deux services sont reliés par de vrais liens. |
| 3 | Structure et fonctions manquantes | Les lits existent et sont occupés ou libérés, le « mot de passe oublié » marche, le code est rangé, et les réglages de production sont prêts. |

---

## Sprint 1 : les droits

| Sujet | Avant | Maintenant |
|---|---|---|
| Modifier ou supprimer un agent | N'importe quel compte connecté pouvait le faire, administrateur compris. | Réservé à l'administrateur, au directeur et au RH. Les autres reçoivent un refus (403). |
| Changer le mot de passe d'un autre | Une réceptionniste pouvait changer celui de l'administrateur, puis se connecter à sa place. | Seuls l'administrateur et le directeur peuvent le faire. |
| Réinitialiser un mot de passe | Ouvert à tous, dans tous les établissements. Le nouveau mot de passe était renvoyé en clair. | Réservé à la direction, dans son propre établissement. |
| Changer son propre mot de passe | Le compte visé dépendait de l'e-mail envoyé : on pouvait viser un autre compte. | C'est toujours le compte connecté. |
| Ce que le RH peut toucher | Il pouvait modifier ou supprimer un administrateur ou un directeur. | Ces comptes sont réservés à la direction. |
| Créer un administrateur par `/admins/` | Ouvert à tout compte connecté, ce qui contournait les règles. | Réservé à la direction. |
| Bâtiments, étages, salles | Une réceptionniste pouvait supprimer un bâtiment. | Tout le monde lit ; seule la direction modifie. |
| Connexion du compte RH | Impossible : « identifiants invalides ». | Fonctionne. |
| Créer une salle sans capacité | Erreur serveur (500). | Message clair (400). |
| Tests | Personnel : 5 en échec. Infrastructures : 7 en échec. | Tous OK : 102 et 58. |

## Sprint 2 : des données fiables

| Sujet | Avant | Maintenant |
|---|---|---|
| Matricule d'un nouvel agent | Tiré au hasard (`FULT-INF-4821`), avec un risque de doublon qui provoquait une erreur 500. | Séquentiel par poste : `INF006` après `INF005`, `PHA001`… |
| Matricule saisi déjà pris | Accepté ou erreur 500. | Refusé avec un message clair. |
| Même e-mail pour deux agents | Possible : un médecin et une infirmière pouvaient partager une adresse. | Une adresse = un seul agent dans l'établissement. |
| Liste du personnel | Les 12 tables lues entièrement à chaque fois, sans pagination. | Filtres appliqués avant la lecture, pagination sur demande. |
| Données inventées | Faux numéros d'ordre et de licence. Une route renvoyait toujours « 0 dépendance » sans rien vérifier. | Champs laissés vides tant qu'ils ne sont pas saisis, route factice supprimée. |
| Deux étages ou deux salles de même numéro | Acceptés. | Refusés. |
| Service d'une salle | Affiché « Service #6 », et n'importe quel nombre était accepté. | Le vrai nom (« Maternité »), et le service doit exister. |
| Responsable d'un bâtiment | Un nombre (`1`) qui ne pouvait désigner aucun agent. | Un vrai agent du service Personnel, vérifié. |
| Salle créée sans type ni étage | Un type et un bâtiment étaient fabriqués en silence. | Plus rien n'est fabriqué : erreur claire. |
| Tests | 102 et 58. | 115 et 71, tous OK. |

## Sprint 3 : structure et fonctions manquantes

| Sujet | Avant | Maintenant |
|---|---|---|
| Lits | Un simple nombre saisi à la main. Aucun lit n'existait. | Chaque lit existe, avec son numéro et son statut : libre, occupé ou hors service. |
| Places disponibles | Un nombre saisi à la main, jamais mis à jour. | Calculées : ce sont les lits libres. |
| Affecter une chambre (infirmière) | **Ne marchait pas** : le numéro de salle était refusé. | Le lit est réellement occupé. Refus clair si le lit est pris ou la salle pleine. Deux infirmières ne peuvent pas prendre le même lit. |
| Sortie du patient | Le lit restait compté comme pris. | Le lit est libéré automatiquement. |
| Nombre d'étages | Saisi à la main : « 5 étages » pour un bâtiment qui en a 3. | Compté à partir des étages réels. Créer un bâtiment de 3 étages crée les étages. |
| Mot de passe oublié | Message « contactez votre administrateur ». | Lien envoyé par e-mail, valable 1 heure, utilisable une seule fois. La réponse ne révèle pas si un compte existe, et le nombre de demandes est limité. |
| Liste des postes dans le code | 6 listes différentes, qui ne concordaient pas (caissier et RH oubliés). | Une seule table. Ajouter un poste = ajouter une ligne. |
| Fichier des vues du personnel | Un seul fichier de 1 640 lignes. | 6 fichiers rangés par thème. |
| Journal de connexion | L'e-mail de chaque tentative de connexion y était écrit. | Supprimé. |
| Réglages de production | Clé secrète et mots de passe écrits dans le code, mode débogage activé, serveur de développement. | En production : clé et mots de passe obligatoires dans l'environnement, mode débogage coupé, serveur gunicorn. |
| Page Chambres | Cassée (composants manquants). Pas de choix d'étage. Bâtiment créé par une simple boîte de saisie. | Choix du bâtiment puis de l'étage, vrais formulaires de bâtiment et d'étage, lits visibles et gérables. |
| Choix du lit (infirmière) | Proposait « Lit 1 à N », y compris des lits occupés. | Propose seulement les vrais lits libres. |
| Tests | 115 et 71. | Personnel 132, Infrastructures 94, Suivi médical 12 nouveaux : tous OK. |

---

## Bilan chiffré

| | Au départ | Après les 3 sprints |
|---|---|---|
| Tests du service Personnel | 84, dont 5 en échec | **132, tous OK** |
| Tests du service Infrastructures | 52, dont 7 en échec | **94, tous OK** |
| Tests lits du Suivi médical | — | **12, tous OK** |
| Écritures ouvertes à tout compte connecté (agents, mots de passe, primes, services, bâtiments, salles) | Oui, partout | Réservées aux rôles concernés, vérifiées par des tests |

## Ce qui reste à faire

- **Enregistrer le travail dans git.** Rien n'est encore enregistré.
- **Reconstruire les images frontend, Personnel et Infrastructures.** Le disque est presque plein. L'interface a été mise à jour sans reconstruction, mais l'installation de gunicorn demande une reconstruction.
- **Mettre en réglages ce qui reste écrit dans le code :**
  - la durée du lien de réinitialisation et la limite de demandes ;
  - les textes des nouvelles pages, à passer dans les fichiers de traduction (fr.json, en.json).
- **« Mot de passe oublié » depuis l'adresse d'un établissement** (sous-domaine) : la passerelle doit transmettre l'établissement.
- **Réparer les 37 anciens tests du Suivi médical.** Ils échouaient avant ces sprints.
