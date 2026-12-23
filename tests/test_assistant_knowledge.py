"""Tests for assistant/prism_knowledge.py, the Prism Assistant MCP server's tools.

Run from the scripts repo root: python -m pytest tests
Most tests build a small scripts repo in tmp_path, so they don't depend on the docs.
"""
import os
import sys
import textwrap

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "assistant"))
import prism_knowledge as pk  # noqa: E402

DOC_RST = """\
Deployment
##########

Intro text.

Login Settings
**************

the login page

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

BOM = "\ufeff"

SETTINGS_GOOD = """\
{
  // comment
  "demo": false,
  "site_key": "0123456789abcdefXYZ",
  "auto_sync_scripts": true,
  "health_checks": {}
}
"""


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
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
    write(root, "public/settings.json.bak", SETTINGS_GOOD)
    write(root, "public/proxy/.env.old", "secret")
    write(root, "public/proxy/generated/postgres_password", "secret")
    write(root, "public/proxy/letsencrypt/accounts/x/private_key.json", "secret")
    write(root, "public/proxy/certbot_www/x", "secret")
    write(root, "public/actions-runner/.credentials_rsaparams", "secret")
    write(root, "public/prism/api.py", '"""api"""\nclass ResultAPI:\n    PASS = "PASS"\n')
    return root


# --- docs -----------------------------------------------------------------


def test_list_docs_titles_and_links(repo):
    out = pk.list_docs(root=repo)
    assert "docs/source/_deployment.rst - Deployment" in out
    assert "build/html/_deployment.html" in out
    assert "public/prism/drivers/fake/README.md - Driver Guide" in out


def test_docs_with_a_bad_readme(repo):
    """[Unhappy] a README.md that is not UTF-8, the other pages are still listed and searched"""
    bad = write(repo, "public/prism/drivers/bad/README.md", "")
    with open(bad, "wb") as f:
        f.write(b"# Bad Driver\n\n5 \xb0C\n")
    out = pk.list_docs(root=repo)
    assert "- public/prism/drivers/bad/README.md: cannot read" in out
    assert "public/prism/drivers/fake/README.md - Driver Guide" in out
    assert "fake/README.md [Driver Guide]" in pk.search_docs("driver", root=repo)


def test_docs_with_a_folder_named_readme(repo):
    """[Unhappy] a page that can't be opened, the other pages are still listed and searched"""
    os.makedirs(os.path.join(repo, "public/prism/drivers/bad/README.md"))
    out = pk.list_docs(root=repo)
    assert "- public/prism/drivers/bad/README.md: cannot read: README.md: " in out
    assert "public/prism/drivers/fake/README.md - Driver Guide" in out
    assert "fake/README.md [Driver Guide]" in pk.search_docs("driver", root=repo)


def test_docs_with_a_byte_order_mark(repo):
    """[Edge] some Windows editors add it, the first heading is still a heading"""
    rel = "public/prism/drivers/bom/README.md"
    write(repo, rel, BOM + "# Bom Driver\n\nintro\n\n## Install\n")
    assert f"- {rel} - Bom Driver" in pk.list_docs(root=repo)
    assert "intro" in pk.read_doc(rel, "Bom Driver", root=repo)
    assert "bom/README.md [Bom Driver]" in pk.search_docs("intro", root=repo)


def test_read_doc_exact_title_first(repo):
    """[Edge] 'Login Settings' is before 'Settings' in the page"""
    out = pk.read_doc("docs/source/_deployment.rst", "settings", root=repo)
    assert "Section: Settings\n" in out
    assert "Section: Login Settings\n" in pk.read_doc("docs/source/_deployment.rst", "login",
                                                      root=repo)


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
    with pytest.raises(pk.KnowledgeError, match="Login Settings, Settings, Other Settings"):
        pk.read_doc("docs/source/_deployment.rst", "nope", root=repo)


