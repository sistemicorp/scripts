#!/usr/bin/env python
"""
Sistemi Corporation, copyright, all rights reserved, 2026

Checks the proxy setup and writes the files nginx and Postgres read from .env.
proxy.sh runs it in the Lente image, which has jstyleson for settings.json.

    python proxy_config.py settings   # make settings.json, for a new Lente
    python proxy_config.py check      # print problems, exit 1 if any
    python proxy_config.py generate   # check, then write generated/
"""
import ipaddress
import json
import os
import re
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(HERE, ".env")
SETTINGS_FILE = os.path.join(HERE, os.pardir, "settings.json")
GENERATED_DIR = os.path.join(HERE, "generated")
NGINX_DIR = os.path.join(GENERATED_DIR, "nginx")
CORS_CONF = os.path.join(NGINX_DIR, "cors_origins.conf")
CDN_CONF = os.path.join(NGINX_DIR, "cdn.conf")
POSTGRES_PW_FILE = os.path.join(GENERATED_DIR, "postgres_password")
SECRET_FILE_MODE = 0o600

ENV_DOMAIN = "LENTE_DOMAIN"
ENV_ORIGINS = "CORS_ORIGINS"
ENV_CDN_RANGES = "CDN_RANGES"
ENV_CDN_HEADER = "CDN_IP_HEADER"
DEFAULT_CDN_HEADER = "X-Forwarded-For"

POSTGRES_HOST = "postgres"  # the compose service name
PG_KEY = "postgres"
PG_DB = "resultbasekeysv1"
PG_USER = "postgres"
SECRET_BYTES = 24

# the same as in site_key.py of Lente and Prism
SITE_KEY_DEMO = "demo-site-key-change-me"
SITE_KEY_MIN_LEN = 16
MAKE_SITE_KEY = "python3 -c 'import secrets; print(secrets.token_urlsafe(24))'"

# of a new Lente, the same as NEW_SETTINGS of install.sh
NEW_SETTINGS = {
    "auto_sync_scripts": True,
    "send_logs_on_startup": True,
    "health_checks": {"disk_space": {"enable": True, "rules": [
        {"free": "5%", "level": "Critical"},
        {"free": "10%", "level": "Error"},
        {"free": "20%", "level": "Warn"}]}}}

# Origin patterns, as feature 004: scheme://host[:port] with * ? [] wildcards
ORIGIN_RE = re.compile(r"^(https?)://([^:/]+)(?::([^/]+))?$")
WILDCARDS = "*?]"
MIN_LITERAL_DOTS = 2  # "*.example.com" ok, "*.com" not
# characters a pattern may have; anything else could break the nginx config
HOST_PATTERN_RE = re.compile(r"^[a-z0-9.*?\[\]!-]+$")
PORT_PATTERN_RE = re.compile(r"^[0-9*?\[\]!-]+$")
BRACKET_RE = re.compile(r"\[!?[a-z0-9-]+\]")
HOST_CHAR = "[a-z0-9.-]"
PORT_CHAR = "[0-9]"
DOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
HEADER_RE = re.compile(r"^[A-Za-z0-9-]+$")


def read_env(path=ENV_FILE):
    """ KEY=VALUE lines of .env, quotes stripped, # comments ignored """
    env = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            env[key.strip()] = value
    return env


def pattern_problem(pattern):
    """ None if usable, else why not """
    m = ORIGIN_RE.match(pattern.lower())
    if not m:
        return "not scheme://host[:port]"
    host, port = m.group(2), m.group(3)
    if not HOST_PATTERN_RE.match(host) or (port is not None and not PORT_PATTERN_RE.match(port)):
        return "has characters not allowed in a host or port"
    if any(c in BRACKET_RE.sub("", part) for part in (host, port or "") for c in "[]"):
        return "has a [ without its ], or an empty []"
    last = max(host.rfind(c) for c in WILDCARDS)
    if last >= 0:
        literal = host[last + 1:]
        if not (literal.startswith(".") and literal.count(".") >= MIN_LITERAL_DOTS):
            return "a wildcard would match other people's domains"
    try:
        re.compile(origin_regex(pattern))
    except re.error:
        return "has a [] range that is not valid"
    return None


def _glob_to_regex(glob, char):
    """ * ? [a-z] [!0] to a regex where a wildcard matches only char """
    out, i = [], 0
    while i < len(glob):
        c = glob[i]
        if c == "*":
            out.append(char + "*")
        elif c == "?":
            out.append(char)
        elif c == "[":
            end = glob.find("]", i + 1)
            body = glob[i + 1:end]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = end
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


def origin_regex(pattern):
    """ Anchored, case insensitive match of a usable pattern, for an nginx map """
    scheme, host, port = ORIGIN_RE.match(pattern.lower()).groups()
    regex = scheme + "://" + _glob_to_regex(host, HOST_CHAR)
    if port is not None:
        regex += ":" + _glob_to_regex(port, PORT_CHAR)
    return "^" + regex + "$"


