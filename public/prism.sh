#!/bin/bash

TITLE=Prism
CONTAINER=prism
# in the public folder, "name=value" lines
OPTIONS_FILE=.prism_options
# Lente can't use the same public folder
OTHER_TITLE=Lente
OTHER_OPTIONS_FILE=.lente_options
OPTION_NAMES="server hostname restart image"
default_server=""
default_hostname=$(hostname)
default_restart=no
default_image=sistemicorp/prismng
SETTINGS_FILE=settings.json
STATION_SETTINGS_FILE=station_settings.json
SITE_KEY_DEMO=demo-site-key-change-me  # refused by Prism and Lente
INSTALL_GUIDE=https://sistemicorp.github.io/scripts/build/html/install_guide.html
# seconds docker stop waits: an aborted test runs its teardown item first
STOP_TIMEOUT_SEC=20
SITE_KEY_BYTES=24
# in the image, see admin
ADD_ADMIN=prism_app.common.add_admin
EXIT_OLD_IMAGE=3

usage () {
  echo "Usage: prism.sh [flags] <command>"
  echo ""
  echo "Run it from the public folder.  Lente on the same computer needs its own folder."
  echo ""
  echo "The flags are saved in $OPTIONS_FILE when the command"
  echo "succeeds, and are used when they are not given.  A flag that is given replaces the saved one."
  echo ""
  echo "command:"
  echo "  start                     Start Prism, and show the options it uses"
  echo ""
  echo "  enroll                    Enrol this station with Lente, before its first start, or when"
  echo "                            Lente refuses it.  Asks for a code from Lente."
  echo ""
  echo "  update                    Get the version of Prism that Lente offers, no internet is needed."
  echo "                            Prism is started again if it was running."
  echo ""
  echo "  admin <login name>        Add an admin account, asks for its password.  For a Prism without"
  echo "                            Lente, with a Lente the accounts come from there."
  echo "                            Makes $SETTINGS_FILE if there is none.  Prism can be running."
  echo "  admin --reset <login name>"
  echo "                            Set a new password on an admin account, if it is forgotten"
  echo ""
  echo "  stop                      Stop Prism, and cancel an update that is in progress"
  echo ""
  echo "flags (start, enroll, update, admin):"
  echo "    --server=, -s    (REQUIRED the first time) Lente IP address. Use 'none' if no Lente."
  echo "    --hostname=, -h  Specify an alternative hostname for this computer (default $default_hostname)"
  echo "    --restart=, -r   <always|no> (default no) 'always' will start Prism EVERY time the"
  echo "                     computer is booted, which is typically used on a node that"
  echo "                     is in actual deployment."
  echo "                     To disable restart, use '--restart=no start'"
  echo "    --image=, -i     Docker image to use (default $default_image, the version of Lente)."
  echo "                     A tag holds this computer at that version, also from Lente, for example"
  echo "                     '-i $default_image:<tag> update'"
  echo "                     '-i latest update' goes back to the version that Lente offers."
  echo "    --hub            Download from Docker Hub instead of Lente.  Without a tag it is still the"
  echo "                     version that Lente offers.  This is not saved."
  echo "    --pull           Only for enroll: get the image also if there is one on this computer."
  echo "                     This is not saved."
  echo ""
}

if [[ $1 == "--help" ]] || [[ $1 == "" ]] ; then
  usage
  exit 0
fi

OS=$(uname -s)
OS_MACOS=Darwin
if [[ $OS == "$OS_MACOS" ]]; then
    # the images are amd64 only, Apple silicon runs them with emulation
    export DOCKER_DEFAULT_PLATFORM=linux/amd64
fi

# --- common: the same text in prism.sh and lente.sh, each works without the other file ---

DOCKER_SOCKET=/var/run/docker.sock
LENTE_PORT=6595

# where the image that Lente offers is downloaded from: lente or hub
image_source=lente
if [[ $OS == "$OS_MACOS" ]]; then
    # Docker runs in a virtual machine there, it may not reach 127.0.0.1 of the Mac
    image_source=hub
fi

fail () {
    echo "$1" >&2
    exit 1
}

