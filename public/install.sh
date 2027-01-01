#!/bin/bash
# Installs Prism or Lente on this computer, see the Installation Guide of the docs.

LENTE_PORT=6595
PRISM_PORT=6590
PRISM_DIR="$HOME/prism/public"
SCRIPTS_REPO_DIR="$HOME/git/scripts"
ROOT_LENTE_DIR="$SCRIPTS_REPO_DIR/public"
LENTE_DIR="$HOME/lente/public"  # of a Lente with another one above it
SECRETS_FILE=.env
SISTEMI_REPO=https://github.com/sistemicorp/scripts.git  # public, needs no key
# the key for the scripts repo, until there is a clone to put it in
REPO_KEY_DIR="$SCRIPTS_REPO_DIR.ssh"
REPO_KEY=id_ed25519
# while the scripts are changed to those of another repo
NEW_SCRIPTS=refs/install_sh/new
KEPT_SETTINGS="$SCRIPTS_REPO_DIR.settings.json"
KEPT_LICENSE="$SCRIPTS_REPO_DIR.sistemi.lic"
# what Lente needs of the scripts repo, in public
SCRIPTS_FILES=(lente.sh git_pull_watcher.sh prism/api.py)
WATCHER_SERVICE=lente-git-pull-watcher.service
SYSTEMD_DIR=/etc/systemd/system
POSTGRES_CONTAINER=lente_postgres
POSTGRES_IMAGE=postgres:16
POSTGRES_DIR="$HOME/lente_postgres_data"
DOCKER_INTERFACES='^(docker|br-|veth)'
LENTE_IMAGE=sistemicorp/lente
CERT_DAYS=3650
SETTINGS_FILE=settings.json
# of a root Lente, or of one with another above it
SHOW_SITE_KEY="grep -hs site_key ~/git/scripts/public/$SETTINGS_FILE ~/lente/public/$SETTINGS_FILE"
PRISM_OPTIONS_FILE=.prism_options
LENTE_OPTIONS_FILE=.lente_options
DOCKER_INSTALL_URL=https://get.docker.com
GITHUB_HOST=github.com
GITHUB_FINGERPRINTS_URL=https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints
OS_RELEASE_FILE=/etc/os-release
HOSTS_FILE=/etc/hosts
PAGE_TIMEOUT_S=180
LOG_LINES=15
# set when the script runs itself again as a member of the docker group
IN_DOCKER_GROUP=${INSTALL_IN_DOCKER_GROUP:-}