def test_read_doc_same_title_twice(repo):
    """[Edge] each version has a Migration Guide, the model sees there is another one"""
    write(repo, "docs/source/v.rst",
          "0.9\n===\n\nGuide\n-----\n\nnew\n\n0.8\n===\n\nGuide\n-----\n\nold\n")
    out = pk.read_doc("docs/source/v.rst", "guide", root=repo)
    assert "Section: Guide (the same title is also at line 12)\n" in out
    assert "new" in out and "old" not in out
    assert "Section: 0.8\n" in pk.read_doc("docs/source/v.rst", "0.8", root=repo)


def test_search_docs_ranks_section(repo):
    out = pk.search_docs("site_key", root=repo)
    assert "_deployment.rst [Settings]" in out
    assert "The site_key must match." in out


def test_search_docs_no_terms(repo):
    """[Unhappy] a query with only short words"""
    with pytest.raises(pk.KnowledgeError, match="no search terms"):
        pk.search_docs("a", root=repo)


def test_search_docs_unknown_scope(repo):
    """[Unhappy]"""
    with pytest.raises(pk.KnowledgeError, match="unknown scope 'doc'"):
        pk.search_docs("driver", scope="doc", root=repo)


def test_search_docs_no_page_can_be_read(tmp_path):
    """[Edge] the only page is not UTF-8, the scope is not the problem"""
    (tmp_path / "README.md").write_bytes(b"5 \xb0C\n")
    assert "no matches" in pk.search_docs("driver", root=str(tmp_path))


def test_search_code_scope(repo):
    out = pk.search_docs("HWDriver", scope="code", root=repo)
    assert "public/prism/drivers/fake/hwdrv_fake.py" in out


def test_search_skips_links_read_file_refuses(repo, tmp_path_factory):
    """[Unhappy] links to a secret file and to a file outside the repo"""
    outside = write(str(tmp_path_factory.mktemp("outside")), "x.py", "HWDriver secret")
    os.symlink(outside, os.path.join(repo, "public", "prism", "drivers", "fake", "x.py"))
    os.symlink(os.path.join(repo, "public", "sistemi.lic"),
               os.path.join(repo, "public", "prism", "drivers", "fake", "y.py"))
    os.makedirs(os.path.join(repo, "public", "prism", "drivers", "linked"))
    os.symlink(outside, os.path.join(repo, "public", "prism", "drivers", "linked", "README.md"))
    os.symlink(outside, os.path.join(repo, "prism_dev.py"))
    os.symlink(outside, os.path.join(repo, "public", "prism", "scripts", "mine", "x.scr"))
    assert "no matches" in pk.search_docs("secret", scope="all", root=repo)
    assert "hwdrv_fake.py" in pk.search_docs("HWDriver", scope="code", root=repo)
    assert "linked" not in pk.list_docs(root=repo)
    assert "x.scr: outside the scripts repo" in pk.list_scripts(root=repo)


def test_editor_lock_links(repo):
    """[Edge] Emacs makes a link .#<name> to nothing beside each file with unsaved changes"""
    for name in ("drivers/fake/.#hwdrv_fake.py", "scripts/mine/.#tst_0.scr"):
        os.symlink("me@host.123:1", os.path.join(repo, "public", "prism", *name.split("/")))
    assert "hwdrv_fake.py" in pk.search_docs("HWDriver", scope="code", root=repo)
    assert "product: widget, items: 2" in pk.list_scripts(root=repo)


# --- read_file ------------------------------------------------------------


@pytest.mark.parametrize("path", ["public/settings.json", "deploy/lente/settings.json",
                                  "public/sistemi.lic", "public/.ssh/id_ed25519",
                                  "public/settings.json.bak", "public/proxy/.env.old",
                                  "public/proxy/generated/postgres_password",
                                  "public/proxy/letsencrypt/accounts/x/private_key.json",
                                  "public/proxy/certbot_www/x",
                                  "public/actions-runner/.credentials_rsaparams"])
def test_read_file_refuses_secrets(repo, path):
    """[Unhappy]"""
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file(path, root=repo)


