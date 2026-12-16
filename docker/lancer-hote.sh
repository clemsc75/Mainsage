#!/usr/bin/env bash
# Lance la stack avec une caméra derrière le point d'accès Wansview (Linux) : retrouve l'adresse IP de la caméra par
# son adresse matérielle, génère camera.envfile (ignoré par git) à partir du .env sans jamais afficher d'identifiants,
# puis démarre les conteneurs avec la surcharge compose.hote.yaml.
# Usage : CAMERA_MAC=aa:bb:cc:dd:ee:ff [WIFI_IF=wlp2s0] [SUBNET=10.42.0.0/24] docker/lancer-hote.sh
set -euo pipefail
cd "$(dirname "$0")/.."
: "${CAMERA_MAC:?CAMERA_MAC manquant (adresse matérielle de la caméra)}"
WIFI_IF="${WIFI_IF:-wlp2s0}"
SUBNET="${SUBNET:-10.42.0.0/24}"
[ -f .env ] || { echo ".env introuvable : cp .env.example .env puis renseigner CAMERA_RTSP_URL."; exit 1; }
nmap -sn "$SUBNET" >/dev/null
# pas de "exit" dans awk : avec pipefail, le SIGPIPE de ip ferait quitter le script en silence
IP=$(ip -4 neigh show dev "$WIFI_IF" | awk -v m="$CAMERA_MAC" '$0 ~ m && /REACHABLE|DELAY|STALE/ {print $1}' | head -n 1 || true)
[ -n "$IP" ] || { echo "Caméra introuvable (MAC $CAMERA_MAC). Est-elle allumée et associée ?"; exit 1; }
echo "Caméra trouvée : $IP"
nc -z -w3 "$IP" 554 || { echo "Port RTSP fermé sur $IP : la caméra redémarre peut-être, réessaie dans 30 s."; exit 1; }
umask 077
sed -E -e "s#@[0-9.]+:#@$IP:#" -e "s#^ACQ_ONVIF_HOST=.*#ACQ_ONVIF_HOST=$IP#" .env > camera.envfile
# une variable déjà exportée dans le terminal l'emporte sur le fichier d'environnement : on impose l'IP du moment
export ACQ_ONVIF_HOST="$IP"
FICHIERS=(--env-file camera.envfile -f compose.yaml -f compose.hote.yaml)
docker compose "${FICHIERS[@]}" up -d --build
echo "Interface : http://localhost:8080   (arrêt : docker compose ${FICHIERS[*]} down)"
