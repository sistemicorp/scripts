"""Tests for assistant/prism_knowledge.py, the Prism Assistant MCP server's tools.

Run from the scripts repo root: python -m pytest tests
Most tests build a small scripts repo in tmp_path, so they don't depend on the docs.
"""
import os
import subprocess
import sys
import textwrap

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "assistant"))
import prism_knowledge as pk  # noqa: E402

DOC_RST = """\
Deployment
##########

Intro text.

Settings
********

The site_key must match.

Other Settings
==============

session_inactive_timeout_s

Docker
******

docker ps
"""

DOC_MD = """\
# Driver Guide

```
# not a heading
```

## Install

tools folder
"""

SCRIPT = """\
// a comment
{
  "subs": {"Lot": {"title": "Lot", "type": "str", "widget": "textinput", "default": "1"}},
  "info": {"product": "widget", "bom": "B1", "lot": "%%Lot", "location": "here"},
  "config": {"fail_fast": true, "drivers": ["public.prism.drivers.fake.hwdrv_fake"]},
  "tests": [{"module": "public.prism.scripts.mine.tst", "options": {},
             "items": [{"id": "SETUP"}, {"id": "TRDN"}]}]
}
"""

SETTINGS_GOOD = """\
{
  // comment
  "site_key": "0123456789abcdefXYZ",
  "auto_sync_scripts": true,
  "health_checks": {}
}
"""


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(textwrap.dedent(text))
    return path


@pytest.fixture
def repo(tmp_path):
    root = str(tmp_path)
    write(root, "docs/source/_deployment.rst", DOC_RST)
    write(root, "public/prism/drivers/fake/README.md", DOC_MD)
    write(root, "public/prism/drivers/fake/hwdrv_fake.py", "class HWDriver:\n    pass\n")
    write(root, "public/prism/scripts/mine/tst_0.scr", SCRIPT)
    write(root, "public/settings.json", SETTINGS_GOOD)
    write(root, "public/sistemi.lic", "secret")
    write(root, "public/.ssh/id_ed25519", "secret")
    write(root, "deploy/lente/settings.json", SETTINGS_GOOD)
    write(root, "public/prism/api.py", '"""api"""\nclass ResultAPI:\n    PASS = "PASS"\n')
    return root


# --- docs -----------------------------------------------------------------


def test_list_docs_titles_and_links(repo):
    out = pk.list_docs(root=repo)
    assert "docs/source/_deployment.rst - Deployment" in out
    assert "build/html/_deployment.html" in out
    assert "public/prism/drivers/fake/README.md - Driver Guide" in out


def test_read_doc_section_stops_at_same_level(repo):
    out = pk.read_doc("docs/source/_deployment.rst", "settings", root=repo)
    assert "The site_key must match." in out
    assert "session_inactive_timeout_s" in out  # sub section is included
    assert "docker ps" not in out


def test_read_doc_markdown_skips_code_block_headings(repo):
    """[Edge] a '#' line inside a code block is not a heading"""
    out = pk.read_doc("public/prism/drivers/fake/README.md", "install", root=repo)
    assert "tools folder" in out


def test_read_doc_unknown_section_lists_sections(repo):
    """[Unhappy]"""
    with pytest.raises(pk.KnowledgeError, match="Settings, Other Settings"):
        pk.read_doc("docs/source/_deployment.rst", "nope", root=repo)


def test_search_docs_ranks_section(repo):
    out = pk.search_docs("site_key", root=repo)
    assert "_deployment.rst [Settings]" in out
    assert "The site_key must match." in out


def test_search_docs_no_terms(repo):
    """[Unhappy] a query with only short words"""
    with pytest.raises(pk.KnowledgeError, match="no search terms"):
        pk.search_docs("a", root=repo)


def test_search_code_scope(repo):
    out = pk.search_docs("HWDriver", scope="code", root=repo)
    assert "public/prism/drivers/fake/hwdrv_fake.py" in out


# --- read_file ------------------------------------------------------------

