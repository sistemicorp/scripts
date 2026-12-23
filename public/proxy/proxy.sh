#!/usr/bin/env bash
# Lente behind a reverse proxy, with Postgres, in Docker Compose.
# See the Cloud page of the docs.
set -euo pipefail

usage () {
  echo "Usage: proxy.sh <command>"
  echo ""
  echo "  setup [--test]   Ask for the settings, write .env, make the certificates."
  echo "                   --test uses a self-signed certificate, to try it on a LAN."
  echo "  admin <email>    Add an admin account, asks for its password. A new Lente has no users."
  echo "  start            Start the proxy, Lente and Postgres. Run again after editing .env."
  echo "  stop             Stop them."
  echo "  update           Pull newer images, then use start."
  echo "  status           Show the containers."
  echo "  logs             Follow the logs."
  echo "  check [flags]    Check from here that only the station paths answer,"
  echo "                   see ./check_exposed.sh --help for the flags."
  echo ""
}

cd "$(dirname "$0")"
PUBLIC_DIR=$(cd .. && pwd)
ENV_FILE=.env
DEFAULT_IMAGE=sistemicorp/lente
TEST_CERT_DAYS=30
TEST_CERT_KEPT=letsencrypt/test_cert

load_env () {
  if [[ ! -f $ENV_FILE ]]; then
    echo "No $ENV_FILE, run ./proxy.sh setup first"
    exit 1
  fi
  set -a; source "$ENV_FILE"; set +a
  LENTE_IMAGE=${LENTE_IMAGE:-$DEFAULT_IMAGE}
  export HOSTNAME
}

compose () {
  if [[ ${PROXY_TEST:-0} == 1 ]]; then
    docker compose "$@"
  else
    docker compose --profile letsencrypt "$@"
  fi
}

# runs proxy_config.py in the Lente image, which can read settings.json
helper () {
  docker run --rm --user "$(id -u):$(id -g)" --entrypoint python \
      -v "$PUBLIC_DIR":/app/public -w /app/public/proxy "$LENTE_IMAGE" proxy_config.py "$1"
}

