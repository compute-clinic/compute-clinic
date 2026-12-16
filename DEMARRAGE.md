# Lancer ComputeClinic en une commande

Branche : `axe2-implementation`

## 1. Ce qu'il faut installer (une seule fois)

| | Windows 10/11 | Ubuntu (22.04, 24.04) |
|---|---|---|
| Git | [git-scm.com/download/win](https://git-scm.com/download/win) (installe aussi Git Bash, utilisé par `demarrer.bat`) | `sudo apt install git curl` |
| Docker | [Docker Desktop](https://www.docker.com/products/docker-desktop/) | [Docker Engine](https://docs.docker.com/engine/install/ubuntu/) avec `docker-compose-plugin`, puis `sudo usermod -aG docker $USER` et se reconnecter |
| Mémoire | 8 Go au minimum, 16 Go conseillés | 8 Go au minimum, 16 Go conseillés |
| Espace disque | 15 Go libres | 15 Go libres |

Sous Windows, si Docker Desktop ne démarre jamais, activez la virtualisation dans le BIOS
(Intel VT-x ou AMD SVM). Lancez ensuite `wsl --update` dans PowerShell en administrateur.

Le premier lancement télécharge 3 à 6 Go. Il prend 20 à 60 minutes selon la connexion.
Les lancements suivants prennent 1 à 3 minutes.

## 2. Récupérer et lancer

**Ubuntu**, dans un terminal :

```bash
git clone -b axe2-implementation https://github.com/compute-clinic/compute-clinic.git
cd compute-clinic
./demarrer.sh
```

**Windows** : ouvrez Docker Desktop et attendez « Engine running ». Clonez ensuite le dépôt avec la
même commande `git clone`, dans Git Bash ou PowerShell. Lancez enfin `demarrer.bat` en double-cliquant
dessus, ou en tapant `.\demarrer.bat` dans le dossier `compute-clinic`.

Le script fait tout, dans l'ordre :

1. Il vérifie Docker et la mémoire disponible.
2. Il crée le réseau et les fichiers de configuration manquants.
3. Il construit et lance les conteneurs.
4. Il attend les migrations.
5. Au premier lancement seulement, il charge les données de démonstration et les rattache à
   l'hôpital principal (Hôpital Fultang), avec ses réglages.
6. Il teste l'interface, la passerelle et six comptes.

Il se termine par « ComputeClinic fonctionne. » ou par la liste de ce qui a échoué.

## 3. Utiliser l'application

- Interface : <http://localhost:5173>.
- Documentation de l'API : <http://localhost:8080/docs>.
- La passerelle accepte **5 tentatives de connexion par minute**. Au-delà, elle répond « Rate limit
  exceeded » : attendez une minute.

Comptes du parcours patient (mot de passe `Fultang@123`) :

| Étape | Compte |
|---|---|
| Accueil | `claire.b@fultang.local` |
| Caisse | `paul.talla@fultang.local` |
| Infirmière | `grace.owona@fultang.local` |
| Médecin généraliste | `alain.kengne@fultang.local` |
| Laboratoire | `luc.kamga@fultang.local` |
| Pharmacie | `sylvie.ekani@fultang.local` |
| Directeur | `dg@fultang.local` |

Autres comptes :

| Rôle | Compte |
|---|---|
| Spécialiste (chirurgie) | `jean.dupont@fultang.local` / `password123` |
| Administrateur de l'établissement | `admin@fultang.local` / `adminpass` |
| Administrateur de la plateforme | `platform-admin@fultang.local` / `PlatformAdmin2026!` |

## 4. Autres commandes

| Commande (Ubuntu) | Commande (Windows) | Effet |
|---|---|---|
| `./demarrer.sh tester` | `demarrer.bat tester` | refait seulement les tests |
| `./demarrer.sh etat` | `demarrer.bat etat` | état de chaque conteneur |
| `./demarrer.sh journaux medical-backend` | `demarrer.bat journaux medical-backend` | 60 dernières lignes d'un conteneur (nom sans `fultang-`) |
| `./demarrer.sh arreter` | `demarrer.bat arreter` | arrête tout ; les données sont gardées |
| `./demarrer.sh repeupler` | `demarrer.bat repeupler` | recharge les données de démonstration (**efface** la comptabilité financière) |
| `./demarrer.sh rattacher` | `demarrer.bat rattacher` | rattache de nouveau les comptes et les bases à l'hôpital principal |

## 5. Si quelque chose ne va pas

| Message | Que faire |
|---|---|
| « Docker est installé mais ne répond pas » | Windows : ouvrez Docker Desktop et attendez « Engine running ». Ubuntu : `sudo systemctl start docker`. |
| « permission denied » sur Docker (Ubuntu) | `sudo usermod -aG docker $USER`, puis fermez la session et reconnectez-vous. |
| « Le port 5173 (ou 8080) est déjà pris » | Fermez le programme qui l'occupe, puis relancez. |
| Un service « ne répond pas » | Relancez `./demarrer.sh` : les conteneurs déjà prêts ne sont pas reconstruits. Sinon, regardez `./demarrer.sh journaux <service>`. |
| « Rate limit exceeded » à la connexion | Attendez une minute (5 connexions par minute au maximum). |

Les corrections apportées par l'Axe 2 sont décrites dans [CORRECTIONS-AXE2.md](CORRECTIONS-AXE2.md).