SECRET_FILES = (
    "public/proxy/generated/postgres_password",
    "public/proxy/letsencrypt/live/lente/privkey.pem",
    "public/proxy/letsencrypt/accounts/x/private_key.json",
    "public/proxy/.env",
    "public/actions-runner/.credentials_rsaparams",
    "public/actions-runner/.runner",
    # copies of refused files
    "public/station_settings.json",
    "public/settings.json.bak",
    "public/settings.json~",
    "public/settings.json_old",
    "public/settings.json2",
    "public/settings (copy).json",
    "public/old_settings.json",
    "public/.settings.json.swp",
    "public/settings.bak",
    "public/key.pem.old",
    "public/key.old",
    "public/.env.old",
    "public/sistemi.lic.1",
    "public/users.sqlite-journal",
    "public/generated.bak/postgres_password",
    "public/actions-runner-old/.credentials_rsaparams",
    # on a Mac these open the same file as the lower case name
    "deploy/mac/Settings.JSON",
    "public/Proxy/Generated/x",
    "public/KEY.PEM",
)


@pytest.mark.parametrize("path", SECRET_FILES)
def test_secret_files_refused_and_not_listed(repo, path):
    """[Unhappy] files with secrets, and their copies"""
    write(repo, path, "secret")
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file(path, root=repo)
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_doc(path, root=repo)
    folder, name = os.path.split(path)
    try:
        assert name not in pk.read_file(folder, root=repo).splitlines()
    except pk.KnowledgeError as e:
        assert "not readable" in str(e)  # the whole folder is refused


def link_settings(root):
    """ public/settings.json as a link to a file without settings in its name """
    write(root, "deploy/station1.json", SETTINGS_GOOD)
    link = os.path.join(root, "public/settings.json")
    os.remove(link)
    os.symlink("../deploy/station1.json", link)


@pytest.mark.parametrize("path", ["public/settings.json", "public/../public/settings.json",
                                  "deploy/station1.json"])
def test_read_file_refuses_linked_settings(repo, path):
    """[Unhappy] both the link and the file it points to"""
    link_settings(repo)
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file(path, root=repo)


def test_read_file_refuses_other_link_with_secret_name(repo):
    """[Unhappy] a link named like a secret, to a file with another name"""
    write(repo, "deploy/a.txt", "secret")
    os.symlink("a.txt", os.path.join(repo, "deploy/key.pem"))
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file("deploy/key.pem", root=repo)


@pytest.mark.parametrize("path", [
    "public/prism/scripts/mine/P1.keypad_0.scr", "public/prism/scripts/mine/settings_check.py",
    "public/prism/scripts/mine/env_0.scr", "public/proxy/proxy_config.py",
    "public/proxy/nginx/templates/lente.conf.template", "docs/source/settings_json.rst"])
def test_read_file_names_like_secrets(repo, path):
    """[Edge] names that look like a refused file, but are not"""
    write(repo, path, "some text")
    assert "some text" in pk.read_file(path, root=repo)


@pytest.mark.parametrize("path", ["public/settings.json", "deploy/lente/settings.json",
                                  "public/sistemi.lic", "public/.ssh/id_ed25519"])
def test_read_file_refuses_secrets(repo, path):
    """[Unhappy]"""
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file(path, root=repo)


def test_read_file_refuses_outside_repo(repo):
    """[Unhappy]"""
    with pytest.raises(pk.KnowledgeError, match="outside"):
        pk.read_file("../x", root=repo)


def test_read_file_refuses_symlink_out_of_repo(repo, tmp_path_factory):
    """[Unhappy] a link inside the repo to a file outside it"""
    outside = tmp_path_factory.mktemp("outside")
    target = write(str(outside), "x.txt", "secret")
    os.symlink(target, os.path.join(repo, "link.txt"))
    with pytest.raises(pk.KnowledgeError, match="outside"):
        pk.read_file("link.txt", root=repo)


def test_read_file_lines(repo):
    out = pk.read_file("public/prism/scripts/mine/tst_0.scr", start_line=2, max_lines=1,
                       root=repo)
    assert "lines 2-2 of" in out
    assert "    2  {" in out
    assert "more lines" in out


