#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026

Read-only helpers behind the Prism Assistant MCP server.

Every function works on a scripts repo (a customer's fork of sistemicorp/scripts)
and returns plain text, so it can be tested without MCP.  Nothing here writes
files, and secrets (passwords, keys, license, users) are never returned.
"""
import ast
import fnmatch
import glob
import os
import re
import subprocess
import sys

import jstyleson

ASSISTANT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ENV = "PRISM_REPO"
DEFAULT_REPO = os.path.dirname(ASSISTANT_DIR)

DOCS_DIR = "docs/source"
SCRIPTS_DIR = "public/prism/scripts"
DRIVERS_DIR = "public/prism/drivers"
DRIVERS_DOC = "docs/source/prism_drivers.rst"
SETTINGS_FILE = "public/settings.json"
VERSION_FILE = "public/VERSION"
ONLINE_DOCS = "https://sistemicorp.github.io/scripts/build/html/{}.html"
SISTEMI_REMOTE_RE = r"sistemicorp/scripts(\.git)?$"
UPSTREAM_BRANCH = "master"

MAX_FILE_BYTES = 256 * 1024
DEFAULT_MAX_LINES = 400
DEFAULT_MAX_RESULTS = 10
SNIPPET_LINES = 3
GIT_TIMEOUT_S = 10
MIN_TERM_LEN = 2
GIT_REF_RE = r"^[A-Za-z0-9_][\w./-]*$"  # a branch, tag or commit, never an option or a range
NO_TAGS = "--no-tags"
MAIN_BRANCHES = ("main", "master")

# never returned by read_file, matched on the repo relative path
DENY_DIRS = (".git", ".venv", ".venv312", "venv", "log", "public/log", "public/result",
             "public/traveller", "public/postgdata", "public/tools", "public/.ssh",
             "public/prism/packages", "public/proxy/generated", "public/proxy/letsencrypt",
             "actions-runner", "docs/build", "__pycache__", ".idea", ".vscode")
DENY_NAMES = ("*settings*.json", "settings.bak", "settings.old", "*.env", "*.pem", "*.key",
              "key.bak", "key.old", "*.lic", "*.sqlite", "*.crypt", "id_*", "known_hosts",
              "postgres_password", "private_key.json", ".credentials", ".git_*", "*.pyc", "*.zip")
COPY_SUFFIX = "[!a-zA-Z]*"  # key.pem.old, settings.json~, .env_1, but not P1.keypad_0.scr

RST_UNDERLINE_RE = r"^([=\-*#^~+\"'`])\1{2,}\s*$"
MD_HEADING_RE = r"^(#{1,6})\s+(.*)$"
DOC_GLOBS = ("docs/source/*.rst", "public/prism/drivers/*/README.md",
             "public/prism/drivers/*/server/README.md", "public/prism/scripts/*/README.md",
             "public/prism/scripts/*/*/README.md", "README.md", "assistant/README.md")
CODE_EXTS = (".py", ".scr", ".sh", "._json")
CODE_DIRS = ("public/prism", "core", "hooks")
CODE_FILES = ("prism_dev.py", "prism_subs.py", "public/prism.sh", "public/lente.sh",
              "public/git_pull_watcher.sh")

API_ALIASES = {
    "test_item": "core/test_item.py",
    "record": "public/prism/ResultBaseKeysV1.py",
    "result_api": "public/prism/api.py",
    "script_lint": "public/prism/script_lint.py",
}

# settings.json checks
SECRET_KEYS = ("prism_lente_pw", "lente_lente_pw", "site_key", "manifest_pw",
               "result_encrypt_pw", "rest_api_token")
EXAMPLE_POSTGRES_PW = "qwerty"
SITE_KEY_DEMO = "demo-site-key-change-me"
SITE_KEY_MIN_LEN = 16
REST_TOKEN_KEY = "rest_api_token"
REST_TOKEN_MIN_LEN = 16
OBSOLETE_KEYS = {
    "demo": "ignored, there is no demo mode any more, remove it",
    "prism_lente_pw": "no longer used, each station enrols with Lente, remove it",
    "lente_lente_pw": "no longer used, a Lente enrols with its upstream Lente, remove it",
    "manifest_pw": "no longer used since 0.9, remove it",
    "result_encrypt_pw": "replaced by site_key in 0.9, remove it",
    "use_rpc_over_status_updates": "removed in 0.9, Lente sends actions in the ping reply",
}
HTTPS_FILES = ("cert.pem", "key.pem")
# saved by prism.sh and lente.sh in the public folder that each uses
PRISM_OPTIONS_FILE = ".prism_options"
LENTE_OPTIONS_FILE = ".lente_options"
LENTE_ONLY_KEYS = ("postgres", "root_authority", "result_server_url")
# set in Lente, a Prism with a Lente does not use them from its settings.json
KEYS_FROM_LENTE = (
    "auto_sync_scripts", "browser_credentials_timeout_h", "health_checks", "load_traveller",
    "load_user", "local_access_only", "manifest_check", "max_runners", "result_bkup_dir",
    "result_encrypt", "result_stats_max_buckets", "result_stats_time_bucket",
    "send_logs_on_startup", "session_inactive_timeout_s")
# set on the Settings page of Lente, not used from its settings.json
KEYS_OF_LENTE_PAGE = (
    "admin_login_code", "auto_git_pull", "auto_sync_scripts", "browser_credentials_timeout_h",
    "email", "health_checks", "manifest_check", "max_stations", "product_alerts",
    "result_bkup_dir", "result_up_bkup_dir", "results_bkup_encrypted", "scripts_zip_max_mb",
    "send_logs_on_startup", "session_inactive_timeout_s", "update_check", "upload_max_mb")
STATION_SETTINGS_FILE = "station_settings.json"  # a Prism saves what it gets from Lente
# {key: default}, a Prism and its Lente need the same
SAME_KEYS = {"site_key": None, "use_https": False}
LEVEL_ERROR = "ERROR"
LEVEL_WARN = "WARN"
LEVEL_INFO = "INFO"
LEVEL_OK = "OK"


class KnowledgeError(Exception):
    pass


class MissingFileError(KnowledgeError):
    pass


def repo_root():
    return os.path.abspath(os.environ.get(REPO_ENV, DEFAULT_REPO))


def _rel(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _denied(rel):
    parts = rel.lower().split("/")  # on a Mac Settings.JSON opens settings.json
    for d in DENY_DIRS:
        d_parts = d.split("/")
        for i in range(len(parts) - len(d_parts) + 1):
            if parts[i:i + len(d_parts)] == d_parts:
                return True
    return any(fnmatch.fnmatch(parts[-1], n) or fnmatch.fnmatch(parts[-1], n + COPY_SUFFIX)
               for n in DENY_NAMES)


def _is_settings_in_use(rel, root):
    """ public/settings.json can be a link to a file with any name, such as deploy/station1.json
    """
    in_use = os.path.realpath(os.path.join(root, SETTINGS_FILE))
    return os.path.realpath(os.path.join(root, rel)).lower() == in_use.lower()


def resolve(path, root=None, check_deny=True):
    """ Repo path -> absolute path, refuses paths outside the repo and secrets
    """
    root = root or repo_root()
    full = os.path.realpath(os.path.join(root, path))
    if full != root and not full.startswith(root + os.sep):
        raise KnowledgeError(f"{path}: outside the scripts repo")
    rel = _rel(full, root)
    asked = _rel(os.path.normpath(os.path.join(root, path)), root)  # a link by its own name
    if check_deny and (_denied(rel) or _denied(asked) or _is_settings_in_use(rel, root)):
        raise KnowledgeError(f"{asked}: not readable by the assistant (secret or generated file)")
    if not os.path.exists(full):
        raise MissingFileError(f"{rel}: does not exist")
    return full


def _read_text(full):
    if os.path.getsize(full) > MAX_FILE_BYTES:
        raise KnowledgeError(f"{os.path.basename(full)}: larger than {MAX_FILE_BYTES} bytes")
    try:
        with open(full, encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        raise KnowledgeError(f"{os.path.basename(full)}: not a text file")


def _glob(root, patterns):
    found = []
    for pattern in patterns:
        for full in sorted(glob.glob(os.path.join(root, pattern))):
            rel = _rel(full, root)
            if not _denied(rel) and rel not in found:
                found.append(rel)
    return found


# --- docs -----------------------------------------------------------------


def _headings(lines, is_rst):
    """ [(line_idx, level, title)], level 0 is the highest
    - rst levels are in order of first use of each underline character
    """
    out = []
    if is_rst:
        chars = []
        for i in range(1, len(lines)):
            m = re.match(RST_UNDERLINE_RE, lines[i])
            title = lines[i - 1].strip()
            if not m or not title or re.match(RST_UNDERLINE_RE, lines[i - 1]):
                continue
            if len(lines[i].rstrip()) < len(title):
                continue
            if m.group(1) not in chars:
                chars.append(m.group(1))
            out.append((i - 1, chars.index(m.group(1)), title))
    else:
        in_code = False
        for i, line in enumerate(lines):
            if line.startswith("```"):
                in_code = not in_code
            m = re.match(MD_HEADING_RE, line)
            if m and not in_code:
                out.append((i, len(m.group(1)) - 1, m.group(2).strip()))
    return out


def _sections(text, is_rst):
    """ [(title, start_line, end_line)] covering the whole text
    """
    lines = text.splitlines()
    heads = _headings(lines, is_rst)
    out = []
    first = heads[0][0] if heads else len(lines)
    if first > 0:
        out.append(("(top)", 0, first))
    for n, (idx, _, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        out.append((title, idx, end))
    return out


def _doc_title(text, is_rst):
    heads = _headings(text.splitlines(), is_rst)
    return heads[0][2] if heads else ""


def _online_url(rel):
    if rel.startswith(DOCS_DIR + "/") and rel.endswith(".rst"):
        return ONLINE_DOCS.format(os.path.basename(rel)[:-len(".rst")])
    return None


def list_docs(root=None):
    """ The documentation pages and READMEs, with their titles
    """
    root = root or repo_root()
    out = ["Documentation (path - title):"]
    for rel in _glob(root, DOC_GLOBS):
        text = _read_text(os.path.join(root, rel))
        title = _doc_title(text, rel.endswith(".rst"))
        url = _online_url(rel)
        out.append(f"- {rel} - {title}" + (f" ({url})" if url else ""))
    return "\n".join(out)


def _sistemi_remote(root):
    """ Name of the remote that points to Sistemi's scripts repo, or None
    """
    remotes, _ = _git(root, "remote", "-v")
    for line in (remotes or "").splitlines():
        name, url = line.split()[:2]
        if re.search(SISTEMI_REMOTE_RE, url):
            return name
    return None


def _read_text_at(root, path, ref):
    """ A file of another branch, tag or commit, with the same limits as resolve()
    :return: (repo relative path, text)
    """
    if not re.match(GIT_REF_RE, ref) or ".." in ref:
        raise KnowledgeError(f"{ref}: not a branch, tag or commit")
    rel = os.path.normpath(path).replace(os.sep, "/")
    if os.path.isabs(rel) or rel.split("/")[0] == "..":
        raise KnowledgeError(f"{path}: outside the scripts repo")
    if _denied(rel) or _is_settings_in_use(rel, root):
        raise KnowledgeError(f"{rel}: not readable by the assistant (secret or generated file)")
    commit, _ = _git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    if not commit:
        raise KnowledgeError(f"{ref}: no such branch, tag or commit here, it may need a "
                             "'git fetch' first")
    blob = f"{commit}:{rel}"
    kind, _ = _git(root, "cat-file", "-t", blob)
    if kind != "blob":
        raise MissingFileError(f"{rel}: does not exist in {ref}")
    size, _ = _git(root, "cat-file", "-s", blob)
    if int(size) > MAX_FILE_BYTES:
        raise KnowledgeError(f"{rel}: larger than {MAX_FILE_BYTES} bytes")
    text, err = _git(root, "show", blob)
    if text is None:
        raise KnowledgeError(f"{rel}: {err}")
    return rel, text


def _upstream_hint(root):
    """ Where to look for a page or section that this repo doesn't have (yet)
    """
    sistemi = _sistemi_remote(root)
    if sistemi is None:
        return ("It may be in a newer version of Sistemi's scripts, see the online docs, "
                + ONLINE_DOCS.format("index"))
    return ("It may be in a newer version of Sistemi's scripts, try "
            f"ref=\"{sistemi}/{UPSTREAM_BRANCH}\" (as of the last 'git fetch {sistemi}')")


def read_doc(path, section=None, ref=None, root=None):
    """ A doc page, or one section of it (heading text, case insensitive)
    - ref reads it from another branch, tag or commit, such as scripts/master
    """
    root = root or repo_root()
    hint = "" if ref else ". " + _upstream_hint(root)
    if ref:
        rel, text = _read_text_at(root, path, ref)
    else:
        try:
            full = resolve(path, root)
        except MissingFileError as e:
            raise MissingFileError(f"{e}{hint}")
        rel, text = _rel(full, root), _read_text(full)
    is_rst = rel.endswith(".rst")
    lines = text.splitlines()
    url = _online_url(rel)
    header = f"# {rel}" + (f" (from {ref})" if ref else "") + (f"\nOnline: {url}" if url else "")
    if not section:
        return header + "\n\n" + text

    heads = _headings(lines, is_rst)
    want = section.strip().lower()
    for n, (idx, level, title) in enumerate(heads):
        if title.lower() != want and want not in title.lower():
            continue
        end = len(lines)
        for idx2, level2, _ in heads[n + 1:]:
            if level2 <= level:
                end = idx2
                break
        return header + f"\nSection: {title}\n\n" + "\n".join(lines[idx:end])

    titles = ", ".join(t for _, _, t in heads)
    raise KnowledgeError(f"{rel}: no section '{section}', sections are: {titles}{hint}")


def _terms(query):
    return [t for t in re.findall(r"[\w./-]+", query.lower()) if len(t) >= MIN_TERM_LEN]


def _code_files(root):
    found = []
    for d in CODE_DIRS:
        for dirpath, dirnames, filenames in os.walk(os.path.join(root, d)):
            dirnames[:] = sorted(x for x in dirnames
                                 if not _denied(_rel(os.path.join(dirpath, x), root)))
            for name in sorted(filenames):
                rel = _rel(os.path.join(dirpath, name), root)
                if name.endswith(CODE_EXTS) and not _denied(rel):
                    found.append(rel)
    found += [f for f in CODE_FILES if os.path.exists(os.path.join(root, f))]
    return found


def search_docs(query, scope="docs", max_results=DEFAULT_MAX_RESULTS, root=None):
    """ Rank doc sections (or code files) by how many query terms they contain
    :param scope: "docs", "code" or "all"
    """
    root = root or repo_root()
    terms = _terms(query)
    if not terms:
        raise KnowledgeError("query has no search terms")

    units = []  # (rel, title, start, lines)
    if scope in ("docs", "all"):
        for rel in _glob(root, DOC_GLOBS):
            text = _read_text(os.path.join(root, rel))
            lines = text.splitlines()
            for title, start, end in _sections(text, rel.endswith(".rst")):
                units.append((rel, title, start, lines[start:end]))
    if scope in ("code", "all"):
        for rel in _code_files(root):
            try:
                text = _read_text(os.path.join(root, rel))
            except KnowledgeError:
                continue
            units.append((rel, "", 0, text.splitlines()))
    if not units:
        raise KnowledgeError(f"unknown scope '{scope}', use docs, code or all")

    scored = []
    for rel, title, start, lines in units:
        body = "\n".join(lines).lower()
        hits = [t for t in terms if t in body]
        if not hits:
            continue
        score = len(hits) * 100 + sum(body.count(t) for t in hits)
        score += sum(50 for t in terms if t in title.lower())
        scored.append((score, rel, title, start, lines))
    scored.sort(key=lambda s: -s[0])

    out = [f"Results for '{query}' ({scope}):"]
    for score, rel, title, start, lines in scored[:max_results]:
        snippet = []
        for i, line in enumerate(lines):
            if any(t in line.lower() for t in terms):
                snippet.append(f"    {start + i + 1}: {line.strip()}")
            if len(snippet) >= SNIPPET_LINES:
                break
        where = f"{rel} [{title}]" if title else rel
        out.append(f"- {where}\n" + "\n".join(snippet))
    if len(out) == 1:
        out.append("no matches, try other words or scope='all'")
    return "\n".join(out)


def read_file(path, start_line=1, max_lines=DEFAULT_MAX_LINES, root=None):
    """ Lines of a text file in the repo, numbered
    """
    root = root or repo_root()
    full = resolve(path, root)
    if os.path.isdir(full):
        names = sorted(n for n in os.listdir(full)
                       if not _denied(_rel(os.path.join(full, n), root)))
        return f"# {_rel(full, root)}/ (directory)\n" + "\n".join(names)
    lines = _read_text(full).splitlines()
    first = max(start_line, 1)
    last = min(first - 1 + max_lines, len(lines))
    body = "\n".join(f"{i + 1:5d}  {lines[i]}" for i in range(first - 1, last))
    more = f"\n... {len(lines) - last} more lines" if last < len(lines) else ""
    return f"# {_rel(full, root)} lines {first}-{last} of {len(lines)}\n{body}{more}"


# --- scripts --------------------------------------------------------------


def _load_script(full):
    return jstyleson.loads(_read_text(full))


def list_scripts(root=None):
    """ The .scr files under public/prism/scripts, with product, drivers and modules
    """
    root = root or repo_root()
    base = os.path.join(root, SCRIPTS_DIR)
    out = ["Scripts:"]
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not _denied(_rel(os.path.join(dirpath, d),
                                                                     root)))
        for name in sorted(filenames):
            if not name.endswith(".scr"):
                continue
            full = os.path.join(dirpath, name)
            rel = _rel(full, root)
            try:
                s = _load_script(full)
            except (ValueError, KnowledgeError) as e:
                out.append(f"- {rel}: cannot parse: {e}")
                continue
            info = s.get("info", {}) if isinstance(s, dict) else {}
            drivers = [d[0] if isinstance(d, list) else d
                       for d in s.get("config", {}).get("drivers", [])]
            tests = s.get("tests", [])
            modules = [t.get("module", "?") for t in tests if isinstance(t, dict)]
            n_items = sum(len(t.get("items", [])) for t in tests if isinstance(t, dict))
            subs = list(s.get("subs", {}).keys())
            out.append(f"- {rel}\n    product: {info.get('product')}, items: {n_items}"
                       f"\n    drivers: {', '.join(drivers)}\n    modules: {', '.join(modules)}"
                       + (f"\n    subs: {', '.join(subs)}" if subs else ""))
    return "\n".join(out)


def lint_script(path, root=None):
    """ Run the Prism script linter, like prism_dev.py --lint
    """
    root = root or repo_root()
    full = resolve(path, root)
    if root not in sys.path:
        sys.path.insert(0, root)
    from public.prism.script_lint import lint_script as _lint, errors

    try:
        script = _load_script(full)
    except ValueError as e:
        return f"{_rel(full, root)}: not valid JSON (comments allowed): {e}"
    findings = _lint(script, subs_applied=False, root=root)
    n_err = len(errors(findings))
    head = (f"{_rel(full, root)}: {n_err} errors, {len(findings) - n_err} warnings")
    return "\n".join([head] + [str(f) for f in findings] + _hook_status(root))


# --- settings.json ----------------------------------------------------------


def _settings_path(path, root):
    if not path:
        path = SETTINGS_FILE
    path = os.path.expanduser(path)
    full = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
    if os.path.basename(full) != "settings.json" and not full.endswith(".json"):
        raise KnowledgeError(f"{path}: not a settings .json file")
    if os.path.basename(full) == STATION_SETTINGS_FILE:
        raise KnowledgeError(f"{path}: Prism saves its settings from Lente in this file, it is not "
                             "edited or checked.  They are set in the Station Manager of Lente, "
                             "see docs/source/prism_settings.rst")
    if not os.path.isfile(full):
        raise KnowledgeError(f"{path}: does not exist.  It is not in the scripts repo, each Prism "
                             "and Lente computer has its own, see docs/source/settings_json.rst")
    return full


def _load_settings(full):
    """ :return: (settings, None) or (None, error text) """
    try:
        s = jstyleson.loads(_read_text(full))
    except ValueError as e:
        return None, f"{full}: {LEVEL_ERROR} cannot parse (// comments are allowed): {e}"
    if not isinstance(s, dict):
        return None, f"{full}: {LEVEL_ERROR} must be a JSON object"
    return s, None


def check_settings(path=None, role=None, root=None, compare_with=None):
    """ Check a settings.json for the current Prism/Lente version, values are not shown
    :param role: "prism" or "lente", default guessed from who uses the folder, or the keys
    :param compare_with: settings.json of the Lente or Prism that it works with
    """
    root = root or repo_root()
    full = _settings_path(path, root)
    s, error = _load_settings(full)
    if error:
        return error
    other = None
    if compare_with:
        other_full = _settings_path(compare_with, root)
        if other_full == full:
            raise KnowledgeError(f"{compare_with}: is the same file")
        other, error = _load_settings(other_full)
        if error:
            return error

    folder = os.path.dirname(full)
    used_by_prism, used_by_lente = (os.path.isfile(os.path.join(folder, name))
                                    for name in (PRISM_OPTIONS_FILE, LENTE_OPTIONS_FILE))
    if role not in ("prism", "lente"):
        if used_by_prism != used_by_lente:
            role = "prism" if used_by_prism else "lente"
        else:
            role = "lente" if "postgres" in s or "root_authority" in s else "prism"
    out = []

    def add(level, msg):
        out.append(f"{level} {msg}")

    if used_by_prism and used_by_lente:
        add(LEVEL_ERROR, "Prism and Lente both use this folder, each needs its own, see "
                         "docs/source/_deployment.rst 'Prism and Lente on One Computer'")

    if other is not None:
        for key, default in SAME_KEYS.items():
            if s.get(key, default) == other.get(key, default):
                add(LEVEL_OK, f"{key} is the same in both files")
            else:
                add(LEVEL_ERROR, f"{key} is not the same in {other_full}")

    site_key = s.get("site_key")
    if not isinstance(site_key, str) or not site_key:
        add(LEVEL_ERROR, "site_key is not set")
    elif site_key == SITE_KEY_DEMO:
        add(LEVEL_ERROR, "site_key is the demo value, which is refused, see "
                         "docs/source/settings_json.rst 'Change the Site Key'")
    elif len(site_key) < SITE_KEY_MIN_LEN:
        add(LEVEL_ERROR, f"site_key must be at least {SITE_KEY_MIN_LEN} characters")
    else:
        add(LEVEL_OK, "site_key is set (it must be the same on every computer)")

    token = s.get(REST_TOKEN_KEY)
    if token and (not isinstance(token, str) or len(token) < REST_TOKEN_MIN_LEN):
        add(LEVEL_ERROR, f"{REST_TOKEN_KEY} must be at least {REST_TOKEN_MIN_LEN} characters")

    for key, why in OBSOLETE_KEYS.items():
        if key in s:
            add(LEVEL_INFO, f"{key}: {why}")

    if s.get("use_https"):
        for name in HTTPS_FILES:
            if not os.path.isfile(os.path.join(folder, name)):
                add(LEVEL_ERROR, f"use_https is on but {name} is not next to settings.json")

    if role == "lente":
        pg = s.get("postgres", {}).get("resultbasekeysv1", {})
        if not pg:
            add(LEVEL_ERROR, "postgres.resultbasekeysv1 (user, pw, ip) is not set")
        elif pg.get("pw") == EXAMPLE_POSTGRES_PW:
            add(LEVEL_WARN, "postgres pw is a well-known value, set a real password")
        if s.get("result_server_url"):
            add(LEVEL_INFO, "result_server_url is set, enrol with it in the Station Manager")
        if "root_authority" not in s:
            add(LEVEL_INFO, "root_authority is not set, true for the top Lente of your scripts")
        on_page = [k for k in KEYS_OF_LENTE_PAGE if k in s]
        if on_page:
            add(LEVEL_WARN, "not used, set them on the Settings page of Lente and remove them "
                            f"here: {', '.join(on_page)}")
        else:
            add(LEVEL_OK, "the other settings are set on the Settings page of Lente, see "
                          "docs/source/lente_settings.rst")
    else:
        extra = [k for k in LENTE_ONLY_KEYS if k in s]
        if extra and used_by_lente:
            add(LEVEL_WARN, "this is the settings.json of Lente, keep its Lente only keys")
        elif extra:
            add(LEVEL_INFO, f"Lente only keys can be removed on a Prism: {', '.join(extra)}")
        from_lente = [k for k in KEYS_FROM_LENTE if k in s]
        if os.path.isfile(os.path.join(folder, STATION_SETTINGS_FILE)):
            if from_lente:
                add(LEVEL_WARN, "not used, this Prism has them from Lente, set them in the Station "
                                f"Manager and remove them here: {', '.join(from_lente)}")
            else:
                add(LEVEL_OK, "the other settings of this Prism are set in Lente")
        elif from_lente:
            add(LEVEL_INFO, "only used by a Prism without Lente, with a Lente they are set in its "
                            f"Station Manager: {', '.join(from_lente)}")
        else:
            add(LEVEL_INFO, "the other settings are set in the Station Manager of Lente, see "
                            "docs/source/prism_settings.rst.  Without Lente the defaults are used")

    head = f"{full} (checked as {role}, values are not shown)."
    if other is None:
        head += "  Also check that site_key matches Lente, compare_with does it."
    return "\n".join([head] + out)


# --- drivers and APIs -------------------------------------------------------


def list_drivers(root=None):
    """ The drivers in public/prism/drivers, with their hwdrv modules and docs
    """
    root = root or repo_root()
    base = os.path.join(root, DRIVERS_DIR)
    doc = os.path.join(root, DRIVERS_DOC)
    sections = set()
    if os.path.isfile(doc):
        sections = {t for _, _, t in _headings(_read_text(doc).splitlines(), True)}
    out = ["Drivers (use the module path in the script config.drivers).  To add test "
           f"equipment, read {DRIVERS_DOC} section 'Adding Test Equipment':"]
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if not os.path.isdir(d) or _denied(_rel(d, root)):
            continue
        hwdrvs = sorted(f[:-3] for f in os.listdir(d)
                        if f.startswith("hwdrv_") and f.endswith(".py"))
        docs = [f for f in ("README.md",) if os.path.isfile(os.path.join(d, f))]
        pdfs = sorted(f for f in os.listdir(d) if f.endswith(".pdf"))
        line = f"- {name}"
        for h in hwdrvs:
            line += f"\n    module: public.prism.drivers.{name}.{h}"
        refs = [f"{DRIVERS_DOC} section '{name}'"] if name in sections else []
        refs += [f"{DRIVERS_DIR}/{name}/{f}" for f in docs + pdfs]
        if refs:
            line += "\n    docs: " + ", ".join(refs)
        out.append(line)
    return "\n".join(out)


def _signature(fn):
    args = [a.arg for a in fn.args.args]
    defaults = [ast.unparse(x) for x in fn.args.defaults]
    pos = len(args) - len(defaults)
    parts = [a if i < pos else f"{a}={defaults[i - pos]}" for i, a in enumerate(args)]
    return f"{fn.name}({', '.join(parts)})"


def python_api(target, include_private=False, root=None):
    """ Classes, methods, signatures and doc strings of a Python file
    :param target: a repo path, or test_item, record, result_api, script_lint
    """
    root = root or repo_root()
    path = API_ALIASES.get(target, target)
    full = resolve(path, root)
    tree = ast.parse(_read_text(full))
    out = [f"# {_rel(full, root)}"]

    def doc(node, indent):
        d = ast.get_docstring(node)
        if not d:
            return
        out.extend(indent + line for line in d.strip().splitlines())

    def public(name):
        return include_private or not name.startswith("_") or name == "__init__"

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            out.append(f"\nclass {node.name}:")
            doc(node, "    ")
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and public(item.name):
                    out.append(f"\n    def {_signature(item)}")
                    doc(item, "        ")
                elif isinstance(item, ast.Assign) and include_private:
                    out.append(f"    {ast.unparse(item)}")
                elif (isinstance(item, ast.Assign) and len(item.targets) == 1
                      and isinstance(item.targets[0], ast.Name)
                      and item.targets[0].id.isupper()):
                    out.append(f"    {ast.unparse(item)[:120]}")
        elif isinstance(node, ast.FunctionDef) and public(node.name):
            out.append(f"\ndef {_signature(node)}")
            doc(node, "    ")
    return "\n".join(out)


# --- repo -----------------------------------------------------------------


def _git(root, *args):
    try:
        r = subprocess.run(["git", "-C", root] + list(args), capture_output=True,
                           encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    if r.returncode != 0:
        return None, r.stderr.strip()
    return r.stdout.strip(), None


def _strip_credentials(url):
    return re.sub(r"//[^/@]+@", "//", url)


def _ahead_behind(root, ref, base="HEAD"):
    """ :return: (commits base has and ref hasn't, commits ref has and base hasn't), or None """
    counts, _ = _git(root, "rev-list", "--left-right", "--count", f"{base}...{ref}")
    return tuple(int(n) for n in counts.split()) if counts else None


def _origin_main(root):
    """ The main branch of origin, such as origin/main, or None
    """
    head, _ = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    for ref in [head] + [f"origin/{b}" for b in MAIN_BRANCHES]:
        if ref and _git(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/{ref}")[0]:
            return ref
    return None


def _origin_status(root, branch):
    """ The current branch against its upstream, and the main branch against origin
    - a branch made from an old main repeats old merges and misses the fork's newer commits
    """
    out = []
    upstream, _ = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    counts = _ahead_behind(root, upstream) if upstream else None
    if counts:
        out.append(f"vs {upstream}, the upstream of {branch} (last fetch): {counts[0]} commits "
                   f"ahead, {counts[1]} behind")
    else:
        out.append(f"{branch} has no upstream branch")

    main_ref = _origin_main(root)
    if main_ref is None:
        return out
    main = main_ref.split("/", 1)[1]
    counts = _ahead_behind(root, main_ref, f"refs/heads/{main}")
    if counts and counts[1]:
        out.append(f"{LEVEL_WARN} local {main} is {counts[1]} commits behind {main_ref}, update it "
                   f"before you make a branch from it: git checkout {main} && git pull")
    counts = _ahead_behind(root, main_ref)
    if branch != main and counts and counts[1]:
        out.append(f"{LEVEL_WARN} {branch} misses {counts[1]} commits of {main_ref}.  For a branch "
                   f"that merges Sistemi's updates, start again from an up to date {main}")
    return out


def _hook_status(root):
    """ Warn when the hook that writes public/VERSION is not installed in this clone """
    if DEFAULT_REPO not in sys.path:
        sys.path.insert(0, DEFAULT_REPO)
    from prism_hook_check import hook_problem

    problem = hook_problem(root)
    return [f"{LEVEL_WARN} {problem}"] if problem else []


def _tag_status(root, sistemi):
    """ Warn when the version of a fork comes from Sistemi's tags
    - a tag on one of Sistemi's commits is taken as Sistemi's, this needs no network
    """
    if sistemi == "origin":  # a clone of Sistemi's repo, not a fork
        return []
    out = []
    see = "see docs/source/_development.rst 'Getting Updates From Sistemi'"
    tag, _ = _git(root, "describe", "--tags", "--abbrev=0")
    if tag:
        on_sistemi, _ = _git(root, "merge-base", "--is-ancestor", f"refs/tags/{tag}",
                             f"{sistemi}/{UPSTREAM_BRANCH}")
        if on_sistemi is not None:
            out.append(f"{LEVEL_WARN} the version comes from tag {tag}, which is on one of "
                       "Sistemi's commits, so it is probably Sistemi's tag and not your version.  "
                       f"Delete Sistemi's tags and make your own V.v tag, {see}")
    tagopt, _ = _git(root, "config", "--get", f"remote.{sistemi}.tagopt")
    if tagopt != NO_TAGS:
        out.append(f"{LEVEL_WARN} 'git fetch {sistemi}' also gets Sistemi's tags, turn it off: "
                   f"git config remote.{sistemi}.tagopt {NO_TAGS}, {see}")
    return out


def repo_status(root=None):
    """ Scripts version, branch, remotes, and how far it is from origin and Sistemi's scripts
    - uses only what was last fetched, it does not fetch
    """
    root = root or repo_root()
    out = [f"Repo: {root}"]
    vf = os.path.join(root, VERSION_FILE)
    if os.path.isfile(vf):
        out.append(f"public/VERSION: {_read_text(vf).strip()}")
    describe, err = _git(root, "describe", "--tags", "--always")
    out.append(f"git describe: {describe or err}")
    branch, _ = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    out.append(f"branch: {branch}")
    status, _ = _git(root, "status", "--porcelain")
    if status is not None:
        out.append(f"uncommitted changes: {len(status.splitlines())} files")

    remotes, _ = _git(root, "remote", "-v")
    for line in (remotes or "").splitlines():
        if line.endswith("(fetch)"):
            name, url = line.split()[:2]
            out.append(f"remote {name}: {_strip_credentials(url)}")
    if branch:
        out += _origin_status(root, branch)
    out += _hook_status(root)

    sistemi = _sistemi_remote(root)
    if sistemi is None:
        out.append("No remote points to sistemicorp/scripts, so Sistemi updates can't be "
                   "merged, see docs/source/_development.rst 'Getting Updates From Sistemi'.")
        return "\n".join(out)

    ref = f"{sistemi}/{UPSTREAM_BRANCH}"
    counts = _ahead_behind(root, ref)
    if counts:
        out.append(f"vs {ref} (last fetch): {counts[0]} commits ahead, {counts[1]} behind")
        last, _ = _git(root, "log", "-1", "--format=%cs %s", ref)
        out.append(f"{ref} last commit: {last}")
        if counts[1]:
            out.append(f"The docs in this repo are older than Sistemi's, read the newest with "
                       f"read_doc and ref=\"{ref}\"")
    else:
        out.append(f"{ref}: not fetched yet, run 'git fetch {sistemi}'")
    return "\n".join(out + _tag_status(root, sistemi))