# valid_option <name> <value>
valid_option () {
    local octet='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
    local ip="^${octet}(\.${octet}){3}$"
    local host='^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$'
    local image='^[A-Za-z0-9][A-Za-z0-9._/:@-]*$'
    case "$1" in
      server) [[ $2 == "none" || $2 =~ $ip ]];;
      hostname) [[ $2 =~ $host ]];;
      restart) [[ $2 == "always" || $2 == "no" ]];;
      image) [[ $2 =~ $image ]];;
      *) return 1;;
    esac
}

# give_option <name> <value>: an option from the command line
give_option () {
    if ! valid_option "$1" "$2"; then
        fail "--$1 is not valid: '$2'"
    fi
    if [[ $1 == "image" && ( $2 == "latest" || $2 == "${default_image}:latest" ) ]]; then
        set -- image "$default_image"
    fi
    printf -v "opt_$1" %s "$2"
    printf -v "source_$1" given
}

# Sets opt_<name> for the options that are not given: the saved value, else the default.
# The file is only read as text, it is never run.
load_options () {
    local line name value source line_num=0 seen=" "
    if [[ -e $OPTIONS_FILE ]]; then
        if [[ ! -f $OPTIONS_FILE || ! -r $OPTIONS_FILE ]]; then
            fail "$OPTIONS_FILE can't be read, nothing was changed"
        fi
        while IFS= read -r line || [[ -n $line ]]; do
            line_num=$((line_num + 1))
            name="${line%%=*}"
            value="${line#*=}"
            if [[ $line != *=* || " $OPTION_NAMES " != *" $name "* || $seen == *" $name "* ]] \
                    || ! valid_option "$name" "$value"; then
                echo "$OPTIONS_FILE line $line_num is not valid, nothing was changed." >&2
                fail "Correct it, or delete the file and give all the options again."
            fi
            seen="$seen$name "
            source="source_$name"
            if [[ -z ${!source} ]]; then
                printf -v "opt_$name" %s "$value"
                printf -v "source_$name" saved
            fi
        done < "$OPTIONS_FILE"
    fi
    for name in $OPTION_NAMES; do
        source="source_$name"
        if [[ -z ${!source} ]]; then
            value="default_$name"
            printf -v "opt_$name" %s "${!value}"
            printf -v "source_$name" default
        fi
    done
}

# Saves the options that were given now or before.  The default image is not saved, a saved
# image holds this computer at that version.
save_options () {
    local name value source
    for name in $OPTION_NAMES; do
        value="opt_$name"
        source="source_$name"
        if [[ ${!source} != "default" && ! ( $name == "image" && ${!value} == "$default_image" ) ]]
        then
            echo "$name=${!value}"
        fi
    done > "$OPTIONS_FILE.new" && mv -f "$OPTIONS_FILE.new" "$OPTIONS_FILE" \
        || fail "The options could not be saved in $OPTIONS_FILE"
}

show_options () {
    local name value source note
    echo "$TITLE options:"
    for name in $OPTION_NAMES; do
        value="opt_$name"
        source="source_$name"
        note=""
        if [[ $name == "image" && ${!value} != "$default_image" ]]; then
            note=", held at this image, --image=latest clears it"
        fi
        echo "  $name = ${!value} (${!source}$note)"
    done
}

