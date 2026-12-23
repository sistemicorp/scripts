#!/bin/bash

usage () {
  echo "Usage: prism.sh [flags] <command>"
  echo ""
  echo "command:"
  echo "  start                     Start Prism"
  echo ""
  echo "    flags, --server=, -s    (REQUIRED) Lente IP address. Use 'none' if no Lente."
  echo "           --hostname=, -h  Specify an alternative hostname for this computer (default $(hostname))"
  echo "           --restart=, -r   <always|no> (default no) 'always' will start Lente EVERY time the"
  echo "                            computer is booted, which is typically used on a node that"
  echo "                            is in actual deployment."
  echo "                            To disable restart, use 'docker update --restart=no prism'"
  echo "                            and then reboot the node."
  echo ""
  echo "  enroll                    Enrol this station with Lente, before its first start, or when"
  echo "                            Lente refuses it.  Asks for a code from Lente.  Use the same"
  echo "                            --server, --hostname, -n and -b as for start."
  echo ""
  echo "  update                    Update the docker image, requires internet connection."
  echo "                            You will need to restart Prism with the start command."
  echo ""
  echo "  stop                      Stop Prism"
  echo ""
  echo "  global flags (start, enroll, update, stop):"
  echo "    --image=, -i   Docker image to use (default sistemicorp/prismng, which is :latest)."
  echo "                   To hold at a version, pass the same tag to every update and start,"
  echo "                   for example -i sistemicorp/prismng:<tag>"
  echo "    -n             Instance number, appended to the container name and hostname,"
  echo "                   for example -n 2 runs container prism2"
  echo "    -b             Use the docker bridge network instead of the host network"
  echo ""
}

if [[ $1 == "--help" ]] || [[ $1 == "" ]] ; then
  usage
  exit 0
fi

# set defaults here
flag_server_ip=not_specified
flag_hostname=$(hostname)
flag_restart=no
# seconds docker stop waits: an aborted test runs its teardown item first
STOP_TIMEOUT_SEC=20
flag_instno=""
flag_image="sistemicorp/prismng"
flag_network="host"

IP4=$(ip route get 1 | sed -n 's/^.*src \([0-9.]*\) .*$/\1/p')

function valid_ip() {
    local  ip=$1
    local  stat=1

    if [[ $ip =~ ^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]]; then
        OIFS=$IFS
        IFS='.'
        ip=($ip)
        IFS=$OIFS
        [[ ${ip[0]} -le 255 && ${ip[1]} -le 255 \
            && ${ip[2]} -le 255 && ${ip[3]} -le 255 ]]
        stat=$?
    fi
    return $stat
}

# sets LENTEIP, empty if there is no Lente
set_lente_ip () {
    if [[ $flag_server_ip == "not_specified" ]]; then
        echo "Lente IP address is required flag (--server)"
        exit 1
    elif [[ $flag_server_ip == "none" ]]; then
        LENTEIP=""
    elif valid_ip $flag_server_ip; then
        LENTEIP=${flag_server_ip}
    else
        echo "IP address is invalid, please check"
        exit 1
    fi
}

start () {
    # echo start Prism: $flag_restart $flag_hostname $flag_server_ip
    #
    # docker run --rm and --restart commands are exclusive of each other
    #
    set_lente_ip
    # without LENTEIP Prism runs stand-alone
    lente_env=()
    if [[ -n $LENTEIP ]]; then
        lente_env=(-e "LENTEIP=${LENTEIP}")
    fi
    if [[ ${flag_restart} != "always" ]] && [[ ${flag_restart} != "no" ]]; then
            echo "--restart= must be always or no"
            exit 1
    fi
    echo Using Lente IP = ${LENTEIP:-none}
    echo Using Prism Image = $flag_image
    docker stop prism${flag_instno} 2> /dev/null
    docker rm prism${flag_instno} 2> /dev/null
    if [[ $flag_restart == "always" ]]; then
        docker run -d \
            --network=${flag_network}\
            --hostname=${HOSTNAME}${flag_instno} \
            --restart=${flag_restart} \
            "${lente_env[@]}" \
            --hostname=${flag_hostname}${flag_instno} \
            -v $(pwd):/app/public \
            -v /dev:/dev \
            -v /var/run/dbus/:/var/run/dbus/:z \
            --device=/dev \
            --privileged \
            --device /dev/snd \
            --group-add audio \
            --name prism${flag_instno} \
            --stop-timeout=${STOP_TIMEOUT_SEC} \
            ${flag_image}
    elif [[ $flag_restart == "no" ]]; then
        docker run -d \
            --network=${flag_network}\
            --hostname=${HOSTNAME}${flag_instno} \
            "${lente_env[@]}" \
            -e HOSTIP=${IP4} \
            --hostname=${flag_hostname}${flag_instno} \
            -v $(pwd):/app/public \
            -v /dev:/dev \
            -v /var/run/dbus/:/var/run/dbus/:z \
            --device=/dev \
            --privileged \
            --device /dev/snd \
            --group-add audio \
            --name prism${flag_instno} \
            --stop-timeout=${STOP_TIMEOUT_SEC} \
            --rm \
            ${flag_image}
    fi
}