def test_read_file_directory_hides_secrets(repo):
    """[Edge] a directory listing leaves out the secret files"""
    out = pk.read_file("public", root=repo)
    assert "prism" in out
    assert "settings.json" not in out and "sistemi.lic" not in out


# --- scripts and settings ---------------------------------------------------


def test_list_scripts(repo):
    out = pk.list_scripts(root=repo)
    assert "public/prism/scripts/mine/tst_0.scr" in out
    assert "product: widget, items: 2" in out
    assert "subs: Lot" in out


def test_list_scripts_bad_json(repo):
    """[Unhappy]"""
    write(repo, "public/prism/scripts/mine/bad.scr", "{ nope")
    assert "bad.scr: cannot parse" in pk.list_scripts(root=repo)


def test_lint_example_script():
    """Lints a real example with the real linter"""
    out = pk.lint_script("public/prism/scripts/example/prod_v0/prod_1.scr")
    assert out.endswith("0 errors, 0 warnings")


def test_lint_reports_missing_module(repo):
    """[Unhappy] the test module file does not exist"""
    out = pk.lint_script("public/prism/scripts/mine/tst_0.scr", root=repo)
    assert "ERROR" in out


def test_check_settings_good(repo):
    out = pk.check_settings(root=repo)
    assert "ERROR" not in out and "WARN" not in out
    assert "checked as prism" in out


def test_check_settings_never_shows_values(repo):
    out = pk.check_settings(root=repo)
    assert "0123456789abcdefXYZ" not in out


@pytest.mark.parametrize("settings, expect", [
    ('{}', "ERROR site_key is not set"),
    ('{"demo": true, "site_key": "demo-site-key-change-me"}',
     "ERROR site_key is the demo value"),
    ('{"site_key": "short"}', "at least 16"),
    ('{"demo": true}', "INFO demo: ignored"),
    ('{"prism_lente_pw": "x"}', "INFO prism_lente_pw: no longer used"),
    ('{"lente_lente_pw": "x"}', "INFO lente_lente_pw: no longer used"),
    ('{"rest_api_token": "short"}', "ERROR rest_api_token must be at least 16"),
    ('{"manifest_pw": "x"}', "INFO manifest_pw: no longer used"),
    ('{"use_https": true}', "ERROR use_https is on but cert.pem"),
    ('{"postgres": {}, "result_server_url": "http://x"}', "INFO result_server_url is set, enrol"),
])
def test_check_settings_problems(repo, settings, expect):
    """[Unhappy]"""
    write(repo, "public/settings.json", settings)
    assert expect in pk.check_settings(root=repo)


def test_check_settings_folder_of_prism_and_lente(repo):
    """[Unhappy] each needs its own folder"""
    write(repo, "public/.prism_options", "")
    assert "both use this folder" not in pk.check_settings(root=repo)
    write(repo, "public/.lente_options", "")
    assert "ERROR Prism and Lente both use this folder" in pk.check_settings(root=repo)


def test_check_settings_keeps_the_keys_of_lente(repo):
    """[Edge] checked as prism, but Lente uses the file and does not start without postgres"""
    write(repo, "public/settings.json", '{"postgres": {}}')
    assert "can be removed on a Prism: postgres" in pk.check_settings(role="prism", root=repo)
    write(repo, "public/.lente_options", "")
    out = pk.check_settings(role="prism", root=repo)
    assert "can be removed" not in out and "keep its Lente only keys" in out


KEY_A, KEY_B = "a-site-key-of-24-letters", "b-site-key-of-24-letters"


def test_check_settings_of_a_prism_that_lente_has(repo):
    """ Those that a Prism gets from Lente have no effect in its settings.json """
    path = "public/settings.json"
    write(repo, path, '{"site_key": "kkkkkkkkkkkkkkkkkkkk", "max_runners": 1, "net_iface": "tun0"}')
    out = pk.check_settings(role="prism", root=repo)
    assert "INFO only used by a Prism without Lente" in out and out.endswith(": max_runners")

    write(repo, "public/station_settings.json", "{}")
    out = pk.check_settings(role="prism", root=repo)
    assert "WARN not used, this Prism has them from Lente" in out and out.endswith(": max_runners")

    write(repo, path, '{"site_key": "kkkkkkkkkkkkkkkkkkkk"}')
    out = pk.check_settings(role="prism", root=repo)
    assert "WARN" not in out and "ERROR" not in out