usage () {
  echo "Usage: bash install.sh [--name=<computer name>] <address of Lente>"
  echo "       bash install.sh [--name=<computer name>] --lente [<address of the Lente above>]"
  echo ""
  echo "The first one installs Prism in $PRISM_DIR."
  echo "The second one installs Lente, in $LENTE_DIR if it has another Lente above it."
  echo "Without an address it is the root Lente, with the scripts repo in $SCRIPTS_REPO_DIR."
  echo "It is your own repo, or Sistemi's example scripts to start with.  Run it again to change"
  echo "from the example scripts to your own repo."
  echo "Run it from the account that will have the files, not as root.  It can be run again, it"
  echo "keeps what is already there."
  echo ""
  echo "  <address of Lente>  for example 192.168.0.10, or https://192.168.0.10 if Lente uses HTTPS"
  echo "  <address of the Lente above>  for example 192.168.0.10, or https://lente.example.com if"
  echo "                      it is behind the proxy"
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
    read -r -p "$2${3:+ [$3]}: " typed || fail "no answer, nothing more was done"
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

# try_as_root <why> <command...>: says what it does with sudo
try_as_root () {
    echo "sudo, to $1: ${*:2}"
    sudo "${@:2}"
}

as_root () {
    try_as_root "$@" || fail "could not $1"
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
        # <command>=<package>, if the package has another name
        command -v "${name%%=*}" > /dev/null || missing+=("${name#*=}")
    done
    if [[ ${#missing[@]} == 0 ]]; then
        return
    fi
    say "Installing ${missing[*]}"
    # without internet the first one only warns
    try_as_root "read the package lists" apt-get update -q
    # else the installation of a package can wait for an answer
    try_as_root "install ${missing[*]}" \
        env DEBIAN_FRONTEND=noninteractive apt-get install -y -q "${missing[@]}" \
        || fail "could not install ${missing[*]}.
Connect this computer to the internet and run this script again."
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
a Prism needs no internet."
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
change_computer_name () {
    local current name=$1
    current=$(hostname)
    if [[ -n $(docker ps -aq --filter "name=^(prism|lente)$") \
            || -e "$PRISM_DIR/$PRISM_OPTIONS_FILE" \
            || -e "$ROOT_LENTE_DIR/$LENTE_OPTIONS_FILE" \
            || -e "$LENTE_DIR/$LENTE_OPTIONS_FILE" ]]; then
        if [[ -n $name && $name != "$current" ]]; then
            fail "this computer is already installed as $current.  To rename it,
see Station Enrolment in the docs"
        fi
        return
    fi
    if [[ -z $name ]]; then
        ask name "Name of this computer, it can't be changed easily later" "$current"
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

# set_computer_name <name, or empty to ask for it>
set_computer_name () {
    change_computer_name "$1"
    # prism.sh and lente.sh use it, and an exported one is still the old name
    HOSTNAME=$(hostname)
    export HOSTNAME
}

# --- settings and files ---

# python_action <action> <arguments...>: secrets are on stdin, so they are not in the process list.
# Only needs the Python 3 of Ubuntu 24.04.
python_action () {
    python3 -I -c "$ACTIONS" "$@"
}

ACTIONS=$(cat << 'PYTHON'
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, urlsplit

SETTINGS_FILE, SECRETS_FILE = "settings.json", ".env"
PRODUCT, PRODUCT_LENTE = "Prism", "Lente"
IMAGE_LENTE = "sistemicorp/lente"
SECRET_UPSTREAM = "UPSTREAM_LENTE_SECRET"
PRISM_SH, CERT_FILE = "prism.sh", "cert.pem"
HTTPS = "https"
TIMEOUT_S = 15
MAX_WAIT_S = 60
MAX_FILE_BYTES = 4 * 1024 * 1024
BLOCK_SIZE = 64 * 1024
SECRET_MODE, FILE_MODE, SCRIPT_MODE = 0o600, 0o644, 0o755

# the same as in site_key.py of Lente and Prism
KDF_SALT = b"sistemi-prism-lente-site-key"
KEY_LEN = 32
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}
PURPOSE_DEPLOYMENT = b"deployment"
SITE_KEY_MIN_LEN = 16
MAKE_SITE_KEY = "python3 -c 'import secrets; print(secrets.token_urlsafe(24))'"
SITE_KEY_DEMO = "demo-site-key-change-me"
SECRET_BYTES = 24

DATABASE = "resultbasekeysv1"
DATABASE_USER, LOCALHOST = "postgres", "127.0.0.1"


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


def is_configured(settings):
    """ :return: False for the example that a scripts repo can still have """
    site_key = (settings or {}).get("site_key")
    return isinstance(site_key, str) and len(site_key) >= SITE_KEY_MIN_LEN \
        and site_key != SITE_KEY_DEMO


def deployment_key(site_key):
    if not isinstance(site_key, str) or len(site_key) < SITE_KEY_MIN_LEN:
        raise Problem(f"the site_key must have at least {SITE_KEY_MIN_LEN} characters")
    if site_key == SITE_KEY_DEMO:
        raise Problem("the site_key is the demo placeholder, which is refused.  Use the one of the "
                      f"Lente above, in {SETTINGS_FILE} if that is here already.  If that Lente has "
                      f"the placeholder too, first make a new one there with: {MAKE_SITE_KEY}")
    master = hashlib.scrypt(site_key.encode(), salt=KDF_SALT, dklen=KEY_LEN, **SCRYPT)
    # HKDF
    key = hmac.new(KDF_SALT, master, hashlib.sha256).digest()
    return hmac.new(key, PURPOSE_DEPLOYMENT + b"\x01", hashlib.sha256).digest()


def get(lente, path):
    """ The certificate is not checked here, all that is used is checked with the site_key

    :return: (status code, Retry-After or None, bytes)
    """
    scheme, server, port = lente
    if scheme == HTTPS:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        c = http.client.HTTPSConnection(server, port, timeout=TIMEOUT_S, context=context)
    else:
        c = http.client.HTTPConnection(server, port, timeout=TIMEOUT_S)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.getheader("Retry-After"), r.read(MAX_FILE_BYTES)
    except (OSError, http.client.HTTPException) as e:
        hint = "" if scheme == HTTPS else f".  If it uses HTTPS, give https://{server}"
        raise Problem(f"Lente at {server} can't be reached: {e or type(e).__name__}{hint}")
    finally:
        c.close()


def get_reply(request, part, key):
    """ Waits while Lente gets the image itself

    :param request: function that gets a nonce, returns as get()
    :param part: of the reply, its text has a MAC
    :return: dict of the part, after its MAC and nonce are checked
    """
    waiting = False
    while True:
        nonce = secrets.token_hex(16)
        status, retry_after, data = request(nonce)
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

    text, mac = reply.get(part), reply.get("mac")
    if not isinstance(text, str) or not isinstance(mac, str) or not hmac.compare_digest(
            hmac.new(key, text.encode(), hashlib.sha256).hexdigest().encode(), mac.encode()):
        raise Problem(f"the {part} of Lente is refused, check that the site_key is the one of "
                      "Lente")
    data = json.loads(text)
    if data["nonce"] != nonce:
        raise Problem(f"the {part} of Lente is refused, it is not for this request")
    return data


def get_offer(lente, key):
    offer = get_reply(lambda nonce: get(lente, f"/imageOffer?product={PRODUCT}&nonce={nonce}"),
                      "offer", key)
    if offer["product"] != PRODUCT:
        raise Problem("the offer of Lente is refused, it is not for this request")
    return offer


def get_file(lente, name, offer):
    """ :return: bytes, checked with the offer """
    status, _retry, data = get(lente, f"/{name}")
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


def read_secret():
    return sys.stdin.readline().rstrip("\n")


def write_settings(settings):
    write(SETTINGS_FILE, json.dumps(settings, indent=2).encode() + b"\n", SECRET_MODE)


# --- the Lente above ---

class UpstreamLente:
    """ The connection can be through the proxy, so its certificate is checked """

    def __init__(self, url, computer="", secret=""):
        self._url = urlsplit(url)
        credential = base64.b64encode(f"{computer}:{secret}".encode()).decode()
        self._headers = {"Authorization": f"Basic {credential}"} if secret else {}

    def open(self, method, path, body=None, headers=None):
        """ :return: (connection, response), who asks closes the connection """
        https = self._url.scheme == HTTPS
        connection = http.client.HTTPSConnection if https else http.client.HTTPConnection
        c = connection(self._url.hostname, self._url.port, timeout=TIMEOUT_S)
        try:
            c.request(method, path, body, {**self._headers, **(headers or {})})
            return c, c.getresponse()
        except ssl.SSLCertVerificationError as e:
            c.close()
            raise Problem(f"the certificate of the Lente above is not accepted: "
                          f"{e.verify_message}.  With HTTPS it must be behind the proxy")
        except (OSError, http.client.HTTPException) as e:
            c.close()
            raise Problem(f"the Lente above can't be reached: {e or type(e).__name__}")

    def get(self, path, method="GET", body=None):
        """ :return: (status code, Retry-After or None, bytes) """
        c, r = self.open(method, path, body)
        try:
            data = r.read(MAX_FILE_BYTES)
        except (OSError, http.client.HTTPException) as e:
            raise Problem(f"the Lente above can't be reached: {e or type(e).__name__}")
        finally:
            c.close()
        if r.status == 403 and method == "GET":
            raise Problem("the Lente above refuses this computer, enrol it again")
        return r.status, r.getheader("Retry-After"), data


class ImageHandler(BaseHTTPRequestHandler):
    """ "docker pull" gets the files of the image from the Lente above, with the credential of
    this computer.  Docker checks each file, as it asks for the image by its digest
    """
    PATH = re.compile(rf"/v2/{IMAGE_LENTE}/(manifests|blobs)/(sha256:[0-9a-f]{{64}})")
    PASS_ON = ("Content-Length", "Content-Range", "Retry-After")
    TLS_HANDSHAKE = b"\x16"  # first byte of a connection with HTTPS

    def handle(self):
        """ Docker tries HTTPS first, and goes on with HTTP if the answer is HTTP """
        if self.rfile.peek(1)[:1] == self.TLS_HANDSHAKE:
            self.wfile.write(b"HTTP/1.0 400 Bad Request\r\n\r\n")
        else:
            super().handle()

    def do_GET(self):
        m = self.PATH.fullmatch(self.path)
        try:
            if m:
                self._send_file(*m.groups())
            else:
                self._send(200 if self.path == "/v2/" else 404, {"Content-Length": "0"})
        except Problem as e:
            print(f"ERROR: {e}", file=sys.stderr, flush=True)
            self._send(502, {})
        except (OSError, http.client.HTTPException):
            self.close_connection = True  # Docker sees that the file is not complete

    do_HEAD = do_GET

    def _send(self, status, headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()

    def _send_file(self, kind, digest):
        query = urlencode({"product": PRODUCT_LENTE, "digest": digest})
        wanted = {"Range": self.headers["Range"]} if self.headers["Range"] else {}
        c, r = self.server.upstream.open("GET", f"/serverImages?{query}", headers=wanted)
        try:
            headers = {name: r.headers[name] for name in self.PASS_ON if r.headers[name]}
            headers["Docker-Content-Digest"] = digest
            data = None
            if kind == "manifests" and r.status == 200:
                data = r.read(MAX_FILE_BYTES)
                headers["Content-Type"] = json.loads(data)["mediaType"]
            self._send(r.status, headers)
            if self.command == "HEAD":
                return
            while data := data or r.read(BLOCK_SIZE):
                self.wfile.write(data)
                data = None
        except (ValueError, KeyError, TypeError):
            raise Problem("the manifest of the image is not valid")
        finally:
            c.close()

    def log_message(self, *_args):
        pass


def pull_image(upstream, digest):
    """ The image gets the name that lente.sh uses """
    server = ThreadingHTTPServer((LOCALHOST, 0), ImageHandler)
    server.upstream = upstream
    threading.Thread(target=server.serve_forever, daemon=True).start()
    name = f"{LOCALHOST}:{server.server_address[1]}/{IMAGE_LENTE}@{digest}"
    try:
        for command in (["pull", name], ["tag", name, IMAGE_LENTE]):
            if subprocess.run(["docker", *command], stdin=subprocess.DEVNULL).returncode:
                raise Problem("the image could not be downloaded from the Lente above")
        subprocess.run(["docker", "rmi", name], capture_output=True)  # only this name
    finally:
        server.shutdown()
        server.server_close()


def read_secrets():
    """ :return: lines of the secrets file """
    try:
        with open(SECRETS_FILE) as f:
            return f.read().splitlines()
    except FileNotFoundError:
        return []
    except PermissionError:
        path = os.path.abspath(SECRETS_FILE)
        raise Problem(f"{path} belongs to root.  Take it back with: "
                      f"sudo chown {os.getuid()} {path}")


def upstream_secret():
    for line in read_secrets():
        name, _, value = line.partition("=")
        if name == SECRET_UPSTREAM:
            return value.strip("'")
    raise Problem("this computer is not enrolled with the Lente above")


# --- the actions ---

def prism_files(scheme, server, port):
    """ prism.sh, cert.pem and the settings of a Prism, the site_key is on stdin """
    lente = (scheme, server, int(port))
    settings = load_settings()
    site_key = settings.get("site_key") if settings else read_secret()
    offer = get_offer(lente, deployment_key(site_key))
    use_https = offer["use_https"]
    if use_https != (scheme == HTTPS):
        raise Problem(f"Lente {'uses' if use_https else 'does not use'} HTTPS, give its address as "
                      f"{HTTPS if use_https else 'http'}://{server}")
    if settings and bool(settings.get("use_https")) != use_https:
        raise Problem(f"use_https in {SETTINGS_FILE} must be {json.dumps(use_https)}, as on Lente")

    files = [(PRISM_SH, get_file(lente, PRISM_SH, offer), SCRIPT_MODE)]
    if use_https:
        files.append((CERT_FILE, get_file(lente, CERT_FILE, offer), FILE_MODE))
    for file in files:
        write(*file)
    if settings is None:
        # the other settings of a Prism are set in Lente
        write_settings({"site_key": site_key, "use_https": use_https})
    else:
        os.chmod(SETTINGS_FILE, SECRET_MODE)


def configured():
    """ Fails if there are no settings, or only the example of the scripts repo """
    if not is_configured(load_settings()):
        sys.exit(1)


def lente_settings(site_key, use_https, password, upstream_url):
    """ What a new Lente needs to start, with those of the example that are not changed here.  The
    other settings are made on its Settings page

    :param password: of a database that is already there, empty for a new one
    :param upstream_url: None for the root Lente
    """
    example = load_settings() or {}
    example.pop("demo", None)  # not used any more
    write_settings({
        **example,
        "site_key": site_key,
        "use_https": use_https == "y",
        "root_authority": upstream_url is None,
        "result_server_url": upstream_url,
        "postgres": {DATABASE: {"user": DATABASE_USER, "ip": LOCALHOST,
                                "pw": password or secrets.token_urlsafe(SECRET_BYTES)}}})


def root_settings(use_https):
    """ The password of a database that is already there is on stdin, or an empty line """
    lente_settings(secrets.token_urlsafe(SECRET_BYTES), use_https, read_secret(), None)


def enroll_lente(url, computer):
    """ Exchange the code on stdin for the secret of this computer """
    body = json.dumps({"computer": computer, "code": read_secret().strip()})
    lines = [line for line in read_secrets() if not line.startswith(f"{SECRET_UPSTREAM}=")]
    status, _retry, data = UpstreamLente(url).get("/station/enroll", "POST", body)
    if status == 403:
        raise Problem("the Lente above refused the code.  It may be wrong, used, expired or for "
                      f"another name than '{computer}'")
    if status == 429:
        raise Problem("too many wrong codes, wait 10 minutes and try again")
    try:
        secret = json.loads(data)["secret"]
    except (ValueError, KeyError, TypeError):
        raise Problem(f"unexpected reply from the Lente above, status code {status}")
    write(SECRETS_FILE, "\n".join([*lines, f"{SECRET_UPSTREAM}='{secret}'", ""]).encode(),
          SECRET_MODE)


def downstream_lente(url, computer, use_https):
    """ The settings and the image of a Lente with another one above it.  The site_key and the
    password of a database that is already there are on stdin, or empty lines
    """
    settings, site_key, password = load_settings(), read_secret(), read_secret()
    if settings:
        site_key = settings.get("site_key")
        if settings.get("result_server_url") != url:
            raise Problem(f"result_server_url in {SETTINGS_FILE} is not {url}")
    upstream = UpstreamLente(url, computer, upstream_secret())
    library = get_reply(lambda nonce: upstream.get(f"/serverDeployment?nonce={nonce}"),
                        "deployment", deployment_key(site_key))
    version = library["released"].get(PRODUCT_LENTE)
    if version is None:
        raise Problem("the Lente above has no image of Lente yet, try again later")
    image = next(i for i in library["images"][PRODUCT_LENTE] if i["version"] == version)
    if settings is None:
        lente_settings(site_key, use_https, password, url)
    print(f"The Lente above has Lente {version}, {image['size'] // 10 ** 6} MB", flush=True)
    pull_image(upstream, image["digest"])


def database_password():
    print(load_settings()["postgres"][DATABASE]["pw"])


def scheme():
    print(HTTPS if load_settings().get("use_https") else "http")


ACTIONS = {action.__name__: action
           for action in (prism_files, configured, root_settings, enroll_lente, downstream_lente,
                          database_password, scheme)}
try:
    ACTIONS[sys.argv[1]](*sys.argv[2:])
except (Problem, OSError) as e:
    sys.exit(f"ERROR: {e}")
except KeyboardInterrupt:
    sys.exit(1)
PYTHON
)

# ask_site_key <variable> <question>
ask_site_key () {
    echo "The site_key is in your password manager.  Or run this on the computer of that Lente:"
    echo "    $SHOW_SITE_KEY"
    ask_secret "$1" "$2"
}

# files_from_lente <http|https> <ip address>: prism.sh and the settings, for the first time or again
files_from_lente () {
    local site_key=""
    if [[ ! -e $SETTINGS_FILE ]]; then
        ask_site_key site_key "site_key of your Lente, it is not shown"
    fi
    # printf is part of bash, so the key is not in the process list
    printf '%s\n' "$site_key" \
        | python_action prism_files "$1" "$2" "$LENTE_PORT" \
        || fail "Prism is not installed, nothing in $PWD was changed"
}

# --- Prism and Lente ---

# ask_restart <title> <options file>: sets restart_args, empty if it is saved
ask_restart () {
    restart_args=()
    if ! grep -qs '^restart=' "$2"; then
        if ask_yes "Start $1 every time this computer starts?" y; then
            restart_args=(--restart=always)
        else
            restart_args=(--restart=no)
        fi
    fi
}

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

# --- Prism ---

install_prism () {
    local scheme=$1 server=$2 name=$3 restart_args pull_args=()
    say "Prism, in $PRISM_DIR"
    mkdir -p "$PRISM_DIR" && cd "$PRISM_DIR" || fail "$PRISM_DIR can't be used"
    files_from_lente "$scheme" "$server"
    set_computer_name "$name"

    ask_restart Prism "$PRISM_OPTIONS_FILE"
    # the first time an image that is already here can be of any age
    [[ -e $PRISM_OPTIONS_FILE ]] || pull_args=(--pull)

    say "Enrolment with Lente"
    if ! grep -qsFx "server=$server" "$PRISM_OPTIONS_FILE" \
            || ask_yes "This station was enrolled before.  Enrol it again, with a new code?" n; then
        ./prism.sh --server="$server" "${pull_args[@]}" enroll \
            || fail "not enrolled.  Run this script again, it continues from here"
    fi

    say "Starting Prism"
    ./prism.sh "${restart_args[@]}" start || fail "Prism did not start"
    wait_for_page Prism "$scheme://127.0.0.1:$PRISM_PORT/" prism
    say "Prism is installed"
    echo "It runs at $scheme://127.0.0.1:$PRISM_PORT"
    echo "Lente sends the accounts that have 'Sync Users' to '$(hostname) Prism' by itself, within"
    echo "a minute or so.  Until then nobody can log in."
}

# --- the root Lente and any other one ---

# In the public folder.  Until the first start an image that is already here can be of any age
has_lente_image () {
    [[ -e $LENTE_OPTIONS_FILE ]] && docker image inspect "$LENTE_IMAGE" > /dev/null 2>&1
}

# Sets use_https, and db_password, which is empty if there is no database yet
ask_lente_settings () {
    use_https=n db_password=""
    ask_yes "Use HTTPS, so that passwords and results are encrypted on the network?" y \
        && use_https=y
    if [[ -e "$POSTGRES_DIR/datadir" ]]; then
        echo "There is a database in $POSTGRES_DIR already."
        ask_secret db_password "Its password, it is not shown"
        [[ -n $db_password ]] || fail "the password of the database is needed"
    fi
}

make_certificate () {
    if [[ -e cert.pem && -e key.pem ]]; then
        return
    fi
    (umask 077 && openssl req -x509 -newkey rsa:4096 -nodes -out cert.pem -keyout key.pem \
        -days "$CERT_DAYS" -config openssl_req.cnf 2> /dev/null) && chmod 644 cert.pem \
        || fail "the certificate could not be made"
    echo "Made cert.pem and key.pem, the browser asks you to accept the certificate"
}

start_postgres () {
    if [[ -n $(docker ps -aq --filter "name=^$POSTGRES_CONTAINER$") ]]; then
        docker start "$POSTGRES_CONTAINER" > /dev/null || fail "the database did not start"
        return
    fi
    local password
    password=$(python_action database_password) || fail "no database password in $SETTINGS_FILE"
    mkdir -p "$POSTGRES_DIR"
    if ! docker image inspect "$POSTGRES_IMAGE" > /dev/null 2>&1; then
        docker pull "$POSTGRES_IMAGE" \
            || fail "$POSTGRES_IMAGE could not be downloaded, it needs internet access"
    fi
    # without a value docker takes it from the environment, so it is not in the process list
    POSTGRES_PASSWORD=$password docker run --name "$POSTGRES_CONTAINER" --restart=always \
        -p 127.0.0.1:5432:5432 -v "$POSTGRES_DIR/datadir:/var/lib/postgresql/data" \
        -e POSTGRES_PASSWORD -d "$POSTGRES_IMAGE" > /dev/null \
        || fail "the database did not start.  Is another Postgres on port 5432?"
}

# The first admin account
add_admin () {
    local default=n email password again
    [[ -e $LENTE_OPTIONS_FILE ]] || default=y
    ask_yes "Add an admin account?" "$default" || return 0
    while true; do
        ask email "Email of the admin" ""
        ask_secret password "Password, at least 12 characters"
        ask_secret again "Same password again"
        if [[ $password != "$again" ]]; then
            echo "The passwords are not the same"
        elif printf '%s\n' "$password" | docker run --rm -i --entrypoint python \
                -v "$PWD:/app/public" "$LENTE_IMAGE" -m web_app.common.add_admin "$email"; then
            return
        fi
    done
}

# In the public folder, after the settings, the scripts and the image are there
start_lente () {
    local scheme restart_args
    scheme=$(python_action scheme) || fail "$SETTINGS_FILE can't be used"
    [[ $scheme == "http" ]] || make_certificate
    start_postgres
    add_admin
    ask_restart Lente "$LENTE_OPTIONS_FILE"
    say "Starting Lente"
    ./lente.sh "${restart_args[@]}" start || fail "Lente did not start"
    wait_for_page Lente "$scheme://127.0.0.1:$LENTE_PORT/ready" lente
    installed_at="$scheme://127.0.0.1:$LENTE_PORT"
}

# The address on this computer, and those for other computers.  Those of Docker only work here
show_addresses () {
    local interface address others=()
    while read -r _ interface _ address _; do
        [[ $interface =~ $DOCKER_INTERFACES ]] || others+=("${address%/*}")
    done < <(ip -4 -o addr show scope global 2> /dev/null)
    echo "It runs at $installed_at"
    if [[ ${#others[@]} != 0 ]]; then
        echo "From another computer use the address of the network that both are on:"
        for address in "${others[@]}"; do
            echo "    ${installed_at/127.0.0.1/$address}"
        done
    fi
}

# --- the root Lente ---

# set_repo_host <url>: sets repo_host and repo_port, fails if it is not an SSH address
set_repo_host () {
    repo_port=22
    if [[ $1 =~ ^ssh://([A-Za-z0-9._-]+@)?([A-Za-z0-9.-]+)(:([0-9]+))?/[^[:space:]]+$ ]]; then
        repo_host=${BASH_REMATCH[2]}
        repo_port=${BASH_REMATCH[4]:-22}
    elif [[ $1 =~ ^[A-Za-z0-9._-]+@([A-Za-z0-9.-]+):[^[:space:]]+$ ]]; then
        repo_host=${BASH_REMATCH[1]}
    else
        return 1
    fi
}

# Sistemi's repo, with HTTPS or SSH, with or without .git
is_sistemi_repo () {
    local url=${1%/}
    url=${url,,}
    [[ $1 == "$SISTEMI_REPO" \
        || ${url%.git} =~ ^(https://|ssh://|)([^/@]+@)?github\.com[:/]sistemicorp/scripts$ ]]
}

# ask_repo <question>: sets url, empty for Sistemi's repo, and repo_host and repo_port
ask_repo () {
    while true; do
        ask url "$1" ""
        if [[ -z $url ]] || is_sistemi_repo "$url"; then
            url=""
            return
        fi
        set_repo_host "$url" && return
        echo "'$url' is not an SSH address, for example git@github.com:my-company/scripts.git"
    done
}

# get_repo_access <url>: sets ssh_command, with a key that is only for this repo, and refs, the
# branches of the repo.  git_pull_watcher.sh uses the same key
get_repo_access () {
    local key_dir=$REPO_KEY_DIR known_hosts
    [[ ! -e "$ROOT_LENTE_DIR/.ssh/$REPO_KEY" ]] || key_dir="$ROOT_LENTE_DIR/.ssh"
    known_hosts="$key_dir/known_hosts"
    mkdir -p "$key_dir" && chmod 700 "$key_dir" || fail "$key_dir can't be used"
    if [[ ! -e "$key_dir/$REPO_KEY" ]]; then
        ssh-keygen -q -t ed25519 -N "" -C "lente-git-pull@$(hostname)" \
            -f "$key_dir/$REPO_KEY" || fail "no SSH key could be made"
    fi
    if ! ssh-keyscan -p "$repo_port" "$repo_host" 2> /dev/null > "$known_hosts" \
            || [[ ! -s $known_hosts ]]; then
        fail "$repo_host can't be reached"
    fi
    chmod 600 "$known_hosts"
    echo "The fingerprints of $repo_host:"
    ssh-keygen -l -f "$known_hosts"
    echo ""
    if [[ $repo_host == "$GITHUB_HOST" ]]; then
        echo "Compare them with those on this page of GitHub, open it in a browser:"
        echo "    $GITHUB_FINGERPRINTS_URL"
    else
        echo "Compare them with those on the web site of $repo_host, or ask who manages it."
    fi
    ask_yes "Are they the same?" n || fail "stopped, nothing was sent to $repo_host"

    echo ""
    echo "Add this key to the repo.  On GitHub: Settings, Deploy keys, Add deploy key, without"
    echo "write access."
    echo ""
    cat "$key_dir/$REPO_KEY.pub"
    echo ""
    ssh_command="ssh -i '$key_dir/$REPO_KEY' -o UserKnownHostsFile='$known_hosts'"
    ssh_command+=" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes"
    while true; do
        ask_yes "Is the key added?" y || fail "run this script again when the key is added"
        refs=$(GIT_SSH_COMMAND=$ssh_command git ls-remote --symref "$1" HEAD "refs/heads/*") \
            && break
    done
}

# ask_branch <url>: sets branch, one that the repo has
ask_branch () {
    local main_branch
    [[ $refs == *$'\trefs/heads/'* ]] || fail "$1 is empty, it must be a copy of $SISTEMI_REPO"
    main_branch=$(sed -n 's|^ref: refs/heads/\(.*\)\tHEAD$|\1|p' <<< "$refs")
    while true; do
        ask branch "Branch that Lente uses" "$main_branch"
        cut -f 2 <<< "$refs" | grep -qFx "refs/heads/$branch" && return
        echo "The repo has no branch '$branch'"
    done
}

scripts_git () {
    git -C "$SCRIPTS_REPO_DIR" "$@"
}

scripts_url () {
    scripts_git config --get remote.origin.url
}

# The clone of the scripts repo, new or changed from Sistemi's repo to the user's own
get_scripts_repo () {
    local url repo_host repo_port ssh_command refs branch
    if [[ -e $KEPT_SETTINGS ]]; then  # the computer was stopped in change_scripts_repo
        mv -f "$KEPT_SETTINGS" "$ROOT_LENTE_DIR/$SETTINGS_FILE" \
            || fail "$KEPT_SETTINGS has the settings of Lente, it could not be moved back"
    fi
    if [[ -e $KEPT_LICENSE && -e "$ROOT_LENTE_DIR/sistemi.lic" ]]; then
        rm -f "$KEPT_LICENSE"  # the one of the user's repo is there
    elif [[ -e $KEPT_LICENSE ]]; then
        mv "$KEPT_LICENSE" "$ROOT_LENTE_DIR/sistemi.lic" \
            || fail "$KEPT_LICENSE is the license of Lente, it could not be moved back"
    fi
    if [[ -e "$SCRIPTS_REPO_DIR/.git" ]]; then
        echo "$SCRIPTS_REPO_DIR is already there"
        if is_sistemi_repo "$(scripts_url)"; then
            echo "This Lente uses Sistemi's example scripts."
            ask_repo "SSH address of your scripts repo, or Enter to keep them"
            [[ -z $url ]] || change_scripts_repo "$url"
        fi
        return
    fi
    ask_repo "SSH address of your scripts repo, or Enter to start with Sistemi's example scripts"
    if [[ -z $url ]]; then
        git clone "$SISTEMI_REPO" "$SCRIPTS_REPO_DIR" \
            || fail "$SISTEMI_REPO could not be downloaded, it needs internet access"
        return
    fi
    get_repo_access "$url"
    ask_branch "$url"
    GIT_SSH_COMMAND=$ssh_command git clone --branch "$branch" "$url" "$SCRIPTS_REPO_DIR" \
        || fail "$url could not be downloaded, run this script again"
}

# --- from Sistemi's repo to the user's own ---

not_changed () {
    scripts_git update-ref -d "$NEW_SCRIPTS" 2> /dev/null
    fail "$1
The scripts of Lente were not changed."
}

# Fails if work of the user would be lost.  settings.json is not looked at, it is kept
check_local_changes () {
    local changed
    [[ ! -e "$ROOT_LENTE_DIR/.git_pull_running" ]] \
        || not_changed "A git pull is running, try again when it is done."
    scripts_git symbolic-ref -q HEAD > /dev/null && scripts_git rev-parse -q "@{upstream}" \
        > /dev/null 2>&1 || not_changed "$SCRIPTS_REPO_DIR is not on a branch of Sistemi's repo."
    changed=$(scripts_git status --porcelain --untracked-files=no \
        -- . ":(exclude)public/$SETTINGS_FILE") || not_changed "$SCRIPTS_REPO_DIR can't be read."
    [[ -z $changed ]] || not_changed "$SCRIPTS_REPO_DIR has local changes:
$changed
Commit them in your own repo, and undo them here."
}

# check_new_scripts <branch>: fails if they can't replace the ones that are here.  Sets new_license
# if the repo has a license that replaces the one that is here
check_new_scripts () {
    local file lost tips=(HEAD) in_the_way=()
    scripts_git merge-base HEAD "$NEW_SCRIPTS" > /dev/null \
        || not_changed "The repo has another history, it must be a copy of $SISTEMI_REPO."
    for file in "${SCRIPTS_FILES[@]}"; do
        scripts_git cat-file -e "$NEW_SCRIPTS:public/$file" 2> /dev/null \
            || not_changed "The branch $1 has no public/$file."
    done
    # a local branch with this name is replaced
    ! scripts_git show-ref --verify -q "refs/heads/$1" || tips+=("refs/heads/$1")
    lost=$(scripts_git log --oneline "${tips[@]}" --not "$NEW_SCRIPTS" --remotes=origin) \
        || not_changed "$SCRIPTS_REPO_DIR can't be read."
    [[ -z $lost ]] || not_changed "$SCRIPTS_REPO_DIR has commits that are not in your repo:
$lost
Push them to your repo first."
    # such as users.sqlite, git replaces a file of .gitignore without a question
    while IFS= read -r -d '' file; do
        if [[ ! -e "$SCRIPTS_REPO_DIR/$file" || $file == "public/$SETTINGS_FILE" ]]; then
            continue
        elif [[ $file == public/sistemi.lic ]]; then
            new_license=yes
        else
            in_the_way+=("$file")
        fi
    done < <(scripts_git diff -z --name-only --no-renames --diff-filter=A HEAD "$NEW_SCRIPTS")
    [[ ${#in_the_way[@]} == 0 ]] || not_changed "Your repo has files that would replace those of this computer:
$(printf '%s\n' "${in_the_way[@]}")
Don't delete the accounts or stations here, remove these files from your repo."
}

# use_scripts <branch> <commit> <commit of the remote branch> <url>
use_scripts () {
    scripts_git checkout -q --no-overwrite-ignore --no-track -B "$1" "$2" || return
    scripts_git remote remove origin 2> /dev/null  # it is gone if a change failed half way
    scripts_git remote add origin "$4" \
        && scripts_git update-ref "refs/remotes/origin/$1" "$3" \
        && scripts_git branch -q --set-upstream-to="origin/$1" "$1"
}

# Back to what it was, after use_scripts failed half way
put_scripts_back () {
    use_scripts "$old_branch" "$old_commit" "$old_upstream" "$old_url" || return
    if [[ $branch != "$old_branch" && -n $replaced ]]; then
        scripts_git update-ref "refs/heads/$branch" "$replaced"
    elif [[ $branch != "$old_branch" ]]; then
        scripts_git update-ref -d "refs/heads/$branch"
    fi
}

# scripts_version <commit>: as Lente shows it
scripts_version () {
    scripts_git show "$1:public/VERSION" 2> /dev/null | sed -n 's/^version=//p' | tr - .
}

# change_scripts_repo <url>: all is checked before the first change.  A new remote and a pull are
# not enough, the user's repo can be older than what is here
change_scripts_repo () {
    local url=$1 old_branch old_commit old_upstream old_url replaced failed="" others
    local license="$ROOT_LENTE_DIR/sistemi.lic" new_license=""
    local settings="$ROOT_LENTE_DIR/$SETTINGS_FILE" tracked="public/$SETTINGS_FILE"
    check_local_changes
    get_repo_access "$url"
    ask_branch "$url"
    GIT_SSH_COMMAND=$ssh_command scripts_git fetch -q --no-tags "$url" \
        "+refs/heads/$branch:$NEW_SCRIPTS" || not_changed "$url could not be downloaded."
    check_new_scripts "$branch"
    echo "The scripts change from version $(scripts_version HEAD) to $(scripts_version \
        "$NEW_SCRIPTS"), of the branch $branch."
    echo "The accounts, stations, results and settings stay.  Lente is started again."
    [[ -z $new_license ]] || echo "The license of your repo replaces the one of this computer."
    ask_yes "Continue?" y || not_changed "Stopped."
    check_local_changes  # again, git pull can have been pressed

    old_branch=$(scripts_git symbolic-ref --short HEAD)
    old_commit=$(scripts_git rev-parse HEAD)
    old_upstream=$(scripts_git rev-parse "@{upstream}")
    old_url=$(scripts_url)
    replaced=$(scripts_git rev-parse -q --verify "refs/heads/$branch")
    trap '' INT TERM HUP  # git does not stop half way either
    if [[ -e $settings ]]; then
        mv "$settings" "$KEPT_SETTINGS" || not_changed "$settings could not be moved."
    fi
    if [[ -n $new_license ]]; then  # git does not replace it
        mv "$license" "$KEPT_LICENSE" || failed=yes
    fi
    if scripts_git cat-file -e "HEAD:$tracked" 2> /dev/null; then
        scripts_git checkout -q HEAD -- "$tracked" || failed=yes
    fi
    if [[ -n $failed ]] || ! use_scripts "$branch" "$NEW_SCRIPTS" "$NEW_SCRIPTS" "$url"; then
        failed=yes
        put_scripts_back || failed=broken
    fi
    if [[ -e $KEPT_SETTINGS ]]; then
        mv -f "$KEPT_SETTINGS" "$settings" \
            || fail "$KEPT_SETTINGS has the settings of Lente, move it to $settings"
    fi
    if [[ -e $KEPT_LICENSE && -n $failed ]]; then
        mv -f "$KEPT_LICENSE" "$license" \
            || fail "$KEPT_LICENSE is the license of Lente, move it to $license"
    fi
    rm -f "$KEPT_LICENSE"
    trap - INT TERM HUP
    [[ $failed != broken ]] || fail "Git could not change the scripts, and could not go back to those
of before, see above.  $SCRIPTS_REPO_DIR has the commit $old_commit of $old_url."
    [[ -z $failed ]] || not_changed "Git could not change the scripts, see above."
    scripts_git update-ref -d "$NEW_SCRIPTS"

    echo "Lente uses $url now, branch $branch"
    others=$(scripts_git status --porcelain -- . ":(exclude)$tracked" | sed -n 's/^?? /  /p')
    [[ -z $others ]] || printf '%s\n' "These are not in your repo, they stay here:" "$others"
}

# The files of a clone that Lente needs, and the key in the place where git_pull_watcher.sh has it
check_clone () {
    local file
    for file in "${SCRIPTS_FILES[@]}"; do
        if [[ ! -e "$ROOT_LENTE_DIR/$file" ]]; then
            fail "$ROOT_LENTE_DIR has no $file, the repo must be a copy of Sistemi's scripts repo"
        fi
    done
    if [[ -e "$REPO_KEY_DIR/$REPO_KEY" && ! -e "$ROOT_LENTE_DIR/.ssh" ]]; then
        mv "$REPO_KEY_DIR" "$ROOT_LENTE_DIR/.ssh" || fail "the SSH key could not be moved"
    fi
}

# The settings of a new root Lente.  Those of an installed one are not changed
make_root_settings () {
    local use_https db_password
    if python_action configured; then
        echo "$SETTINGS_FILE is already made, it is not changed"
        chmod 600 "$SETTINGS_FILE"
        return
    fi
    if [[ -e $LENTE_OPTIONS_FILE ]]; then
        echo "This Lente was started before, but $PWD/$SETTINGS_FILE is"
        echo "missing, or has no valid site_key.  If it was lost, put it back from your backup and run"
        echo "this script again.  A new file has another site_key, and the stations can't work with"
        echo "this Lente until they have it too."
        ask_yes "Make a new $SETTINGS_FILE?" n || fail "$SETTINGS_FILE is missing, it was not made"
    fi
    ask_lente_settings
    printf '%s\n' "$db_password" | python_action root_settings "$use_https" \
        || fail "$SETTINGS_FILE could not be written"
}

# git_pull_watcher.sh as a service, for the "git pull" button of the Station Manager
install_watcher () {
    local unit
    unit=$(mktemp)
    cat > "$unit" << UNIT
[Unit]
Description=Lente Git Pull Watcher
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$(id -un)
WorkingDirectory=$SCRIPTS_REPO_DIR
ExecStart=$ROOT_LENTE_DIR/git_pull_watcher.sh
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
    as_root "add the git pull service" install -m 644 "$unit" "$SYSTEMD_DIR/$WATCHER_SERVICE"
    rm -f "$unit"
    as_root "find the new service" systemctl daemon-reload
    as_root "start it now and with the computer" systemctl enable "$WATCHER_SERVICE"
    as_root "start it" systemctl restart "$WATCHER_SERVICE"
}

install_root_lente () {
    local installed_at
    set_computer_name "$1"
    say "The scripts repo, in $SCRIPTS_REPO_DIR"
    get_scripts_repo
    check_clone
    cd "$ROOT_LENTE_DIR" || fail "$ROOT_LENTE_DIR can't be used"

    say "Lente"
    make_root_settings
    if ! has_lente_image; then
        docker pull "$LENTE_IMAGE" \
            || fail "$LENTE_IMAGE could not be downloaded, it needs internet access.
Run this script again, it continues from here"
    fi
    start_lente
    install_watcher

    say "Lente is installed"
    show_addresses
    echo "To do:"
    echo "- Give this computer a fixed IP address"
    echo "- Keep the site_key in your password manager, every computer needs it.  To see it:"
    echo "    grep site_key $ROOT_LENTE_DIR/$SETTINGS_FILE"
    echo "- Log in to Lente and follow the 'Setup' panel on its Home page, it shows what is left to do"
}

# --- a Lente with another one above it ---

# enroll_with_upstream <url> <computer>
enroll_with_upstream () {
    local code
    # after the first start only root can read the file
    if [[ -e $SECRETS_FILE ]] && { [[ ! -r $SECRETS_FILE ]] || ! ask_yes \
            "This computer was enrolled before.  Enrol it again, with a new code?" n; }; then
        return
    fi
    echo "On the Lente above, make a code for '$2' in the Station Manager, with 'New Code'."
    ask code "Code" ""
    printf '%s\n' "$code" | python_action enroll_lente "$1" "$2" \
        || fail "not enrolled.  Run this script again, it continues from here"
}

# get_downstream_lente <url> <computer>: settings.json and the image
get_downstream_lente () {
    local site_key="" use_https=n db_password=""
    if [[ -e $SETTINGS_FILE ]]; then
        echo "$SETTINGS_FILE is already made, it is not changed"
        has_lente_image && return
    else
        ask_site_key site_key "site_key of the Lente above, it is not shown"
        ask_lente_settings
    fi
    printf '%s\n' "$site_key" "$db_password" \
        | python_action downstream_lente "$1" "$2" "$use_https" \
        || fail "Lente is not installed.  Run this script again, it continues from here"
}

install_downstream_lente () {
    local url=$1 installed_at computer
    set_computer_name "$2"
    computer="$(hostname) Lente"
    mkdir -p "$LENTE_DIR" && cd "$LENTE_DIR" || fail "$LENTE_DIR can't be used"

    say "Enrolment with the Lente above, $url"
    enroll_with_upstream "$url" "$computer"
    say "Lente, in $LENTE_DIR"
    get_downstream_lente "$url" "$computer"
    if [[ ! -e prism/api.py ]]; then
        docker run --rm --network=host --hostname="$(hostname)" --entrypoint python \
            -v "$PWD:/app/public" "$LENTE_IMAGE" -m core.scripts_fetch \
            || fail "the scripts could not be downloaded from the Lente above"
    fi
    start_lente

    say "Lente is installed"
    show_addresses
    echo "To do:"
    echo "- Give this computer a fixed IP address, the computers below it need it"
    echo "- Log in to Lente and follow the 'Setup' panel on its Home page, it shows what is left to do"
}

is_ip_address () {
    local octet='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
    [[ $1 =~ ^${octet}(\.${octet}){3}$ ]]
}

# set_upstream_url <address>: sets upstream_url, as it is in settings.json
set_upstream_url () {
    local address=${1%/}
    if [[ $address =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]]; then
        upstream_url=$address
        return
    fi
    address=${address#http://}
    address=${address%":$LENTE_PORT"}
    is_ip_address "$address" || fail "'$1' is not an IP address, or https:// and a name"
    upstream_url="http://$address:$LENTE_PORT"
}

main () {
    local args=("$@") name="" address="" scheme=http is_lente="" upstream_url
    local packages=(curl python3 openssl update-ca-certificates=ca-certificates)
    while [[ $# -gt 0 ]]; do
        case "$1" in
          --help|-h) usage; exit 0;;
          --lente) is_lente=yes;;
          --name=*) name="${1#*=}"
            is_valid_name "$name" || fail "--name is not valid: '$name'";;
          -*) fail "unknown option: $1";;
          *) [[ -z $address ]] || fail "only one address is allowed: $address, $1"
            address="$1";;
        esac
        shift
    done
    check_computer
    if [[ -n $is_lente ]]; then
        [[ -z $address ]] || set_upstream_url "$address"
        if [[ -z $IN_DOCKER_GROUP ]]; then
            if [[ -n $address ]]; then
                echo "This installs a Lente below the Lente at $upstream_url, and its database."
            else
                echo "This installs the root Lente, its database, and a copy of the scripts repo."
                echo "It adds a service for the 'git pull' button.  For a Lente with another one"
                echo "above it, stop and give the address of that one, see --help."
            fi
            echo "It also installs what is missing of Docker, ${packages[*]#*=},"
            echo "and lets this account use Docker.  It can change the name of this computer.  It"
            echo "uses sudo for these, and shows each command."
            ask_yes "Continue?" y || exit 1
        fi
        [[ -n $address ]] || packages+=(git ssh-keyscan=openssh-client)
        install_packages "${packages[@]}"
        install_docker "${args[@]}"
        if [[ -n $address ]]; then
            install_downstream_lente "$upstream_url" "$name"
        else
            install_root_lente "$name"
        fi
        return
    fi
    if [[ -z $address ]]; then
        usage
        fail "the address of Lente is missing"
    fi
    if [[ $address =~ ^(https?)://(.*)$ ]]; then
        scheme=${BASH_REMATCH[1]} address=${BASH_REMATCH[2]}
    fi
    address=${address%/}
    address=${address%":$LENTE_PORT"}
    is_ip_address "$address" || fail "'$address' is not an IP address"

    if [[ -z $IN_DOCKER_GROUP ]]; then
        echo "This installs Prism for Lente at $address.  If they are missing it also installs"
        echo "Docker, curl and Python 3, and lets this account use Docker.  It can change the name"
        echo "of this computer.  It uses sudo for these, and shows each command."
        ask_yes "Continue?" y || exit 1
    fi
    install_packages curl python3
    install_docker "${args[@]}"
    install_prism "$scheme" "$address" "$name"
}

# the last line, so that a file that is cut off does nothing
main "$@"