def env_problems(env):
    problems = []
    domain = env.get(ENV_DOMAIN, "").lower()
    if not DOMAIN_RE.match(domain):
        problems.append(f"{ENV_DOMAIN} {domain!r} is not a domain name")
    origins = env.get(ENV_ORIGINS, "").split()
    if not origins:
        problems.append(f"{ENV_ORIGINS} is empty, no browser station could reach Lente")
    for origin in origins:
        problem = pattern_problem(origin)
        if problem:
            problems.append(f"{ENV_ORIGINS} {origin!r}: {problem}")
    for cdn in env.get(ENV_CDN_RANGES, "").split():
        try:
            ipaddress.ip_network(cdn, strict=False)
        except ValueError:
            problems.append(f"{ENV_CDN_RANGES} {cdn!r} is not an IP address or network")
    if not HEADER_RE.match(env.get(ENV_CDN_HEADER, DEFAULT_CDN_HEADER)):
        problems.append(f"{ENV_CDN_HEADER} is not a header name")
    return problems


def settings_problems(settings):
    """ settings.json values a Lente behind the proxy needs """
    problems = []
    if not settings.get("use_https"):
        problems.append("settings.json: set use_https to true, the proxy reaches Lente over HTTPS")
    site_key = settings.get("site_key")
    if not isinstance(site_key, str) or len(site_key) < SITE_KEY_MIN_LEN:
        problems.append("settings.json: site_key is missing or too short, make one with: "
                        + MAKE_SITE_KEY)
    elif site_key == SITE_KEY_DEMO:
        problems.append("settings.json: site_key is the demo placeholder, make a real one with: "
                        + MAKE_SITE_KEY)
    pg = settings.get(PG_KEY, {}).get(PG_DB, {})
    if pg.get("ip") != POSTGRES_HOST:
        problems.append(f"settings.json: set {PG_KEY}.{PG_DB}.ip to \"{POSTGRES_HOST}\"")
    if not pg.get("pw"):
        problems.append(f"settings.json: set {PG_KEY}.{PG_DB}.pw, the Postgres password")
    return problems


def read_settings(path=SETTINGS_FILE):
    import jstyleson  # in the Lente image
    with open(path) as f:
        settings = jstyleson.load(f)
    if not isinstance(settings, dict):
        raise ValueError("it must be a JSON object")
    return settings


def make_settings(path=SETTINGS_FILE):
    """ The settings of a new root Lente behind the proxy.  A file that is there is not replaced """
    settings = {
        "site_key": secrets.token_urlsafe(SECRET_BYTES),
        "use_https": True,
        "root_authority": True,
        "result_server_url": None,
        **NEW_SETTINGS,
        PG_KEY: {PG_DB: {"user": PG_USER, "ip": POSTGRES_HOST,
                         "pw": secrets.token_urlsafe(SECRET_BYTES)}}}
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, SECRET_FILE_MODE), "w") as f:
        f.write(json.dumps(settings, indent=2) + "\n")


def cors_conf(origins):
    lines = ["# made by proxy.sh from CORS_ORIGINS in .env, do not edit",
             "map $http_origin $cors_origin {",
             "    default \"\";"]
    lines += [f"    \"~*{origin_regex(o)}\" $http_origin;" for o in origins]
    lines.append("}")
    return "\n".join(lines) + "\n"


def cdn_conf(ranges, header):
    """ Without ranges there is no CDN: every address is let in, and is the client """
    lines = ["# made by proxy.sh from CDN_RANGES in .env, do not edit"]
    if ranges:
        lines += [f"set_real_ip_from {r};" for r in ranges]
        lines += [f"real_ip_header {header};", "real_ip_recursive on;"]
    lines += ["geo $realip_remote_addr $from_cdn {",
              f"    default {0 if ranges else 1};"]
    lines += [f"    {r} 1;" for r in ranges]
    lines.append("}")
    return "\n".join(lines) + "\n"


def _write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if mode is not None:
        os.chmod(path, mode)


def generate(env, settings):
    _write(CORS_CONF, cors_conf(env[ENV_ORIGINS].split()))
    _write(CDN_CONF, cdn_conf(env.get(ENV_CDN_RANGES, "").split(),
                              env.get(ENV_CDN_HEADER, DEFAULT_CDN_HEADER)))
    pw = settings[PG_KEY][PG_DB]["pw"]
    _write(POSTGRES_PW_FILE, pw, SECRET_FILE_MODE)


def main(argv):
    if len(argv) != 2 or argv[1] not in ("settings", "check", "generate"):
        print(__doc__)
        return 2
    if argv[1] == "settings":
        make_settings()
        print("Made settings.json, with a new site_key and database password")
        return 0
    env = read_env()
    try:
        settings = read_settings()
    except (OSError, ValueError) as e:
        print(f"PROBLEM: settings.json can't be read: {e}")
        return 1
    problems = env_problems(env) + settings_problems(settings)
    for problem in problems:
        print(f"PROBLEM: {problem}")
    if problems:
        return 1
    if argv[1] == "generate":
        generate(env, settings)
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