enroll () {
    set_lente_ip
    if [[ -z $LENTEIP ]]; then
        echo "enroll needs the IP address of Lente (--server)"
        exit 1
    fi
    tty_flag=""
    if [[ -t 0 ]]; then
        tty_flag="-t"
    fi
    # a running Prism is not stopped, it uses the new credential
    docker run --rm -i ${tty_flag} \
        --network=${flag_network} \
        --hostname=${flag_hostname}${flag_instno} \
        -e LENTEIP=${LENTEIP} \
        -v "$(pwd)":/app/public \
        ${flag_image} python prism_run.pyc --enroll
}

docker_pull () {
    if [[ "${flag_image}" == *":"* ]]; then
      pull_image=${flag_image}
    else
      pull_image=${flag_image}:latest
    fi
    echo docker pull ${pull_image}...
    if ! docker pull ${pull_image}; then
        echo "docker pull failed, nothing was changed" >&2
        exit 1
    fi
    echo "Stopping Prism... (if its running)"
    docker update --restart=no prism${flag_instno}
    docker stop prism${flag_instno}
    docker container rm prism${flag_instno}
    echo
    echo Now restart Prism: ./prism.sh --server=? --restart=always start
}

stop () {
    echo "Stopping Prism... (if its running)"
    docker update --restart=no prism${flag_instno}
    docker stop prism${flag_instno}
    docker container rm prism${flag_instno}
}

handle_command () {
  case $1 in
    start)
      start
      ;;

    enroll)
      enroll
      exit $?
      ;;

    update)
      docker_pull
      ;;

    stop)
      stop
      ;;

    *)
      echo Unknown Command
      usage
      exit 1
      ;;

  esac
  exit 0
}

# need_value "$@": the flag $1 must have a value after it
need_value () {
  if [[ $# -lt 2 ]]; then
    echo "$1 requires an argument" >&2
    exit 1
  fi
}

# see https://stackoverflow.com/questions/192249/how-do-i-parse-command-line-arguments-in-bash

# the command runs after all the flags are read
command=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -r) need_value "$@"; flag_restart="$2"; shift 2;;
    -h) need_value "$@"; flag_hostname="$2"; shift 2;;
    -s) need_value "$@"; flag_server_ip="$2"; shift 2;;
    -n) need_value "$@"; flag_instno="$2"; shift 2;;
    -i) need_value "$@"; flag_image="$2"; shift 2;;
    -b) flag_network="bridge"; shift 1;;

    --restart=*) flag_restart="${1#*=}"; shift 1;;
    --hostname=*) flag_hostname="${1#*=}"; shift 1;;
    --server=*) flag_server_ip="${1#*=}"; shift 1;;
    --image=*) flag_image="${1#*=}"; shift 1;;
    --restart|--hostname|--server|--image) echo "$1 requires an argument" >&2; exit 1;;

    -*) echo "unknown option: $1" >&2; exit 1;;
    *)
      if [[ -n $command ]]; then
        echo "only one command is allowed: $command, $1" >&2
        exit 1
      fi
      command="$1"; shift 1;;
  esac
done
handle_command "$command"
