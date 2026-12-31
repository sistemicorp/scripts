#!/usr/bin/env bash
# Lente behind a reverse proxy, with Postgres, in Docker Compose.
# See the Cloud page of the docs.
set -euo pipefail

usage () {
  echo "Usage: proxy.sh <command>"
  echo ""
  echo "  setup [--test]   Ask for the settings, write .env, make the certificates, and"
  echo "                   settings.json if there is none."
  echo "                   --test uses a self-signed certificate, to try it on a LAN."
  echo "  admin <email>    Add an admin account, asks for its password. A new Lente has no users."
  echo "                   The email is its login name."
  echo "  admin --reset <email>"
  echo "                   Set a new password on an admin account, if it is forgotten."
  echo "  settings         List the settings that were changed on the Settings page of Lente."
  echo "  settings <name>... | --all"
  echo "                   Put them back to their default, if an admin can't log in to do it."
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
SETTINGS_FILE="$PUBLIC_DIR/settings.json"
DB_VOLUME="${COMPOSE_PROJECT_NAME:-lente}_postgres_data"  # as in compose.yaml
DEFAULT_IMAGE=sistemicorp/lente
TEST_CERT_DAYS=30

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

# in_lente <module> [args]: runs as root like Lente does, which owns the sqlite files
in_lente () {
  local tty=()
  [[ -t 0 ]] && tty=(-t)
  docker run --rm -i "${tty[@]}" --entrypoint python -v "$PUBLIC_DIR":/app/public \
      "$LENTE_IMAGE" -m "$@"
}

settings () {
  load_env
  in_lente web_app.common.reset_settings "$@"
  if [[ $# != 0 ]]; then
    echo "To start Lente again: ./proxy.sh stop, then ./proxy.sh start"
  fi
}

admin () {
  local reset=()
  if [[ ${1:-} == "--reset" ]]; then
    reset=(--reset)
    shift
  fi
  if [[ $# != 1 ]]; then
    echo "Usage: proxy.sh admin [--reset] <email>"
    exit 1
  fi
  load_env
  in_lente web_app.common.add_admin "${reset[@]}" "$1"
}

# ask VAR "question" default: keeps the current value on Enter
ask () {
  local var=$1 question=$2 current=${!1:-$3} answer
  read -r -p "$question [$current]: " answer
  printf -v "$var" '%s' "${answer:-$current}"
}

setup () {
  local test_mode=0
  [[ ${1:-} == "--test" ]] && test_mode=1
  # it has the password of the database, a new one would not be accepted
  if [[ ! -e $SETTINGS_FILE ]] && docker volume inspect "$DB_VOLUME" > /dev/null 2>&1; then
    echo "There is no $SETTINGS_FILE, but there is a database, in"
    echo "the Docker volume $DB_VOLUME.  Put the file back from your backup, it has the password"
    echo "of the database and the site_key of the stations.  Nothing was changed."
    exit 1
  fi
  [[ -f $ENV_FILE ]] && { set -a; source "$ENV_FILE"; set +a; }

  echo "Enter to keep the value in [brackets]."
  ask LENTE_DOMAIN "Public name of Lente, its DNS points at this server" "lente.example.com"
  if [[ $test_mode == 0 ]]; then
    ask LETSENCRYPT_EMAIL "Email for Let's Encrypt certificate notices" ""
  fi
  ask CORS_ORIGINS "Station app origins, space separated" "https://app1.example.com"
  ask LENTE_LAN_IP "LAN or VPN address for Python Prism and admins" \
      "$(hostname -I | awk '{print $1}')"
  ask CDN_RANGES "CDN address ranges, space separated, empty for no CDN" ""
  if [[ -n $CDN_RANGES ]]; then
    ask CDN_IP_HEADER "CDN header with the client address" "X-Forwarded-For"
  fi
  ask LENTE_IMAGE "Lente Docker image" "$DEFAULT_IMAGE"

  cat > "$ENV_FILE" <<EOF
# written by proxy.sh setup, run ./proxy.sh start after editing
LENTE_DOMAIN="$LENTE_DOMAIN"
LETSENCRYPT_EMAIL="${LETSENCRYPT_EMAIL:-}"
CORS_ORIGINS="$CORS_ORIGINS"
LENTE_LAN_IP="$LENTE_LAN_IP"
CDN_RANGES="$CDN_RANGES"
CDN_IP_HEADER="${CDN_IP_HEADER:-X-Forwarded-For}"
LENTE_IMAGE="$LENTE_IMAGE"
PROXY_TEST=$test_mode
# limits, per client address
PROXY_MAX_BODY="${PROXY_MAX_BODY:-50m}"
PROXY_RATE="${PROXY_RATE:-20r/s}"
PROXY_BURST="${PROXY_BURST:-200}"
EOF
  load_env

  if [[ ! -e $SETTINGS_FILE ]]; then
    helper settings
    echo "Keep the site_key in your password manager, every computer needs it.  To see it:"
    echo "    grep site_key $SETTINGS_FILE"
  fi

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
  if [[ -f $live/fullchain.pem ]]; then
    echo "Certificate for $LENTE_DOMAIN found"
  elif [[ $test_mode == 1 ]]; then
    mkdir -p "$live"
    openssl req -x509 -newkey rsa:2048 -nodes -days "$TEST_CERT_DAYS" -subj "/CN=$LENTE_DOMAIN" \
        -addext "subjectAltName=DNS:$LENTE_DOMAIN" \
        -out "$live/fullchain.pem" -keyout "$live/privkey.pem" 2> /dev/null
    echo "Made a self-signed test certificate for $LENTE_DOMAIN"
  else
    echo "Getting the Let's Encrypt certificate, port 80 must be reachable from the internet"
    helper generate > /dev/null
    compose run --rm -p 80:80 --entrypoint certbot certbot certonly --standalone \
        -d "$LENTE_DOMAIN" -m "$LETSENCRYPT_EMAIL" --agree-tos -n
  fi
  echo "Setup done. On a new Lente run ./proxy.sh admin <email>, to add your admin account."
  echo "Then run ./proxy.sh start"
}

start () {
  load_env
  if [[ ! -e $SETTINGS_FILE ]]; then
    echo "There is no $SETTINGS_FILE, nothing was changed."
    echo "Put it back from your backup, or run ./proxy.sh setup for a new Lente"
    exit 1
  fi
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
  settings) shift; settings "$@" ;;
  start)  start ;;
  stop)   load_env; compose down ;;
  update) load_env; compose pull ;;
  status) load_env; compose ps ;;
  logs)   load_env; compose logs -f --tail=100 ;;
  check)  shift; check "$@" ;;
  *)      usage ;;
esac