@pytest.mark.parametrize("name", [
    "settings.json~", ".settings.json.swp", "settings.bak", "settings.old", "lente_settings.json",
    "Settings_station1.json", "key.pem.old", "key.pem~", "KEY.PEM", "key.old", "key.bak",
    "site.key.bak", "sistemi.lic.bak", "users.sqlite.bak", "users.sqlite-journal", "lente1.env"])
def test_read_file_refuses_copies_of_secrets(repo, name):
    """[Unhappy] backup copies, and the files an editor or SQLite makes beside the file"""
    write(repo, f"public/{name}", "secret")
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file(f"public/{name}", root=repo)
    assert name not in pk.read_file("public", root=repo)


@pytest.mark.parametrize("path", [
    "public/actions-runner.old/.credentials_rsaparams",
    "public/proxy/generated.bak/postgres_password",
    "public/proxy/letsencrypt.bak/accounts/x/private_key.json"])
def test_read_file_refuses_secrets_in_a_copied_folder(repo, path):
    """[Unhappy]"""
    write(repo, path, "secret")
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file(path, root=repo)


def test_read_file_repo_folder_name(tmp_path):
    """[Edge] the repo folder has the name of a refused folder, repo_status shows this path"""
    root = str(tmp_path / "log")
    write(root, "public/a.txt", "text")
    assert "public" in pk.read_file(root, root=root)


def test_read_file_allows_a_module_named_settings(repo):
    """[Edge] test code is not a settings.json"""
    write(repo, "public/prism/scripts/mine/settings.py", "LIMIT = 5\n")
    assert "LIMIT = 5" in pk.read_file("public/prism/scripts/mine/settings.py", root=repo)


def test_read_file_refuses_link_with_a_secret_name(repo):
    """[Unhappy] public/settings.json is a link to the settings of this station"""
    target = write(repo, "deploy/station1.json",
                   '{"site_key": "0123456789abcdefXYZ", "use_https": true}')
    write(repo, "public/cert.pem", "x")
    write(repo, "public/key.pem", "x")
    link = os.path.join(repo, "public", "settings.json")
    os.remove(link)
    os.symlink(target, link)
    for path in ("public/settings.json", link, "public/prism/../settings.json",
                 "public/settings.json/"):
        with pytest.raises(pk.KnowledgeError, match="not readable") as e:
            pk.read_file(path, root=repo)
        assert "station1" not in str(e.value)
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file("deploy/station1.json", root=repo)
    out = pk.check_settings(root=repo)
    assert "checked as prism" in out
    assert "station1" not in out
    assert "ERROR" not in out  # cert.pem and key.pem are beside the link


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


def test_repo_path_with_symlink(repo, tmp_path_factory, monkeypatch):
    """[Edge] the repo is reached through a link, e.g. ~/git is on a data disk"""
    link = str(tmp_path_factory.mktemp("home") / "git")
    os.symlink(repo, link, target_is_directory=True)
    monkeypatch.setenv(pk.REPO_ENV, link)
    rel = "docs/source/_deployment.rst"
    assert f"# {rel} lines" in pk.read_file(rel)
    assert f"# {rel} lines" in pk.read_file(os.path.join(link, rel))  # a full path
    assert pk.read_file(rel, root=link)
    with pytest.raises(pk.KnowledgeError, match="outside"):
        pk.read_file("../x")
    with pytest.raises(pk.KnowledgeError, match="not readable"):
        pk.read_file("public/settings.json")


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


@pytest.mark.parametrize("rel", ["mine/id_label_0.scr", "mine/P1.keypad_0.scr",
                                 "id_tag/id_tag_0.scr"])
def test_script_named_like_a_secret(repo, rel):
    """[Edge] the script names are up to the customer"""
    os.remove(os.path.join(repo, "public/prism/scripts/mine/tst_0.scr"))
    path = f"public/prism/scripts/{rel}"
    write(repo, path, SCRIPT)
    assert f"- {path}\n    product: widget, items: 2" in pk.list_scripts(root=repo)
    assert "errors" in pk.lint_script(path, root=repo)
    assert '"product": "widget"' in pk.read_file(path, root=repo)