def test_check_settings_of_the_settings_page(repo):
    """ Those that are set on the Settings page of Lente have no effect in its settings.json """
    path, lente = "public/settings.json", '{"site_key": "kkkkkkkkkkkkkkkkkkkk", "postgres": {}%s}'
    write(repo, path, lente % ', "email": {}, "auto_sync_scripts": true, "net_iface": "tun0"')
    out = pk.check_settings(role="lente", root=repo)
    assert "WARN not used, set them on the Settings page" in out
    assert out.endswith(": auto_sync_scripts, email")

    write(repo, path, lente % "")
    out = pk.check_settings(role="lente", root=repo)
    assert "OK the other settings are set on the Settings page" in out and "WARN" not in out


def test_check_settings_of_the_file_from_lente(repo):
    """ [Unhappy] it is not one to edit """
    with pytest.raises(pk.KnowledgeError, match="not edited"):
        pk.check_settings("public/station_settings.json", root=repo)


def test_check_settings_path_in_the_home_directory(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    write(tmp_path, "prism/public/settings.json", "{}")
    assert "site_key is not set" in pk.check_settings("~/prism/public/settings.json", root=repo)


@pytest.mark.parametrize("key, https, expect", [
    (KEY_A, "false", ["OK site_key is the same", "OK use_https is the same"]),  # [Edge] not set
    (KEY_B, "false", ["ERROR site_key is not the same", "OK use_https is the same"]),
    (KEY_A, "true", ["OK site_key is the same", "ERROR use_https is not the same"]),
])
def test_check_settings_compare(repo, tmp_path, key, https, expect):
    """The values are not shown"""
    write(repo, "public/settings.json", f'{{"site_key": "{KEY_A}"}}')
    write(tmp_path, "p/settings.json", f'{{"site_key": "{key}", "use_https": {https}}}')
    out = pk.check_settings(root=repo, compare_with=str(tmp_path / "p/settings.json"))
    assert all(text in out for text in expect)
    assert KEY_A not in out and KEY_B not in out


def test_check_settings_compare_with_itself(repo):
    """[Unhappy]"""
    write(repo, "public/settings.json", "{}")
    with pytest.raises(pk.KnowledgeError, match="same file"):
        pk.check_settings(root=repo, compare_with="public/settings.json")


def test_check_settings_role_from_the_folder(repo):
    """[Edge] the example settings.json has keys of Lente, but Prism uses it"""
    write(repo, "public/settings.json", '{"postgres": {}}')
    assert "checked as lente" in pk.check_settings(root=repo)
    write(repo, "public/.prism_options", "")
    assert "checked as prism" in pk.check_settings(root=repo)


def test_check_settings_bad_json(repo):
    """[Unhappy]"""
    write(repo, "public/settings.json", "{ nope")
    assert "cannot parse" in pk.check_settings(root=repo)


def test_check_settings_not_json(repo):
    """[Unhappy] only .json files are checked"""
    with pytest.raises(pk.KnowledgeError, match="not a settings"):
        pk.check_settings("public/sistemi.lic", root=repo)


# --- drivers, APIs, repo ----------------------------------------------------


def test_list_drivers(repo):
    out = pk.list_drivers(root=repo)
    assert "module: public.prism.drivers.fake.hwdrv_fake" in out
    assert "public/prism/drivers/fake/README.md" in out


def test_list_drivers_links_docs_section(repo):
    write(repo, "docs/source/prism_drivers.rst", "Drivers\n=======\n\nfake\n~~~~\n\nsim\n")
    write(repo, "public/prism/drivers/other/hwdrv_other.py", "class HWDriver:\n    pass\n")
    out = pk.list_drivers(root=repo)
    assert "docs/source/prism_drivers.rst section 'fake'" in out
    assert "section 'other'" not in out


def test_list_drivers_without_drivers_doc(repo):
    """[Edge] a repo without prism_drivers.rst still lists the drivers"""
    out = pk.list_drivers(root=repo)
    assert "section 'fake'" not in out


def test_python_api_alias():
    out = pk.python_api("record")
    assert "def add_key(self, key, value, slot=None)" in out
    assert "def measurement(" in out


def test_python_api_constants(repo):
    out = pk.python_api("result_api", root=repo)
    assert "PASS = 'PASS'" in out


def test_repo_status_without_sistemi_remote(repo):
    """[Edge] a repo that is not a git repo, or has no sistemicorp remote"""
    out = pk.repo_status(root=repo)
    assert "No remote points to sistemicorp/scripts" in out


def test_strip_credentials():
    assert pk._strip_credentials("https://user:tok@github.com/a/b") == "https://github.com/a/b"


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
                        "-c", "tag.gpgsign=false"] + list(args),
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