# There is only one container, so one that runs from another folder is replaced.  For example
# Prism of a scripts repo that is used for development.
warn_other_folder () {
    local folder
    folder=$(docker inspect --type=container \
        -f '{{range .Mounts}}{{if eq .Destination "/app/public"}}{{.Source}}{{end}}{{end}}' \
        $CONTAINER 2> /dev/null)
    folder=${folder#/host_mnt}  # Docker Desktop on macOS puts it before the path
    if [[ -z $folder || $folder -ef $PWD ]]; then
        return
    fi
    echo "WARNING: this stops the $TITLE of another folder, $folder" >&2
    echo "It does not start again by itself, also not with the computer.  To go back to it:" >&2
    echo "    cd $(printf %q "$folder") && ./$CONTAINER.sh start" >&2
}

remove_container () {
    warn_other_folder
    echo "Stopping $TITLE... (if it's running)"
    docker update --restart=no $CONTAINER > /dev/null 2>&1
    docker stop $CONTAINER 2> /dev/null
    docker rm $CONTAINER 2> /dev/null
}

# While Prism or Lente replaces itself with another version, only stop is allowed
check_no_update () {
    if [[ -n $(docker ps -aq --filter "name=^${CONTAINER}_update$") ]]; then
        echo "An update of $TITLE is in progress, nothing was changed.  It takes a few minutes." >&2
        fail "To cancel it: ./$CONTAINER.sh stop"
    fi
}

# Each has its own settings.json, users and scripts in its public folder.  Prism also replaces
# all of public/prism, which can be the scripts repo of Lente.
check_own_folder () {
    if [[ ! -e $OTHER_OPTIONS_FILE ]]; then
        return
    fi
    echo "$OTHER_TITLE uses this folder, $TITLE needs its own one.  Nothing was changed." >&2
    echo "See 'Prism and Lente on One Computer' in the Deployment docs." >&2
    fail "If $OTHER_TITLE is not used here any more, delete $OTHER_OPTIONS_FILE"
}

# Without settings the container stops right after its start, so nothing is changed before.
# settings_help says how to make them.
check_settings () {
    if [[ ! -e $SETTINGS_FILE ]]; then
        echo "There is no $SETTINGS_FILE in $PWD, nothing was changed." >&2
        settings_help >&2
        exit 1
    fi
    # only a warning, tests run without a valid site_key
    if grep -Eq "^[^/]*\"site_key\"[^/]*\"$SITE_KEY_DEMO\"" "$SETTINGS_FILE"; then
        echo "WARNING: site_key in $SETTINGS_FILE is the demo placeholder.  Scripts sync, travellers" >&2
        echo "and image updates from Lente don't work with it.  Set the one of your Lente.  For the" >&2
        echo "first computer make one with:" >&2
        echo "    python3 -c 'import secrets; print(secrets.token_urlsafe(24))'" >&2
    fi
}

# Cancels an update too.  Until it is finished, start starts the version from before
stop () {
    docker rm -f "${CONTAINER}_update" > /dev/null 2>&1
    remove_container
}

start () {
    check_own_folder
    load_options
    check_no_update
    check_settings
    check_start_options
    show_options
    # before the stop, so that a wrong image leaves the running container alone
    if ! docker image inspect "$opt_image" > /dev/null 2>&1 && ! get_image; then
        fail "The image was not downloaded, nothing was changed"
    fi
    remove_container
    run_container || fail "$TITLE did not start, the options were not saved"
    save_options
}

update () {
    local running
    check_own_folder
    load_options
    check_no_update
    running=$(docker inspect --type=container -f '{{.State.Running}}' $CONTAINER 2> /dev/null)
    if [[ $running == "true" ]]; then
        check_settings  # else it would not start again
        check_start_options
    fi
    show_options
    if ! get_image; then
        fail "The image was not downloaded, nothing was changed"
    fi
    remove_container
    if [[ $running == "true" ]]; then
        run_container || fail "$TITLE did not start, the options were not saved"
    else
        echo "$TITLE was not running, start it with: ./$CONTAINER.sh start"
    fi
    save_options
}

# need_value "$@": the flag $1 must have a value after it
need_value () {
    if [[ $# -lt 2 ]]; then
        fail "$1 requires an argument"
    fi
}

# image_of_lente <IP address of Lente> <lente|hub> <tag, or empty for the version that it offers>
# Checks the offer of Lente with the site_key of settings.json, and tags the image as the default
# image with the tag.  Only needs the Python 3 of Ubuntu 24.04.
# Docker only pulls from Lente through 127.0.0.1, so this passes the connections on.
image_of_lente () {
    if ! command -v python3 > /dev/null; then
        echo "python3 is needed to get the image, install it first" >&2
        return 1
    fi
    python3 -I - "$TITLE" "$1" "$LENTE_PORT" "$default_image" "$2" "$3" << 'PYTHON'
import asyncio
import hashlib
import hmac
import http.client
import json
import re
import secrets
import shutil
import sqlite3
import ssl
import subprocess
import sys
import time
from contextlib import closing

PRODUCT, SERVER, PORT, IMAGE, SOURCE, TAG = *sys.argv[1:3], int(sys.argv[3]), *sys.argv[4:]
SOURCE_HUB = "hub"
LOCALHOST = "127.0.0.1"
SETTINGS_FILE, CERT_FILE = "settings.json", "cert.pem"
STATION_SETTINGS_FILE = "station_settings.json"  # of a Prism, saved from Lente
LENTE_DB_FILE = "stations.sqlite"  # has the settings of a Lente
PRISM, DISK_SETTING = "Prism", "health_checks.disk_space"
CRITICAL_FREE = "5%"  # if it is not in the settings, as in Prism and Lente
TIMEOUT_S = 15
MAX_OFFER_BYTES = 64 * 1024
MAX_WAIT_S = 60
BLOCK_SIZE = 64 * 1024
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")

# the same as in site_key.py of Lente and Prism
KDF_SALT = b"sistemi-prism-lente-site-key"
KEY_LEN = 32
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}
PURPOSE_DEPLOYMENT = b"deployment"
SITE_KEY_DEMO = "demo-site-key-change-me"
SITE_KEY_MIN_LEN = 16
MAKE_SITE_KEY = "python3 -c 'import secrets; print(secrets.token_urlsafe(24))'"

# bytes on the disk for each byte of the download: Docker can keep it packed and unpacked
DISK_FACTOR = 3.5
UNITS = {"MB": 2 ** 20, "GB": 2 ** 30}


class Problem(Exception):
    pass


def say(text):
    print(text, flush=True)


def load_settings():
    """ settings.json can have comments, and a comma after the last item """
    string = r'("(?:\\.|[^"\\])*")'
    try:
        with open(SETTINGS_FILE) as f:
            text = f.read()
        text = re.sub(string + r"|//[^\n]*|/\*.*?\*/", lambda m: m[1] or "", text, flags=re.S)
        text = re.sub(string + r"|,(?=\s*[}\]])", lambda m: m[1] or "", text)
        settings = json.loads(text)
    except (OSError, ValueError) as e:
        raise Problem(f"{SETTINGS_FILE} can't be read: {e}")
    if not isinstance(settings, dict):
        raise Problem(f"{SETTINGS_FILE} is not valid")
    return settings


def deployment_key(settings):
    site_key = settings.get("site_key")
    if not isinstance(site_key, str) or len(site_key) < SITE_KEY_MIN_LEN:
        raise Problem(f"site_key in {SETTINGS_FILE} is missing or too short")
    if site_key == SITE_KEY_DEMO:
        raise Problem(f"site_key in {SETTINGS_FILE} is the demo placeholder, set the one of your "
                      f"Lente.  For the first computer make one with: {MAKE_SITE_KEY}")
    if not hasattr(hashlib, "scrypt"):
        raise Problem("this Python has no scrypt, install another Python 3")
    master = hashlib.scrypt(site_key.encode(), salt=KDF_SALT, dklen=KEY_LEN, **SCRYPT)
    # HKDF
    key = hmac.new(KDF_SALT, master, hashlib.sha256).digest()
    return hmac.new(key, PURPOSE_DEPLOYMENT + b"\x01", hashlib.sha256).digest()


# --- the connection to Lente ---

def cert_hash(settings):
    """ :return: of the certificate that Lente must have, None without HTTPS """
    if not settings.get("use_https"):
        return None
    try:
        with open(CERT_FILE) as f:
            return hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).digest()
    except (OSError, ValueError) as e:
        raise Problem(f"use_https is on, but {CERT_FILE} can't be read: {e}")


def tls_context():
    """ Lente has a certificate of its own, its hash is checked instead of its chain """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def check_cert(tls, expected):
    if hashlib.sha256(tls.getpeercert(True)).digest() != expected:
        raise Problem(f"the certificate of Lente is not the one in {CERT_FILE}")


def get(path, expected_cert):
    """ :return: (status code, Retry-After or None, dict) """
    if expected_cert:
        c = http.client.HTTPSConnection(SERVER, PORT, timeout=TIMEOUT_S, context=tls_context())
    else:
        c = http.client.HTTPConnection(SERVER, PORT, timeout=TIMEOUT_S)
    try:
        c.connect()
        if expected_cert:
            check_cert(c.sock, expected_cert)
        c.request("GET", path)
        r = c.getresponse()
        data = r.read(MAX_OFFER_BYTES)
    except (OSError, http.client.HTTPException) as e:
        raise Problem(f"Lente at {SERVER} can't be reached: {e or type(e).__name__}")
    finally:
        c.close()
    try:
        reply = json.loads(data)
    except ValueError:
        reply = None
    return r.status, r.getheader("Retry-After"), reply if isinstance(reply, dict) else {}


def get_offer(key, expected_cert):
    """ Waits while Lente gets the image itself.  With TAG it is for that version

    :return: the offer, after its MAC is checked
    """
    waiting = False
    while True:
        nonce = secrets.token_hex(16)
        status, retry_after, reply = get(
            f"/imageOffer?product={PRODUCT}&nonce={nonce}&version={TAG}", expected_cert)
        if status == 200:
            break
        problem = reply.get("problem", f"status code {status}")
        if not retry_after or not retry_after.isdecimal():
            raise Problem(f"Lente has no image: {problem}" + (
                ".  --hub gets it from Docker Hub" if TAG and status == 404 else ""))
        if not waiting:
            say(f"{problem}, waiting...")
            waiting = True
        time.sleep(min(int(retry_after), MAX_WAIT_S))

    text, mac = reply.get("offer"), reply.get("mac")
    if not isinstance(text, str) or not isinstance(mac, str) or not hmac.compare_digest(
            hmac.new(key, text.encode(), hashlib.sha256).hexdigest().encode(), mac.encode()):
        raise Problem("the offer of Lente is refused, check that site_key is the same as on Lente")
    offer = json.loads(text)
    if (offer["nonce"], offer["product"], offer["repository"]) != (nonce, PRODUCT, IMAGE) \
            or TAG and offer["version"] != TAG.removeprefix("v") \
            or not DIGEST.fullmatch(offer["digest"]):
        raise Problem("the offer of Lente is refused, it is not for this request")
    return offer


# --- the download ---

def docker(*args):
    """ :return: output, None if the command failed """
    r = subprocess.run(["docker", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def saved_disk_check():
    """ :return: the disk_space check that was set in Lente, None if there is none """
    try:
        if PRODUCT == PRISM:
            with open(STATION_SETTINGS_FILE) as f:
                check = json.load(f)["settings"][DISK_SETTING]
        else:
            with closing(sqlite3.connect(f"file:{LENTE_DB_FILE}?mode=ro", uri=True)) as db:
                row = db.execute("SELECT value FROM setting_value WHERE scope = 'lente' "
                                 "AND name = ?", (DISK_SETTING,)).fetchone()
            check = json.loads(row[0])
        rule = {"free": check["critical"] or "", "level": "Critical"}
        return {"enable": check["enable"], "rules": [rule]}
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        return None


def critical_free(settings, total):
    """ :return: bytes that must stay free, from the Critical rules of the disk_space check """
    limits = [0]
    default = {"rules": [{"free": CRITICAL_FREE, "level": "Critical"}]}
    try:
        # only a Prism can have it in settings.json
        in_file = (settings.get("health_checks") or {}) if PRODUCT == PRISM else {}
        check = saved_disk_check() or in_file.get("disk_space", default)
        for rule in check["rules"] if check.get("enable", True) else []:
            m = re.fullmatch(r"([\d.]+)\s*(%|MB|GB)", rule.get("free", ""), re.I)
            if m and rule.get("level", "").upper() == "CRITICAL" and rule.get("enable", True):
                unit = total / 100 if m[2] == "%" else UNITS[m[2].upper()]
                limits.append(float(m[1]) * unit)
    except (KeyError, TypeError, AttributeError, ValueError):
        pass  # Prism and Lente show what is wrong with the rules
    return max(limits)


def check_disk(settings, size):
    folder = docker("info", "--format", "{{.DockerRootDir}}")
    try:
        disk = shutil.disk_usage(folder or "/")
    except OSError:
        disk = shutil.disk_usage("/")
    needed = size * DISK_FACTOR + critical_free(settings, disk.total)
    if disk.free < needed:
        raise Problem(f"not enough free disk space, {disk.free // 10 ** 6} MB of "
                      f"{int(needed) // 10 ** 6} MB")


async def pump(reader, writer):
    try:
        while True:
            data = await reader.read(BLOCK_SIZE)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except OSError:
        pass
    finally:
        writer.close()


async def pull(name):
    """ :return: True if docker pull succeeded """
    p = await asyncio.create_subprocess_exec("docker", "pull", name, stdin=subprocess.DEVNULL)
    return await p.wait() == 0


async def pull_from_lente(digest, expected_cert):
    """ :return: name of the image, None if docker pull failed """
    async def forward(reader, writer):
        try:
            up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(
                SERVER, PORT, ssl=tls_context() if expected_cert else None), TIMEOUT_S)
            if expected_cert:
                check_cert(up_writer.get_extra_info("ssl_object"), expected_cert)
        except (OSError, asyncio.TimeoutError, Problem) as e:
            say(f"Lente can't be reached: {e or type(e).__name__}")
            writer.close()
            return
        await asyncio.gather(pump(reader, up_writer), pump(up_reader, writer))

    server = await asyncio.start_server(forward, LOCALHOST, 0)
    port = server.sockets[0].getsockname()[1]
    name = f"{LOCALHOST}:{port}/{IMAGE}@{digest}"
    ok = await pull(name)
    server.close()
    return name if ok else None


def main():
    settings = load_settings()
    expected_cert = cert_hash(settings)
    offer = get_offer(deployment_key(settings), expected_cert)
    digest = offer["digest"]
    say(f"Lente offers {PRODUCT} {offer['version']}, {offer['size'] // 10 ** 6} MB")
    check_disk(settings, offer["size"])
    if SOURCE == SOURCE_HUB:
        name = f"{IMAGE}@{digest}"
        ok = asyncio.run(pull(name))
    else:
        name = asyncio.run(pull_from_lente(digest, expected_cert))
        ok = name is not None
    if not ok or docker("tag", name, f"{IMAGE}:{TAG}" if TAG else IMAGE) is None:
        raise Problem("the download failed" if SOURCE == SOURCE_HUB else
                      "the download failed, --hub gets the image from Docker Hub instead")
    if SOURCE != SOURCE_HUB:
        docker("rmi", name)  # only this name, the port is another one each time


try:
    main()
except Problem as e:
    sys.exit(f"ERROR: {e}")
except KeyboardInterrupt:
    sys.exit(1)
PYTHON
}

# Sets image_tag for a version of the default image.  Fails for any other image
set_image_tag () {
    image_tag=""
    if [[ $opt_image =~ ^"$default_image":([A-Za-z0-9._-]+)$ ]]; then
        image_tag=${BASH_REMATCH[1]}
    fi
    [[ -n $image_tag || $opt_image == "$default_image" ]]
}

# --- end of common ---

# Gets opt_image.  A station with a Lente gets it from Lente, the version that Lente offers or the
# one of the tag.  Any other image is pulled as it is given.
get_image () {
    local image_tag
    if ! set_image_tag || [[ $opt_server == "none" || ( -n $image_tag && $image_source == "hub" ) ]]
    then
        docker pull "$opt_image"
    elif [[ -z $opt_server ]]; then
        echo "Lente IP address is required flag (--server), it is not saved yet" >&2
        return 1
    else
        image_of_lente "$opt_server" "$image_source" "$image_tag"
    fi
}

settings_help () {
    if [[ $opt_server != "none" ]]; then
        echo "- With a Lente: install this Prism with install.sh, see $INSTALL_GUIDE"
    fi
    if [[ -z $opt_server || $opt_server == "none" ]]; then
        echo "- Without a Lente: ./prism.sh admin <login name>, it makes the file and your account"
    fi
}

check_start_options () {
    if [[ -z $opt_server ]]; then
        fail "Lente IP address is required flag (--server), it is not saved yet"
    fi
    if [[ $opt_server == "none" && -e $STATION_SETTINGS_FILE ]]; then
        echo "Prism uses the settings that its Lente had for it, in $STATION_SETTINGS_FILE."
        echo "Delete that file to use only $SETTINGS_FILE"
    fi
}

# Sets platform_args, all that depends on the operating system
set_platform_args () {
    platform_args=()
    # Docker Desktop on macOS has no access to the USB, sound and Bluetooth of the computer
    if [[ $OS == "$OS_MACOS" ]]; then
        return
    fi
    platform_args=(
        -v /dev:/dev
        -v /var/run/dbus/:/var/run/dbus/:z
        --device=/dev
        --privileged
        --device /dev/snd
        --group-add audio
    )
    # Prism updates itself with it, when an admin asks for it on Lente
    if [[ -S $DOCKER_SOCKET ]]; then
        platform_args+=(-v "$DOCKER_SOCKET:$DOCKER_SOCKET")
    fi
    # with --restart=always the address can be another one after a boot
    if [[ $opt_restart == "no" ]]; then
        platform_args+=(-e "HOSTIP=$(ip route get 1 | sed -n 's/^.*src \([0-9.]*\) .*$/\1/p')")
    fi
}

run_container () {
    # docker run --rm and --restart are exclusive of each other
    local restart_args=(--rm)
    if [[ $opt_restart == "always" ]]; then
        restart_args=(--restart=always)
    fi
    # without LENTEIP Prism runs stand-alone
    local lente_args=()
    if [[ $opt_server != "none" ]]; then
        lente_args=(-e "LENTEIP=${opt_server}")
    fi
    set_platform_args
    docker run -d \
        --network=host \
        --hostname="${opt_hostname}" \
        "${restart_args[@]}" \
        "${lente_args[@]}" \
        "${platform_args[@]}" \
        -v "$(pwd)":/app/public \
        --name $CONTAINER \
        --stop-timeout=${STOP_TIMEOUT_SEC} \
        "${opt_image}"
}

enroll () {
    check_own_folder
    load_options
    check_no_update
    if [[ $opt_server == "none" ]]; then
        fail "enroll needs the IP address of Lente (--server)"
    fi
    check_settings
    check_start_options
    show_options
    if [[ -n $pull_image ]] || ! docker image inspect "$opt_image" > /dev/null 2>&1; then
        get_image || fail "The image was not downloaded, nothing was changed"
    fi
    local tty_args=()
    if [[ -t 0 ]]; then
        tty_args=(-t)
    fi
    # a running Prism is not stopped, it uses the new credential
    docker run --rm -i "${tty_args[@]}" \
        --network=host \
        --hostname="${opt_hostname}" \
        -e "LENTEIP=${opt_server}" \
        -v "$(pwd)":/app/public \
        "${opt_image}" python prism_run.pyc --enroll || exit $?
    save_options
}

has_settings () {
    [[ -e $SETTINGS_FILE || -L $SETTINGS_FILE ]]
}

# The settings of a Prism without Lente, the same as the first Prism Defaults of Lente.  Written here
# and not in the container, so that they belong to the user.  A file that is there is never replaced.
make_settings () {
    local new="$SETTINGS_FILE.new" site_key
    site_key=$(head -c $SITE_KEY_BYTES /dev/urandom | base64 | tr '+/' '-_')
    [[ ${#site_key} -ge $SITE_KEY_BYTES ]] || return 1
    rm -f "$new"
    if ! (umask 077; cat > "$new") << JSON
{
  "site_key": "$site_key",
  "auto_sync_scripts": true,
  "send_logs_on_startup": true,
  "health_checks": {
    "disk_space": {
      "enable": true,
      "rules": [
        {"free": "5%", "level": "Critical"},
        {"free": "10%", "level": "Error"},
        {"free": "20%", "level": "Warn"}
      ]
    }
  }
}
JSON
    then
        rm -f "$new"
        return 1
    fi
    mv -n "$new" "$SETTINGS_FILE"
    if [[ -e $new ]]; then
        rm -f "$new"
        return 1
    fi
}

# Adds the first admin account, or sets a new password with --reset.  A running Prism goes on.
admin () {
    local tty_args=() reset_args=() needs_settings="" result server_arg="" name source
    if [[ -z $admin_login ]]; then
        fail "Usage: ./prism.sh admin [--reset] <login name>"
    fi
    check_own_folder
    load_options
    check_no_update
    if ! has_settings; then
        needs_settings=yes
        if [[ -n $opt_server && $opt_server != "none" ]]; then
            echo "There is no $SETTINGS_FILE, and it needs the site_key of Lente.  Nothing was" >&2
            fail "changed.  Run install.sh, see the Installation Guide"
        fi
        [[ -w . ]] || fail "$PWD can't be written, nothing was changed"
    fi
    if [[ -z $opt_server ]]; then
        opt_server=none  # not given, so it is not saved.  The image comes from Docker Hub
        server_arg="--server=none "
    fi
    if ! docker image inspect "$opt_image" > /dev/null 2>&1; then
        get_image || fail "The image was not downloaded, nothing was changed"
    fi

    [[ -z $reset ]] || reset_args=(--reset)
    [[ ! -t 0 ]] || tty_args=(-t)
    docker run --rm -i "${tty_args[@]}" \
        -v "$(pwd)":/app/public \
        --entrypoint sh \
        "${opt_image}" -c '[ -f "$1" ] || exit "$2"; shift 2; exec python -m "$@"' sh \
        "${ADD_ADMIN//.//}.pyc" $EXIT_OLD_IMAGE $ADD_ADMIN "${reset_args[@]}" "$admin_login"
    result=$?
    if [[ $result == "$EXIT_OLD_IMAGE" ]]; then
        echo "The image $opt_image is too old for 'admin', nothing was changed." >&2
        if [[ $opt_image != "$default_image" ]]; then
            server_arg="${server_arg}--image=latest "
        fi
        fail "Update it with: ./prism.sh ${server_arg}update"
    elif [[ $result != 0 ]]; then
        fail "Nothing was changed"
    fi

    if [[ -n $needs_settings ]]; then
        make_settings || fail "The account is saved, but $SETTINGS_FILE could not be written"
        echo "Made $SETTINGS_FILE, with a new site_key"
        echo "If this Prism gets a Lente later, use install.sh.  To use this folder with a Lente,"
        echo "replace the site_key in $SETTINGS_FILE with the one of Lente."
    fi
    # only if there is a flag, else the file would be empty
    for name in $OPTION_NAMES; do
        source="source_$name"
        if [[ ${!source} == "given" ]]; then
            save_options
            break
        fi
    done
    if [[ $opt_server != "none" ]]; then
        echo "This Prism has a Lente, which sends it the accounts with 'Sync Users' by itself."
    elif [[ $(docker inspect --type=container -f '{{.State.Running}}' $CONTAINER \
            2> /dev/null) != "true" ]]; then
        echo "Start Prism with: ./prism.sh ${server_arg}start"
    fi
}

# the command runs after all the flags are read
command=""
admin_login=""
reset=""
pull_image=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -r) need_value "$@"; give_option restart "$2"; shift 2;;
    -h) need_value "$@"; give_option hostname "$2"; shift 2;;
    -s) need_value "$@"; give_option server "$2"; shift 2;;
    -i) need_value "$@"; give_option image "$2"; shift 2;;

    --hub) image_source=hub; shift 1;;
    --pull) pull_image=yes; shift 1;;
    --reset) reset=yes; shift 1;;
    --restart=*) give_option restart "${1#*=}"; shift 1;;
    --hostname=*) give_option hostname "${1#*=}"; shift 1;;
    --server=*) give_option server "${1#*=}"; shift 1;;
    --image=*) give_option image "${1#*=}"; shift 1;;
    --restart|--hostname|--server|--image) fail "$1 requires an argument";;

    -*) fail "unknown option: $1";;
    *)
      if [[ $command == "admin" && -z $admin_login ]]; then
        admin_login="$1"; shift 1
        continue
      fi
      if [[ -n $command ]]; then
        fail "only one command is allowed: $command, $1"
      fi
      command="$1"; shift 1;;
  esac
done

if [[ -n $pull_image && $command != "enroll" ]]; then
    fail "--pull is only for enroll"
fi
if [[ -n $reset && $command != "admin" ]]; then
    fail "--reset is only for admin"
fi

case "$command" in
  start) start;;
  enroll) enroll;;
  update) update;;
  admin) admin;;
  stop) stop;;
  *)
    echo Unknown Command
    usage
    exit 1
    ;;
esac
exit 0
