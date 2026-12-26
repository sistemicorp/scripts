#!/usr/bin/env bash
# Checks from outside that a Lente behind the proxy answers only the station paths.
# Needs only bash and curl, so it can run from any computer.
set -uo pipefail

usage () {
  echo "Usage: check_exposed.sh [flags] <url> <origin>"
  echo ""
  echo "  url      Public address of Lente, e.g. https://lente.example.com"
  echo "  origin   An allowed station app origin, e.g. https://app1.example.com"
  echo ""
  echo "  --server <ip>  Also check the server at this address: Lente and Postgres ports"
  echo "                 closed, and no answer when asked by address."
  echo "  --cdn-only     With --server, also check the server does not answer the url"
  echo "                 directly, only through the CDN."
  echo "  --resolve <ip> Connect to this address for the url, e.g. 127.0.0.1 for --test."
  echo "  --insecure     Accept a self-signed certificate, for setup --test."
  echo ""
}

PING=/result/resultbasekeysv1/ping
UPLOAD=/result/resultbasekeysv1
ENROLL=/station/enroll
SCRIPTS=/serverScripts
DEPLOYMENT=/serverDeployment
IMAGES=/serverImages
OTHER_ORIGIN=https://not-allowed.invalid
TOO_LARGE=10000000000  # bytes, more than any PROXY_MAX_BODY
LIMIT_TRIES=60         # more than the proxy allows at once of any of these
TIMEOUT_S=10
NO_REPLY=000           # curl's code when nothing came back
REFUSED=7 TIMED_OUT=28  # curl's exit codes for a port that is closed or filtered
PRIVATE_PORTS="6595 5432"

# curl_opts is used as ${curl_opts[@]+...}: the bash of macOS fails on an empty list
server="" cdn_only=0 curl_opts=()
while [[ $# -gt 0 ]]; do
  case $1 in
    --server)   server=$2; shift 2 ;;
    --cdn-only) cdn_only=1; shift ;;
    --resolve)  resolve=$2; shift 2 ;;
    --insecure) curl_opts+=(--insecure); shift ;;
    -h|--help)  usage; exit 0 ;;
    *)          break ;;
  esac
