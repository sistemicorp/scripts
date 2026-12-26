#!/bin/bash
# Installs Prism on this computer, see the Installation Guide of the docs.

LENTE_PORT=6595
PRISM_PORT=6590
PRISM_DIR="$HOME/prism/public"
SETTINGS_FILE=settings.json
PRISM_OPTIONS_FILE=.prism_options
DOCKER_INSTALL_URL=https://get.docker.com
OS_RELEASE_FILE=/etc/os-release
HOSTS_FILE=/etc/hosts
PAGE_TIMEOUT_S=180
LOG_LINES=15
# set when the script runs itself again as a member of the docker group
IN_DOCKER_GROUP=${INSTALL_IN_DOCKER_GROUP:-}

usage () {
  echo "Usage: bash install.sh [--name=<computer name>] <address of Lente>"
  echo ""
  echo "Installs Prism on this computer, in $PRISM_DIR.  Run it from the account that will"
  echo "have the files, not as root.  It can be run again, it keeps what is already there."
  echo ""
  echo "  <address of Lente>  for example 192.168.0.10, or https://192.168.0.10 if Lente uses HTTPS"
  echo "  --name=             new name of this computer, it is asked for if not given"
  echo ""
}

fail () {
    echo "" >&2
    echo "ERROR: $1" >&2
    exit 1
}

say () {
    echo ""
    echo "== $1"
}

# ask <variable> <question> <default>
ask () {
    local typed  # not the name of a variable of a caller, that would not be set
    read -r -p "$2 [$3]: " typed || fail "no answer, nothing more was done"
    printf -v "$1" %s "${typed:-$3}"
}

# ask_yes <question> <y|n, the default>
ask_yes () {
    local answer
    ask answer "$1 (y/n)" "$2"
    [[ $answer == [yY]* ]]
}

# ask_secret <variable> <question>: what is typed is not shown
ask_secret () {
    local typed
    read -r -s -p "$2: " typed || fail "no answer, nothing more was done"
    echo ""
    printf -v "$1" %s "$typed"
}

# as_root <why> <command...>: says what it does with sudo
as_root () {
    echo "sudo, to $1: ${*:2}"
    sudo "${@:2}" || fail "could not $1"
}

check_computer () {
    if [[ $(uname -s) == "Darwin" ]]; then
        echo "This script is only for Ubuntu, nothing was changed.  On a Mac install Prism by hand:"
        echo "  1. Install Docker Desktop, and turn on 'Enable host networking' in its settings"
        echo "  2. Follow 'Install a Prism by Hand' in the Installation Guide"
        exit 1
    fi
    if ! grep -qs '^ID=ubuntu$' "$OS_RELEASE_FILE"; then
        fail "this script is only for Ubuntu, nothing was changed"
    fi
    if [[ $(id -u) == 0 ]]; then
        fail "run it from the account that will have the files, not as root"
    fi
}

# --- Docker ---