def commit(root, rel, text):
    write(str(root), rel, text)
    git(root, "add", "-f", rel)
    git(root, "commit", "-q", "-m", rel)


def install_hook(root, text="echo version=1.0-1 > public/VERSION", mode=0o755):
    hook = root / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{text}\n")
    hook.chmod(mode)
    return hook


@pytest.fixture
def fork(tmp_path):
    """ A fork with its own tag 1.0, its origin, and Sistemi's repo with tag 0.8 as remote
    'scripts'.  Sistemi has one page and section that the fork has not merged yet. """
    sistemi, origin, root = (tmp_path / "sistemicorp" / "scripts", tmp_path / "origin.git",
                             tmp_path / "fork")
    sistemi.mkdir(parents=True)
    git(sistemi, "init", "-q", "-b", "master")
    commit(sistemi, "docs/source/page.rst", "Page\n####\n\nOld\n***\n\nold text\n")
    git(sistemi, "tag", "0.8")
    git(tmp_path, "clone", "-q", "--bare", str(sistemi), str(origin))
    git(origin, "tag", "-d", "0.8")
    git(tmp_path, "clone", "-q", str(origin), str(root))
    commit(root, "mine.txt", "mine")
    git(root, "tag", "1.0")
    git(root, "push", "-q", "origin", "master")
    commit(sistemi, "docs/source/page.rst",
           "Page\n####\n\nOld\n***\n\nold text\n\nNew\n***\n\nnew \u2126 text\n")
    commit(sistemi, "docs/source/new.rst", "New Page\n########\n")
    commit(sistemi, "public/settings.json", '{"site_key": "secret"}')
    git(root, "remote", "add", "--no-tags", "scripts", str(sistemi))
    git(root, "fetch", "-q", "scripts")
    install_hook(root)
    return root


def test_read_doc_from_sistemi_before_the_merge(fork):
    out = pk.read_doc("docs/source/page.rst", "new", ref="scripts/master", root=str(fork))
    assert "from scripts/master" in out
    assert "new \u2126 text" in out
    assert "old text" not in out


@pytest.mark.parametrize("path, section", [("docs/source/new.rst", None),
                                           ("docs/source/page.rst", "New")])
def test_read_doc_missing_points_to_sistemi(fork, path, section):
    """[Unhappy] a page, or a section, that the fork has not merged yet"""
    with pytest.raises(pk.KnowledgeError, match='ref="scripts/master"'):
        pk.read_doc(path, section, root=str(fork))


def test_read_doc_missing_without_sistemi_remote(repo):
    """[Unhappy] no remote to read from, so the online docs"""
    with pytest.raises(pk.KnowledgeError, match="does not exist.*online docs"):
        pk.read_doc("docs/source/nope.rst", root=repo)


@pytest.mark.parametrize("path, ref, match", [
    ("public/settings.json", "scripts/master", "not readable by the assistant"),
    ("docs/../public/settings.json", "scripts/master", "not readable by the assistant"),
    ("../x", "scripts/master", "outside the scripts repo"),
    ("/etc/passwd", "scripts/master", "outside the scripts repo"),
    ("docs/source/page.rst", "--output=x", "not a branch"),
    ("docs/source/page.rst", "HEAD:public/settings.json", "not a branch"),
    ("docs/source/page.rst", "nope/master", "git fetch"),
    ("docs/source/nope.rst", "scripts/master", "does not exist in scripts/master"),
    ("docs/source", "scripts/master", "does not exist in scripts/master"),
])
def test_read_doc_ref_refuses(fork, path, ref, match):
    """[Unhappy] a ref gives no way around the rules for secrets and paths"""
    with pytest.raises(pk.KnowledgeError, match=match):
        pk.read_doc(path, ref=ref, root=str(fork))