done
if [[ $# -ne 2 ]]; then
  usage
  exit 2
fi
url=${1%/} origin=$2
host=${url#https://}
host=${host%%/*}
[[ -n ${resolve:-} ]] && curl_opts+=(--resolve "$host:443:$resolve")

failed=0
headers=$(mktemp)
trap 'rm -f "$headers"' EXIT

pass () { echo "PASS  $1"; }
fail () { echo "FAIL  $1: $2"; failed=1; }

# expect "name" METHOD path status cors [curl args]
#   cors: allow = sends origin, its CORS header must come back
#         deny  = sends another origin, no CORS header may come back
#         -     = not checked
expect () {
  local name=$1 method=$2 path=$3 want=$4 cors=$5 send=$origin code acao
  shift 5
  [[ $cors == deny ]] && send=$OTHER_ORIGIN
  code=$(curl -s -o /dev/null -D "$headers" -w '%{http_code}' --max-time "$TIMEOUT_S" \
      ${curl_opts[@]+"${curl_opts[@]}"} -X "$method" -H "Origin: $send" "$@" "$url$path")
  acao=$(grep -i '^access-control-allow-origin:' "$headers" | cut -d' ' -f2- | tr -d '\r')
  if [[ $code != "$want" ]]; then
    fail "$name" "got $code, want $want"
  elif [[ $cors == allow && $acao != "$origin" ]]; then
    fail "$name" "no CORS header for $origin"
  elif [[ $cors == deny && -n $acao ]]; then
    fail "$name" "CORS header for $OTHER_ORIGIN"
  else
    pass "$name"
  fi
}

PREFLIGHT=(-H "Access-Control-Request-Method: POST")

echo "Station paths answer, with CORS headers on errors too"
expect "preflight, allowed origin"   OPTIONS "$PING"   204 allow "${PREFLIGHT[@]}"
expect "preflight, other origin"     OPTIONS "$PING"   204 deny  "${PREFLIGHT[@]}"
expect "upload preflight"            OPTIONS "$UPLOAD" 204 allow "${PREFLIGHT[@]}"
expect "ping without credential"     POST "$PING"      403 allow
expect "ping, other origin"          POST "$PING"      403 deny
expect "upload without credential"   POST "$UPLOAD"    403 allow
expect "upload too large"            POST "$UPLOAD"    413 allow --http1.1 \
    -H "Content-Length: $TOO_LARGE" --data-binary x
expect "enrolment preflight"         OPTIONS "$ENROLL" 204 allow "${PREFLIGHT[@]}"
expect "enrolment without code"      POST "$ENROLL"    400 allow
expect "enrolment too large"         POST "$ENROLL"    413 allow --http1.1 \
    -H "Content-Length: $TOO_LARGE" --data-binary x
expect "scripts without credential"  GET "$SCRIPTS"    403 -
expect "deployment without credential" GET "$DEPLOYMENT" 403 -
expect "images without credential"   GET "$IMAGES"     403 -

# rate_limited "name" METHOD path: uses up the requests of this address for the next minute
rate_limited () {
  local name=$1 method=$2 path=$3 code i
  for ((i = 0; i < LIMIT_TRIES; i++)); do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT_S" \
        ${curl_opts[@]+"${curl_opts[@]}"} -X "$method" "$url$path")
    [[ $code == 429 ]] && break
  done
  [[ $code == 429 ]] && pass "$name is rate limited" \
      || fail "$name is rate limited" "got $code after $LIMIT_TRIES requests"
}
rate_limited "enrolment"       POST "$ENROLL"
rate_limited "script download" GET "$SCRIPTS"
rate_limited "image download"  GET "$IMAGES"

echo "Nothing else answers"
expect "ping by GET"                 GET "$PING"       405 -
expect "upload by GET"               GET "$UPLOAD"     405 -
expect "enrolment by GET"            GET "$ENROLL"     405 -
expect "scripts by POST"             POST "$SCRIPTS"   405 -
expect "images by POST"              POST "$IMAGES"    405 -
for path in / /docs /openapi.json "$SCRIPTS/" "$IMAGES/" /v2/ /imageOffer /install.sh /prism.sh \
    /cert.pem /key.pem /health /login /_nicegui/ \
    "$PING/" "$UPLOAD/state" "$UPLOAD/x" "$ENROLL/" /station /RESULT/resultbasekeysv1/ping; do
  expect "hidden $path"              GET "$path"       404 -
done
expect "hidden by .."                GET "$PING/../../../health" 404 - --path-as-is

server_header=$(grep -i '^server:' "$headers" | tr -d '\r')
if [[ $server_header =~ [0-9] ]]; then
  fail "server version hidden" "$server_header"
else
  pass "server version hidden"
fi

if [[ -n $server ]]; then
  echo "Server $server"
  [[ $server == *:* && $server != \[* ]] && server="[$server]"  # IPv6, as a url needs it
  for port in $PRIVATE_PORTS; do
    # the connect time stays 0 when nothing accepts the connection.  The exit code alone does
    # not tell, an open port that never replies times out too
    connect_s=$(curl -s -o /dev/null -w '%{time_connect}' --noproxy '*' \
        --max-time "$TIMEOUT_S" "http://$server:$port/")
    curl_exit=$?
    if [[ $connect_s =~ [1-9] ]]; then
      fail "port $port closed" "it is open"
    elif [[ $curl_exit == "$REFUSED" || $curl_exit == "$TIMED_OUT" ]]; then
      pass "port $port closed"
    else
      fail "port $port closed" "could not check, curl exit code $curl_exit"
    fi
  done
  for scheme in http https; do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT_S" --insecure \
        "$scheme://$server/")
    [[ $code == "$NO_REPLY" ]] && pass "no reply by address, $scheme" \
        || fail "no reply by address, $scheme" "got $code"
  done
  if [[ $cdn_only == 1 ]]; then
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT_S" --insecure \
        --resolve "$host:443:$server" -X POST "$url$PING")
    [[ $code == "$NO_REPLY" ]] && pass "only through the CDN" \
        || fail "only through the CDN" "the server answered $code directly"
  fi
fi

if [[ $failed == 0 ]]; then
  echo "All checks passed"
else
  echo "Some checks FAILED"
fi
exit $failed
