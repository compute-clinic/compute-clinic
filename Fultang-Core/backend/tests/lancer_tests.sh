#!/bin/bash
# Tests du parcours patient, à lancer avant chaque livraison.
#
#   ./lancer_tests.sh          tout
#   ./lancer_tests.sh suivi    tests du suivi médical (3 parties en même temps)
#   ./lancer_tests.sh chaine   patient -> caisse -> pharmacie -> stock -> comptabilité
#
# Il faut Docker, rien d'autre. Tout tourne à part (réseau fermé, base jetable) : ni
# l'application en marche ni ses données ne sont touchées. Le code testé est celui qui sera
# livré : les fichiers du dossier suivis par git, avec leurs modifications en cours ; un
# nouveau fichier compte après « git add » (les fichiers Python oubliés sont signalés). Les images ne sont construites que si elles manquent ; après un changement de
# requirements.txt, reconstruire la sienne (« docker compose build »).
# Renvoie 0 si tout passe, 1 sinon ; les journaux des échecs sont affichés.
set -u
ICI=$(cd "$(dirname "$0")" && pwd)
RACINE=$(dirname "$ICI")
QUOI=${1:-tout}
case $QUOI in tout|suivi|chaine) ;; *) sed -n '2,7p' "$0"; exit 2;; esac

P=parcours_test_$$
TRAVAIL=$(mktemp -d)
JOURNAUX=$TRAVAIL/journaux
CODE=$TRAVAIL/code
mkdir -p "$JOURNAUX" "$CODE" && chmod 755 "$TRAVAIL"
ALEA=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')   # mots de passe jetables, propres à ce lancement

nettoyer() {
    docker ps -aq --filter "label=$P" | xargs -r docker rm -f >/dev/null 2>&1
    docker network rm "$P" >/dev/null 2>&1
    rm -rf "$TRAVAIL"
}
trap nettoyer EXIT
trap 'exit 130' INT TERM

DOSSIERS=(Medical-Monitoring/backend fultang-compta-financiere ComptaMatiere api-gateway tests/parcours)
cd "$RACINE" || exit 1
git ls-files -z -- "${DOSSIERS[@]}" | while IFS= read -r -d '' f; do [ -e "$f" ] && printf '%s\0' "$f"; done \
    | tar --null -T - -cf - | tar -xf - -C "$CODE" || exit 1
OUBLIES=$(git ls-files --others --exclude-standard -- "${DOSSIERS[@]}" | grep '\.py$')
[ -z "$OUBLIES" ] || printf 'Attention, non suivis par git donc ni livrés ni testés :\n%s\n\n' "$OUBLIES"

image() {  # image <nom> <dossier>
    docker image inspect "$1" >/dev/null 2>&1 || { echo "Construction de $1"; docker build -q -t "$1" "$RACINE/$2" >/dev/null || exit 1; }
}
MEDICAL=medical-monitoring-backend
COMPTA=fultang-compta-financiere-backend
MATIERE=comptamatiere-backend
PASSERELLE=backend-api-gateway

# conteneur <options docker...> : relié au réseau de test, supprimé à la fin
conteneur() { docker run --rm --label "$P" --network "$P" -e PYTHONDONTWRITEBYTECODE=1 "$@"; }

base_de() {  # variables d'accès à la base <nom>, communes aux services Django
    echo "-e DB_HOST=base -e DB_PORT=5432 -e DB_NAME=$1 -e DB_USER=test -e DB_PASSWORD=$ALEA
          -e FULTANG_DB_USER=test -e FULTANG_DB_PASSWORD=$ALEA -e TENANT_DB_USER=test -e TENANT_DB_PASSWORD=$ALEA
          -e DATABASE_URL=postgres://test:$ALEA@base:5432/$1 -e SECRET_KEY=$ALEA -e DJANGO_SECRET_KEY=$ALEA
          -e TENANT_SERVICE_INTERNAL_TOKEN=$ALEA -e GATEWAY_JWT_SECRET=$ALEA -e USE_KAFKA=False"
}

docker network create --internal --label "$P" "$P" >/dev/null || exit 1
conteneur -d --name "${P}_base" --network-alias base --memory 500m \
    -e POSTGRES_USER=test -e POSTGRES_PASSWORD="$ALEA" -e POSTGRES_DB=test \
    postgres:15-alpine -c fsync=off -c synchronous_commit=off -c full_page_writes=off >/dev/null || exit 1
for _ in $(seq 60); do  # par le réseau : l'image redémarre une fois après sa préparation
    docker exec "${P}_base" pg_isready -q -h "${P}_base" -U test && break; sleep 1
done
for b in medical1 medical2 medical3 medical compta matiere; do
    docker exec "${P}_base" createdb -U test "$b" || exit 1
done

ECHEC=0

