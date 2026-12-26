#!/usr/bin/env bash

TITLE=Lente
CONTAINER=lente
# in the public folder, "name=value" lines
OPTIONS_FILE=.lente_options
OPTION_NAMES="restart image"
default_restart=no
default_image=sistemicorp/lente

usage () {
  echo "Usage: lente.sh [flags] <command>"
  echo ""
  echo "Run it from the public folder.  --restart and --image are saved in $OPTIONS_FILE when the"
  echo "command succeeds, and are used when they are not given.  A flag that is given replaces the"
  echo "saved one."
  echo ""
  echo "command:"
  echo "  start                     Start Sistemi Lente, and show the options it uses"
  echo ""
  echo "  update                    Update the docker image, requires internet connection."
  echo "                            Lente is started again if it was running."
  echo ""
  echo "  stop                      Stop Lente, and cancel an update that is in progress"
  echo ""
  echo "flags (start, update):"
  echo "    --restart=, -r   <always|no> (default no) 'always' will start Sistemi Lente EVERY time the"
  echo "                     computer is booted, which is typically used on a node that"
  echo "                     is in actual deployment."
  echo "                     To disable restart, use '--restart=no start'"
  echo "    --image=, -i     Docker image to use (default $default_image, which is :latest)."
  echo "                     A tag holds this computer at that version, for example"
  echo "                     '-i $default_image:v0.8.21 update'"
  echo "                     '-i latest update' goes back to the latest version."
  echo "    -v               Start Lente with verbose logging, this is not saved"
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

remove_container () {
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

# Cancels an update too.  Until it is finished, start starts the version from before
stop () {
    docker rm -f "${CONTAINER}_update" > /dev/null 2>&1
    remove_container
}

start () {
    load_options
    check_no_update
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
    load_options
    check_no_update
    running=$(docker inspect --type=container -f '{{.State.Running}}' $CONTAINER 2> /dev/null)
    if [[ $running == "true" ]]; then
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

# --- end of common ---

verbose_args=()

get_image () {
    docker pull "$opt_image"
}

# Lente has no required options
check_start_options () {
    :
}

# Sets socket_args.  A downstream Lente updates itself with the Docker socket, when an admin asks
# for it on the root Lente.  The root Lente does not, so it doesn't get it.
set_socket_args () {
    socket_args=()
    if [[ $OS != "$OS_MACOS" && -S $DOCKER_SOCKET ]] \
            && grep -sv '^[[:space:]]*//' settings.json \
            | grep -Eq '"root_authority"[[:space:]]*:[[:space:]]*false'; then
        socket_args=(-v "$DOCKER_SOCKET:$DOCKER_SOCKET")
    fi
}

run_container () {
    # docker run --rm and --restart are exclusive of each other
    local restart_args=(--rm)
    if [[ $opt_restart == "always" ]]; then
        restart_args=(--restart=always)
    fi
    set_socket_args
    docker run -d \
        --network=host \
        --hostname="${HOSTNAME}" \
        "${restart_args[@]}" \
        "${socket_args[@]}" \
        -v "$(pwd)":/app/public \
        --name $CONTAINER \
        "${opt_image}" \
        "${verbose_args[@]}"
}

# the command runs after all the flags are read
command=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -r) need_value "$@"; give_option restart "$2"; shift 2;;
    -i) need_value "$@"; give_option image "$2"; shift 2;;
    -v) verbose_args=(--verbose); shift 1;;

    --restart=*) give_option restart "${1#*=}"; shift 1;;
    --image=*) give_option image "${1#*=}"; shift 1;;
    --restart|--image) fail "$1 requires an argument";;

    -*) fail "unknown option: $1";;
    *)
      if [[ -n $command ]]; then
        fail "only one command is allowed: $command, $1"
      fi
      command="$1"; shift 1;;
  esac
done

case "$command" in
  start) start;;
  update) update;;
  stop) stop;;
  *)
    echo Unknown Command
    usage
    exit 1
    ;;
esac
exit 0