@pytest.mark.parametrize("script", ["{ nope", BOM + "{}"])
def test_list_scripts_bad_json(repo, script):
    """[Unhappy] Prism does not load a script with a byte order mark"""
    write(repo, "public/prism/scripts/mine/bad.scr", script)
    assert "bad.scr: cannot parse" in pk.list_scripts(root=repo)


@pytest.mark.parametrize("script", [
    "[]", '{"config": null}', '{"config": {"drivers": [[]]}}', '{"config": {"drivers": [{}]}}',
    '{"tests": null}', '{"info": null}', '{"subs": []}',
])
def test_list_scripts_malformed(repo, script):
    """[Unhappy] valid JSON with an unfinished section, the other scripts are still listed"""
    write(repo, "public/prism/scripts/mine/bad.scr", script)
    out = pk.list_scripts(root=repo)
    assert "- public/prism/scripts/mine/bad.scr: malformed, run lint_script on it" in out
    assert "product: widget, items: 2" in out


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
    ('{"demo": false}', "ERROR site_key is not set"),
    ('{"demo": false, "site_key": "demo-site-key-change-me"}',
     "ERROR site_key is the demo value"),
    ('{"site_key": "short"}', "at least 16"),
    ('{"prism_lente_pw": "x"}', "INFO prism_lente_pw: no longer used"),
    ('{"lente_lente_pw": "x"}', "INFO lente_lente_pw: no longer used"),
    ('{"rest_api_token": "short"}', "ERROR rest_api_token must be at least 16"),
    ('{"manifest_pw": "x"}', "INFO manifest_pw: no longer used"),
    ('{"use_https": true}', "ERROR use_https is on but cert.pem"),
    ('{"postgres": {}, "result_server_url": "http://x"}', "INFO result_server_url is set, enrol"),
    ('{"postgres": null}', "ERROR postgres.resultbasekeysv1 (user, pw, ip) is not set"),
    ('{"postgres": {"resultbasekeysv1": "x"}}', "ERROR postgres.resultbasekeysv1"),
])
def test_check_settings_problems(repo, settings, expect):
    """[Unhappy]"""
    write(repo, "public/settings.json", settings)
    assert expect in pk.check_settings(root=repo)


def test_check_settings_demo_allows_examples(repo):
    """[Edge] the demo values are accepted with demo on, with a warning about demo"""
    write(repo, "public/settings.json",
          '{"demo": true, "site_key": "demo-site-key-change-me"}')
    out = pk.check_settings(root=repo)
    assert "ERROR" not in out
    assert 'WARN "demo": true' in out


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


def test_python_api_syntax_error(repo):
    """[Unhappy] the model sees which file to fix"""
    write(repo, "public/prism/scripts/mine/tst.py", "x = 1\ndef f(:\n")
    with pytest.raises(pk.KnowledgeError, match="mine/tst.py: not valid Python: .*line 2"):
        pk.python_api("public/prism/scripts/mine/tst.py", root=repo)


def test_python_api_byte_order_mark(repo):
    """[Edge] Python runs a file with a byte order mark"""
    write(repo, "public/prism/scripts/mine/tst.py", BOM + "class tst:\n    pass\n")
    assert "class tst:" in pk.python_api("public/prism/scripts/mine/tst.py", root=repo)


def test_python_api_folder(repo):
    """[Unhappy] the model sees which path can't be read"""
    with pytest.raises(pk.KnowledgeError, match="^mine: "):
        pk.python_api("public/prism/scripts/mine", root=repo)


def test_python_api_constants(repo):
    out = pk.python_api("result_api", root=repo)
    assert "PASS = 'PASS'" in out


def test_repo_status_without_sistemi_remote(repo):
    """[Edge] a repo that is not a git repo, or has no sistemicorp remote"""
    out = pk.repo_status(root=repo)
    assert "No remote points to sistemicorp/scripts" in out


def test_strip_credentials():
    assert pk._strip_credentials("https://user:tok@github.com/a/b") == "https://github.com/a/b"