# runs as root like Lente does, which owns users.sqlite
admin () {
  if [[ $# != 1 ]]; then
    echo "Usage: proxy.sh admin <email>"
    exit 1
  fi
  load_env
  local tty=()
  [[ -t 0 ]] && tty=(-t)
  docker run --rm -i "${tty[@]}" --entrypoint python -v "$PUBLIC_DIR":/app/public \
      "$LENTE_IMAGE" -m web_app.common.add_admin "$1"
}

# ask VAR "question" default: keeps the current value on Enter
ask () {
  local var=$1 question=$2 current=${!1:-$3} answer
  read -r -p "$question [$current]: " answer
  printf -v "$var" '%s' "${answer:-$current}"
}

# the first address of this computer, if it is a private or VPN (100.64.0.0/10) one
lan_ip () {
  hostname -I | awk '$1 ~ /^(10|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\./ ||
      $1 ~ /^100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\./ {print $1}'
}

# have_cert dir: certbot's folders are open only to root, so also look as root
have_cert () {
  [[ -f $1/fullchain.pem ]] && return
  [[ -d letsencrypt ]] || return
  docker run --rm --user 0 --entrypoint python -v "$PWD/letsencrypt":/app/letsencrypt:ro \
      -w /app "$LENTE_IMAGE" -c 'import os, sys; sys.exit(not os.path.isfile(sys.argv[1]))' \
      "$1/fullchain.pem"
}

# self_signed file: true for the certificate of setup --test, never for one of Let's Encrypt
self_signed () {
  local issuer subject
  issuer=$(openssl x509 -noout -issuer_hash -in "$1") || return
  subject=$(openssl x509 -noout -subject_hash -in "$1") || return
  [[ -n $issuer && $issuer == "$subject" ]]
}

# setup ended without a new certificate, a running site still needs the one it had
restore_test_cert () {
  mv "$TEST_CERT_KEPT" "letsencrypt/live/$LENTE_DOMAIN"
  echo "No new certificate, kept the self-signed one.  Run ./proxy.sh stop, then setup again" >&2
}

setup () {
  local test_mode=0
  [[ ${1:-} == "--test" ]] && test_mode=1
  [[ -f $ENV_FILE ]] && { set -a; source "$ENV_FILE"; set +a; }

  echo "Enter to keep the value in [brackets]."
  ask LENTE_DOMAIN "Public name of Lente, its DNS points at the CDN" "lente.example.com"
  LENTE_DOMAIN=${LENTE_DOMAIN,,}  # as certbot names the certificate
  if [[ $test_mode == 0 ]]; then
    ask LETSENCRYPT_EMAIL "Email for Let's Encrypt certificate notices" ""
  fi
  ask CORS_ORIGINS "Station app origins, space separated" "https://app1.example.com"
  ask LENTE_LAN_IP "LAN or VPN address for Python Prism and admins" "$(lan_ip)"
  ask CDN_RANGES "CDN address ranges, space separated, none for no CDN" "none"
  [[ $CDN_RANGES == none ]] && CDN_RANGES=""
  ask CDN_IP_HEADER "CDN header with the client address" "X-Forwarded-For"
  ask LENTE_IMAGE "Lente Docker image" "$DEFAULT_IMAGE"

  cat > "$ENV_FILE" <<EOF
# written by proxy.sh setup, run ./proxy.sh start after editing
LENTE_DOMAIN="$LENTE_DOMAIN"
LETSENCRYPT_EMAIL="${LETSENCRYPT_EMAIL:-}"
CORS_ORIGINS="$CORS_ORIGINS"
LENTE_LAN_IP="$LENTE_LAN_IP"
CDN_RANGES="$CDN_RANGES"
CDN_IP_HEADER="$CDN_IP_HEADER"
LENTE_IMAGE="$LENTE_IMAGE"
PROXY_TEST=$test_mode
# limits, per client address
PROXY_MAX_BODY="${PROXY_MAX_BODY:-50m}"
PROXY_RATE="${PROXY_RATE:-20r/s}"
PROXY_BURST="${PROXY_BURST:-200}"
EOF
  load_env

  if [[ ! -f $PUBLIC_DIR/cert.pem ]]; then
    echo "Making the site certificate public/cert.pem and key.pem (HTTPS section of the docs)"
    (cd "$PUBLIC_DIR" && openssl req -x509 -newkey rsa:4096 -nodes -out cert.pem \
        -keyout key.pem -days 3650 -config openssl_req.cnf)
  fi

  if ! helper check; then
    echo "Fix the problems above, then run ./proxy.sh setup again"
    exit 1
  fi

  local live="letsencrypt/live/$LENTE_DOMAIN"
  if [[ $test_mode == 0 && -r $live/fullchain.pem ]] && self_signed "$live/fullchain.pem"; then
    echo "Replacing the self-signed test certificate for $LENTE_DOMAIN"
    # certbot refuses a folder that is there, put it back if there is no new certificate
    rm -rf "$TEST_CERT_KEPT"
    mv "$live" "$TEST_CERT_KEPT"
    trap restore_test_cert EXIT
  fi
  if have_cert "$live"; then
    echo "Certificate for $LENTE_DOMAIN found"
  elif [[ $test_mode == 1 ]]; then
    mkdir -p "$live"
    openssl req -x509 -newkey rsa:2048 -nodes -days "$TEST_CERT_DAYS" -subj "/CN=$LENTE_DOMAIN" \
        -addext "subjectAltName=DNS:$LENTE_DOMAIN" \
        -out "$live/fullchain.pem" -keyout "$live/privkey.pem" 2> /dev/null
    echo "Made a self-signed test certificate for $LENTE_DOMAIN"
  else
    echo "Getting the Let's Encrypt certificate, port 80 must be free (./proxy.sh stop)"
    echo "and reachable through the CDN"
    helper generate > /dev/null
    compose run --rm -p 80:80 --entrypoint certbot certbot certonly --standalone \
        -d "$LENTE_DOMAIN" -m "$LETSENCRYPT_EMAIL" --agree-tos -n
  fi
  trap - EXIT
  rm -rf "$TEST_CERT_KEPT"
  echo "Setup done. On a new Lente run ./proxy.sh admin <email>, to add your admin account."
  echo "Then run ./proxy.sh start"
}

start () {
  load_env
  if [[ -n $(docker ps -q -f name='^lente[0-9]*$') ]]; then
    echo "A Lente started by lente.sh is running, stop it first: ./lente.sh stop"
    exit 1
  fi
  helper generate
  compose up -d
  # a running proxy keeps its config until reloaded
  compose exec -T proxy nginx -s reload > /dev/null 2>&1 || true
  echo "Started. Lente takes up to a minute to answer; ./proxy.sh status shows it."
}

check () {
  load_env
  local origin=${CORS_ORIGINS%% *}
  if [[ $origin == *[\*\?\[]* ]]; then
    echo "The first CORS_ORIGINS entry has a wildcard, run ./check_exposed.sh with an origin"
    exit 1
  fi
  ./check_exposed.sh "$@" "https://$LENTE_DOMAIN" "$origin"
}

case ${1:-} in
  setup)  shift; setup "$@" ;;
  admin)  shift; admin "$@" ;;
  start)  start ;;
  stop)   load_env; compose down ;;
  update) load_env; compose pull ;;
  status) load_env; compose ps ;;
  logs)   load_env; compose logs -f --tail=100 ;;
  check)  shift; check "$@" ;;
  *)      usage ;;
esac