install_packages () {
    local name missing=()
    for name in "$@"; do
        command -v "$name" > /dev/null || missing+=("$name")
    done
    if [[ ${#missing[@]} == 0 ]]; then
        return
    fi
    say "Installing ${missing[*]}"
    as_root "read the package lists" apt-get update -q
    as_root "install ${missing[*]}" apt-get install -y -q "${missing[@]}"
}

# Runs this script again as a member of the docker group, a new member has to log in otherwise
join_docker_group () {
    if [[ -n $IN_DOCKER_GROUP ]]; then
        docker version >&2
        fail "Docker does not answer, restart the computer and run this script again"
    fi
    if ! id -nG "$(id -un)" | grep -qw docker; then
        as_root "let $(id -un) use Docker" usermod -aG docker "$(id -un)"
    fi
    INSTALL_IN_DOCKER_GROUP=1 exec sg docker -c "$(printf '%q ' bash "$0" "$@")"
}

install_docker () {
    if ! command -v docker > /dev/null; then
        say "Installing Docker"
        local script
        script=$(mktemp)
        if ! curl -fsSL "$DOCKER_INSTALL_URL" -o "$script"; then
            rm -f "$script"
            fail "Docker is not installed, and $DOCKER_INSTALL_URL can't be reached.
Connect this computer to the internet and run this script again.  After Docker is installed
Prism needs no internet."
        fi
        as_root "install Docker" sh "$script"
        rm -f "$script"
    fi
    if ! docker version > /dev/null 2>&1; then
        join_docker_group "$@"
    fi
}

# --- the name of this computer ---

is_valid_name () {
    [[ $1 =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$ ]]
}

# Lente knows the computer by its name, so it stays after an installation
set_computer_name () {
    local current name=$1
    current=$(hostname)
    if [[ -n $(docker ps -aq --filter "name=^(prism|lente)$") || -e $PRISM_OPTIONS_FILE ]]; then
        if [[ -n $name && $name != "$current" ]]; then
            fail "this computer is already installed as $current.  To rename it, see Station Enrolment
in the docs"
        fi
        return
    fi
    if [[ -z $name ]]; then
        ask name "Name of this computer, Lente will know it by this name" "$current"
    fi
    if ! is_valid_name "$name"; then
        fail "'$name' can't be the name of a computer, use letters, digits and -"
    fi
    if [[ $name != "$current" ]]; then
        as_root "set the name of this computer" hostnamectl set-hostname "$name"
        if grep -qs '^127\.0\.1\.1[[:space:]]' "$HOSTS_FILE"; then
            as_root "set the name in $HOSTS_FILE" \
                sed -i "s/^127\.0\.1\.1[[:space:]].*/127.0.1.1\t$name/" "$HOSTS_FILE"
        fi
    fi
}

# --- files from Lente ---

# Run with the site_key on stdin.  Only needs the Python 3 of Ubuntu 24.04.
FILES_FROM_LENTE=$(cat << 'PYTHON'
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import ssl
import sys
import time

SCHEME, SERVER, PORT, SETTINGS_FILE = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
PRODUCT = "Prism"
PRISM_SH, CERT_FILE = "prism.sh", "cert.pem"
HTTPS = "https"
TIMEOUT_S = 15
MAX_WAIT_S = 60
MAX_FILE_BYTES = 1024 * 1024
SECRET_MODE, FILE_MODE, SCRIPT_MODE = 0o600, 0o644, 0o755

# the same as in site_key.py of Lente and Prism
KDF_SALT = b"sistemi-prism-lente-site-key"
KEY_LEN = 32
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}
PURPOSE_DEPLOYMENT = b"deployment"
SITE_KEY_MIN_LEN = 16

NEW_SETTINGS = {
    "demo": False,
    "auto_sync_scripts": True,
    "send_logs_on_startup": True,
    "health_checks": {"disk_space": {"enable": True, "rules": [
        {"free": "5%", "level": "Critical"},
        {"free": "10%", "level": "Error"},
        {"free": "20%", "level": "Warn"}]}}}


class Problem(Exception):
    pass


def load_settings():
    """ settings.json can have comments, and a comma after the last item

    :return: dict, None if there is no file
    """
    string = r'("(?:\\.|[^"\\])*")'
    try:
        with open(SETTINGS_FILE) as f:
            text = f.read()
        text = re.sub(string + r"|//[^\n]*|/\*.*?\*/", lambda m: m[1] or "", text, flags=re.S)
        text = re.sub(string + r"|,(?=\s*[}\]])", lambda m: m[1] or "", text)
        settings = json.loads(text)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Problem(f"{SETTINGS_FILE} can't be read: {e}")
    if not isinstance(settings, dict):
        raise Problem(f"{SETTINGS_FILE} is not valid")
    return settings


def deployment_key(site_key):
    if not isinstance(site_key, str) or len(site_key) < SITE_KEY_MIN_LEN:
        raise Problem(f"the site_key must have at least {SITE_KEY_MIN_LEN} characters")
    master = hashlib.scrypt(site_key.encode(), salt=KDF_SALT, dklen=KEY_LEN, **SCRYPT)
    # HKDF
    key = hmac.new(KDF_SALT, master, hashlib.sha256).digest()
    return hmac.new(key, PURPOSE_DEPLOYMENT + b"\x01", hashlib.sha256).digest()


def get(path):
    """ The certificate is not checked here, all that is used is checked with the site_key

    :return: (status code, Retry-After or None, bytes)
    """
    if SCHEME == HTTPS:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        c = http.client.HTTPSConnection(SERVER, PORT, timeout=TIMEOUT_S, context=context)
    else:
        c = http.client.HTTPConnection(SERVER, PORT, timeout=TIMEOUT_S)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.getheader("Retry-After"), r.read(MAX_FILE_BYTES)
    except (OSError, http.client.HTTPException) as e:
        hint = "" if SCHEME == HTTPS else f".  If it uses HTTPS, give https://{SERVER}"
        raise Problem(f"Lente at {SERVER} can't be reached: {e or type(e).__name__}{hint}")
    finally:
        c.close()


def get_offer(key):
    """ Waits while Lente gets the image itself

    :return: the offer, after its MAC is checked
    """
    waiting = False
    while True:
        nonce = secrets.token_hex(16)
        status, retry_after, data = get(f"/imageOffer?product={PRODUCT}&nonce={nonce}")
        try:
            reply = json.loads(data)
        except ValueError:
            reply = None
        if not isinstance(reply, dict):
            raise Problem(f"unexpected reply from Lente, status code {status}")
        if status == 200:
            break
        problem = reply.get("problem", f"status code {status}")
        if not retry_after or not retry_after.isdecimal():
            raise Problem(f"Lente has no image: {problem}")
        if not waiting:
            print(f"{problem}, waiting...", flush=True)
            waiting = True
        time.sleep(min(int(retry_after), MAX_WAIT_S))

    text, mac = reply.get("offer"), reply.get("mac")
    if not isinstance(text, str) or not isinstance(mac, str) or not hmac.compare_digest(
            hmac.new(key, text.encode(), hashlib.sha256).hexdigest().encode(), mac.encode()):
        raise Problem("the offer of Lente is refused, check that the site_key is the one of Lente")
    offer = json.loads(text)
    if (offer["nonce"], offer["product"]) != (nonce, PRODUCT):
        raise Problem("the offer of Lente is refused, it is not for this request")
    return offer


def get_file(name, offer):
    """ :return: bytes, checked with the offer """
    status, _retry, data = get(f"/{name}")
    if status != 200:
        raise Problem(f"Lente has no {name}, status code {status}")
    if hashlib.sha256(data).hexdigest() != offer["files"].get(name):
        raise Problem(f"{name} is refused, it is not the one of the offer of Lente")
    return data


def write(name, data, mode):
    new = f"{name}.new"
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "wb") as f:
        os.fchmod(f.fileno(), mode)
        f.write(data)
    os.replace(new, name)


def main():
    settings = load_settings()
    site_key = settings.get("site_key") if settings else sys.stdin.readline().rstrip("\n")
    offer = get_offer(deployment_key(site_key))
    use_https = offer["use_https"]
    if use_https != (SCHEME == HTTPS):
        raise Problem(f"Lente {'uses' if use_https else 'does not use'} HTTPS, give its address as "
                      f"{HTTPS if use_https else 'http'}://{SERVER}")
    if settings and bool(settings.get("use_https")) != use_https:
        raise Problem(f"use_https in {SETTINGS_FILE} must be {json.dumps(use_https)}, as on Lente")

    files = [(PRISM_SH, get_file(PRISM_SH, offer), SCRIPT_MODE)]
    if use_https:
        files.append((CERT_FILE, get_file(CERT_FILE, offer), FILE_MODE))
    if settings is None:
        text = json.dumps({"site_key": site_key, "use_https": use_https, **NEW_SETTINGS}, indent=2)
        files.append((SETTINGS_FILE, text.encode() + b"\n", SECRET_MODE))
    for file in files:
        write(*file)
    if settings is not None:
        os.chmod(SETTINGS_FILE, SECRET_MODE)


try:
    main()
except (Problem, OSError) as e:
    sys.exit(f"ERROR: {e}")
except KeyboardInterrupt:
    sys.exit(1)
PYTHON
)

# files_from_lente <http|https> <ip address>: prism.sh and the settings, for the first time or again
files_from_lente () {
    local site_key=""
    if [[ ! -e $SETTINGS_FILE ]]; then
        ask_secret site_key "site_key of your Lente, it is not shown"
    fi
    # printf is part of bash, so the key is not in the process list
    printf '%s\n' "$site_key" \
        | python3 -I -c "$FILES_FROM_LENTE" "$1" "$2" "$LENTE_PORT" "$SETTINGS_FILE" \
        || fail "Prism is not installed, nothing in $PWD was changed"
}

# --- Prism ---

# wait_for_page <title> <url> <container>
wait_for_page () {
    local end=$((SECONDS + PAGE_TIMEOUT_S))
    echo "Waiting for $1 at $2"
    while ! curl -ksf -o /dev/null --max-time 5 "$2"; do
        if [[ $SECONDS -ge $end ]]; then
            docker logs --tail "$LOG_LINES" "$3" >&2
            fail "$1 does not answer, the reason can be in the lines above or in $PWD/log"
        fi
        sleep 1
    done
}

install_prism () {
    local scheme=$1 server=$2 name=$3 start_args=()
    say "Prism, in $PRISM_DIR"
    mkdir -p "$PRISM_DIR" && cd "$PRISM_DIR" || fail "$PRISM_DIR can't be used"
    files_from_lente "$scheme" "$server"
    set_computer_name "$name"

    if ! grep -qs '^restart=' "$PRISM_OPTIONS_FILE"; then
        if ask_yes "Start Prism every time this computer starts?" y; then
            start_args=(--restart=always)
        else
            start_args=(--restart=no)
        fi
    fi

    say "Enrolment with Lente"
    if ! grep -qsFx "server=$server" "$PRISM_OPTIONS_FILE" \
            || ask_yes "This station was enrolled before.  Enrol it again, with a new code?" n; then
        ./prism.sh --server="$server" enroll \
            || fail "not enrolled.  Run this script again, it continues from here"
    fi

    say "Starting Prism"
    ./prism.sh "${start_args[@]}" start || fail "Prism did not start"
    wait_for_page Prism "$scheme://127.0.0.1:$PRISM_PORT/" prism
    say "Prism is installed"
    echo "It runs at $scheme://127.0.0.1:$PRISM_PORT"
    echo "To do: nobody can log in yet.  In the Station Manager of Lente select"
    echo "'$(hostname) Prism' and press 'Sync Users'."
}

main () {
    local args=("$@") name="" address="" scheme=http
    local octet='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
    while [[ $# -gt 0 ]]; do
        case "$1" in
          --help|-h) usage; exit 0;;
          --name=*) name="${1#*=}"
            is_valid_name "$name" || fail "--name is not valid: '$name'";;
          -*) fail "unknown option: $1";;
          *) [[ -z $address ]] || fail "only one address is allowed: $address, $1"
            address="$1";;
        esac
        shift
    done
    check_computer
    if [[ -z $address ]]; then
        usage
        fail "the address of Lente is missing"
    fi
    if [[ $address =~ ^(https?)://(.*)$ ]]; then
        scheme=${BASH_REMATCH[1]} address=${BASH_REMATCH[2]}
    fi
    address=${address%/}
    address=${address%":$LENTE_PORT"}
    if [[ ! $address =~ ^${octet}(\.${octet}){3}$ ]]; then
        fail "'$address' is not an IP address"
    fi

    if [[ -z $IN_DOCKER_GROUP ]]; then
        echo "This installs Prism for Lente at $address.  If they are missing it also installs Docker,"
        echo "curl and Python 3, and lets this account use Docker.  It can change the name of this"
        echo "computer.  It uses sudo for these, and shows each command."
        ask_yes "Continue?" y || exit 1
    fi
    install_packages curl python3
    install_docker "${args[@]}"
    install_prism "$scheme" "$address" "$name"
}

# the last line, so that a file that is cut off does nothing
main "$@"