suivi() {
    image $MEDICAL Medical-Monitoring/backend
    local n=0 pids=() parties=("medical_workflow" "patient" "patient_informations core test_django_search")
    for partie in "${parties[@]}"; do
        n=$((n + 1))
        # shellcheck disable=SC2046,SC2086
        conteneur --memory 450m $(base_de medical$n) -v "$CODE/Medical-Monitoring/backend:/app:ro" -w /app \
            --entrypoint python $MEDICAL manage.py test --noinput $partie >"$JOURNAUX/suivi$n" 2>&1 &
        pids+=($!)
    done
    for n in 1 2 3; do
        local etat=réussi
        wait "${pids[$((n - 1))]}" || { etat=ÉCHEC; ECHEC=1; }
        # Un dossier sans __init__.py est ignoré par Django : « 0 test » n'est pas une réussite.
        grep -qE '^Ran [1-9]' "$JOURNAUX/suivi$n" || { etat=ÉCHEC; ECHEC=1; }
        echo "Suivi médical, ${parties[$((n - 1))]} : $etat ($(grep -E '^Ran ' "$JOURNAUX/suivi$n"))"
        [ $etat = réussi ] || tail -60 "$JOURNAUX/suivi$n"
    done
}

service() {  # service <alias> <image> <dossier> <options...>
    local nom=$1 img=$2 dossier=$3; shift 3
    # shellcheck disable=SC2046
    conteneur -d --name "${P}_$nom" --network-alias "$nom" --memory 450m $(base_de "$nom") \
        -e TENANT_SERVICE_URL=http://registre:8000 "$@" -v "$CODE/$dossier:/app:ro" -w /app \
        --entrypoint sh "$img" -c "python manage.py runserver --noreload 0.0.0.0:8000" >/dev/null || exit 1
}

chaine() {
    image $MEDICAL Medical-Monitoring/backend
    image $COMPTA fultang-compta-financiere
    image $MATIERE ComptaMatiere
    image $PASSERELLE api-gateway
    local ferme=http://127.0.0.1:9   # services hors de la chaîne : arrêtés
    service medical $MEDICAL Medical-Monitoring/backend \
        -e SERVICE_COMPTA_MATIERE_URL=http://matiere:8000 -e SERVICE_PERSONNEL_URL=$ferme \
        -e CLINICAL_AGENT_URL=$ferme -e SERVICE_INFRASTRUCTURE_URL=$ferme
    service compta $COMPTA fultang-compta-financiere \
        -e MEDICAL_GATEWAY_URL=http://passerelle:8080/medical -e SERVICE_MEDICAL_URL=http://medical:8000 \
        -e COMPTA_MATIERE_GATEWAY_URL=http://passerelle:8080/compta-matiere -e INFRASTRUCTURE_GATEWAY_URL=$ferme
    service matiere $MATIERE ComptaMatiere
    conteneur -d --name "${P}_passerelle" --network-alias passerelle --memory 250m \
        -e SECRET_KEY="$ALEA" -e TENANT_SERVICE_INTERNAL_TOKEN="$ALEA" -e SERVICE_TENANT_URL=http://registre:8000 \
        -e SERVICE_MEDICAL_URL=http://medical:8000 -e SERVICE_COMPTA_FINANCIERE_URL=http://compta:8000 \
        -e SERVICE_COMPTA_MATIERE_URL=http://matiere:8000 -e SERVICE_PERSONNEL_URL=$ferme \
        -v "$CODE/api-gateway:/app:ro" -w /app $PASSERELLE >/dev/null || exit 1
    if conteneur --network-alias registre --memory 150m \
        -e PASSERELLE_URL=http://passerelle:8080 -e CLE_JETONS="$ALEA" -e JETON_INTERNE="$ALEA" \
        -e MEDICAL_URL=http://medical:8000 -e COMPTA_URL=http://compta:8000 -e MATIERE_URL=http://matiere:8000 \
        -v "$CODE/tests/parcours:/tests:ro" -w /tests --entrypoint python $PASSERELLE test_chaine_paiement.py \
        >"$JOURNAUX/chaine" 2>&1
    then
        echo "Chaîne patient -> comptabilité : réussi ($(grep -E '^Ran ' "$JOURNAUX/chaine"))"
    else
        ECHEC=1
        echo "Chaîne patient -> comptabilité : ÉCHEC"
        tail -40 "$JOURNAUX/chaine"
        for s in medical compta matiere passerelle; do
            echo "--- journal de $s"; docker logs --tail 25 "${P}_$s" 2>&1
        done
    fi
}

[ "$QUOI" = chaine ] || suivi
[ "$QUOI" = suivi ] || chaine
[ $ECHEC = 0 ] && echo "Tout passe." || echo "Des tests échouent : ne pas livrer."
exit $ECHEC
