#!/usr/bin/env bash
# Rattache les comptes et les bases existantes à l'hôpital principal.
#
# Tout agent appartient à un établissement : les anciens comptes « sans
# établissement » deviennent ceux de l'hôpital principal (Hôpital Fultang,
# identifiant fixe). Aucune donnée n'est recopiée : les bases existantes de
# chaque service sont déclarées comme celles de l'hôpital principal.
#
# À lancer UNE fois, la pile démarrée (les migrations du personnel ont déjà
# rattaché les comptes au démarrage) :
#     ./rattacher_hopital_principal.sh            # conteneurs fultang-*
#     PREFIXE=aines ./rattacher_hopital_principal.sh
# La commande est sans danger si on la relance.
set -euo pipefail
PREFIXE="${PREFIXE:-fultang}"
export MSYS_NO_PATHCONV=1   # Git Bash : ne pas réécrire les chemins /app

base_de() {  # conteneur dossier -> "hote:port/base"
  docker exec "$1" sh -c "cd $2 && python manage.py shell -c \"from django.conf import settings as s; d=s.DATABASES['default']; print(f\\\"{d['HOST']}:{d['PORT'] or 5432}/{d['NAME']}\\\")\"" | tail -1 | tr -d '\r'
}

ARGS=()
while read -r SERVICE CONTENEUR DOSSIER; do
  B=$(base_de "${PREFIXE}-${CONTENEUR}" "$DOSSIER")
  echo "  ${SERVICE} : ${B}"
  ARGS+=(--base "${SERVICE}=${B}")
done <<'LISTE'
PERSONNEL personnel /app/service_personnel
MEDICAL medical-backend /app
INFRASTRUCTURE infrastructure-web /app
COMPTA compta-financiere-backend /app
COMPTA_MATIERE compta-matiere-backend /app
LISTE

docker exec "${PREFIXE}-tenant-web" python manage.py migrate --noinput >/dev/null
docker exec "${PREFIXE}-tenant-web" python manage.py rattacher_hopital_principal "${ARGS[@]}"
echo "Connexion : utilisez l'adresse habituelle (localhost) ; la passerelle mène à l'hôpital principal."