@pytest.mark.parametrize("path", SECRET_FILES)
def test_read_doc_ref_refuses_secret_files(fork, path):
    """[Unhappy] committed by mistake, and read from a branch"""
    commit(fork, path, "secret")
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_doc(path, ref="master", root=str(fork))


def test_read_doc_ref_refuses_linked_settings(fork):
    """[Unhappy] the file public/settings.json points to, read from a branch"""
    commit(fork, "public/settings.json", "{}")
    link_settings(str(fork))
    commit(fork, "deploy/station1.json", SETTINGS_GOOD)
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_doc("deploy/station1.json", ref="master", root=str(fork))


def test_repo_status_good_fork(fork):
    out = pk.repo_status(root=str(fork))
    assert "vs origin/master, the upstream of master (last fetch): 0 commits ahead, 0 behind" in out
    assert "vs scripts/master (last fetch): 1 commits ahead, 3 behind" in out
    assert 'ref="scripts/master"' in out
    assert "WARN" not in out


def test_repo_status_warns_of_missing_hook(fork):
    """[Unhappy] a new clone has no hook, so its commits keep the version"""
    install_hook(fork).unlink()
    out = pk.repo_status(root=str(fork))
    assert "WARN the pre-commit hook is not installed in this clone" in out


def test_lint_script_warns_of_missing_hook(fork):
    """[Unhappy] refers to test_repo_status_warns_of_missing_hook"""
    write(str(fork), "a.scr", "{}")
    assert "pre-commit hook" not in pk.lint_script("a.scr", root=str(fork))
    install_hook(fork).unlink()
    assert "WARN the pre-commit hook is not installed" in pk.lint_script("a.scr", root=str(fork))


@pytest.mark.parametrize("hook, problem", [
    ({"mode": 0o644}, "is not executable"),
    ({"text": "flake8"}, "is another one"),
])
def test_repo_status_warns_of_unusable_hook(fork, hook, problem):
    """[Edge] refers to test_repo_status_warns_of_missing_hook"""
    install_hook(fork, **hook)
    assert f"WARN the pre-commit hook {problem}" in pk.repo_status(root=str(fork))


def test_repo_status_warns_of_sistemi_tags(fork):
    """[Unhappy] the remote was added without --no-tags, and the fork has no tag of its own"""
    git(fork, "tag", "-d", "1.0")
    git(fork, "config", "--unset", "remote.scripts.tagopt")
    git(fork, "fetch", "-q", "--tags", "scripts")
    out = pk.repo_status(root=str(fork))
    assert "WARN the version comes from tag 0.8" in out
    assert "git config remote.scripts.tagopt --no-tags" in out


def test_repo_status_warns_of_old_main_and_sync_branch(fork):
    """[Unhappy] a sync branch made from a local master that was not pulled"""
    git(fork, "reset", "-q", "--hard", "HEAD~1")
    out = pk.repo_status(root=str(fork))
    assert "WARN local master is 1 commits behind origin/master" in out
    assert "misses" not in out
    git(fork, "checkout", "-q", "-b", "scripts-sync")
    out = pk.repo_status(root=str(fork))
    assert "scripts-sync has no upstream branch" in out
    assert "WARN local master is 1 commits behind origin/master" in out
    assert "WARN scripts-sync misses 1 commits of origin/master" in out


def test_repo_status_clone_of_sistemi(fork):
    """[Edge] a clone of Sistemi's repo, not a fork, its tags are right"""
    git(fork, "remote", "remove", "origin")
    git(fork, "remote", "rename", "scripts", "origin")
    git(fork, "fetch", "-q", "--tags", "origin")
    out = pk.repo_status(root=str(fork))
    assert "vs origin/master (last fetch)" in out
    assert "tag" not in out
