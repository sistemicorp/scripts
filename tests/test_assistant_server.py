"""Tests for assistant/prism_assistant.py, the Prism Assistant MCP server.

Needs the mcp package (pip install -r assistant/requirements.txt), skipped without it.
The server is connected in-process with the MCP client.
"""
import asyncio
import os
import sys

import pytest

pytest.importorskip("mcp")
from mcp import Client  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "assistant"))
import prism_assistant  # noqa: E402

TOOLS = {"list_docs", "read_doc", "search_docs", "read_file", "list_scripts", "lint_script",
         "check_settings", "list_drivers", "python_api", "repo_status"}
PROMPTS = {"migrate_version", "write_test_script", "review_test_script", "migrate_test_code",
           "use_bond", "run_headless",
           "add_equipment", "plan_test_stages", "analyze_coverage",
           "plan_traceability", "plan_deployment", "setup_prism_computer"}


def run(coro_fn):
    async def main():
        async with Client(prism_assistant.create_server()) as client:
            return await coro_fn(client)
    return asyncio.run(main())


def test_lists_tools_and_prompts():
    async def go(c):
        return await c.list_tools(), await c.list_prompts()
    tools, prompts = run(go)
    assert {t.name for t in tools.tools} == TOOLS
    assert {p.name for p in prompts.prompts} == PROMPTS


def test_call_lint_tool():
    async def go(c):
        return await c.call_tool("lint_script",
                                 {"path": "public/prism/scripts/example/prod_v0/prod_1.scr"})
    r = run(go)
    assert not r.is_error
    assert "0 errors" in r.content[0].text


def test_refused_file_gives_reason():
    """[Unhappy] the model sees why a file is refused"""
    async def go(c):
        return await c.call_tool("read_file", {"path": "public/settings.json"})
    r = run(go)
    assert r.is_error
    assert "not readable by the assistant" in r.content[0].text


def test_migrate_prompt_has_versions():
    async def go(c):
        return await c.get_prompt("migrate_version", {"from_version": "0.8", "to_version": "0.9"})
    text = run(go).messages[0].content.text
    assert "from version 0.8 to 0.9" in text
    assert "_version_history.rst" in text


def test_migrate_prompt_covers_deployment_and_fork():
    async def go(c):
        return await c.get_prompt("migrate_version", {})
    text = run(go).messages[0].content.text
    assert "lente_cloud.rst" in text
    assert "backup of the results database" in text
    assert "enrolment of every station" in text
    assert "SERVERSYNC" in text
    # lint alone does not find a broken merge
    assert "python -m pytest tests" in text
    assert "/master...HEAD -- public/prism/drivers" in text
    assert 'ref="<Sistemi remote>/master"' in text  # the fork's docs are old before the merge


def test_read_doc_tool_takes_a_ref():
    async def go(c):
        return await c.call_tool("read_doc", {"path": "README.md", "ref": "HEAD"})
    r = run(go)
    assert not r.is_error
    assert "from HEAD" in r.content[0].text


def test_deploy_prompt_reads_install_and_cloud_docs():
    async def go(c):
        return await c.get_prompt("plan_deployment", {})
    text = run(go).messages[0].content.text
    assert "install_guide.rst" in text
    assert "lente_cloud.rst" in text
    assert "Never\n   propose opening port 6595 or 5432 to the internet" in text


@pytest.mark.parametrize("page, section", [
    ("lente_cloud.rst", "Upgrade a Cloud Lente"),
    ("lente_accounts.rst", "Forgotten Admin Password"),
    ("_deployment.rst", "Prism and Lente on One Computer"),
    ("_prodplan.rst", "Script Versions"),
    ("_prodplan.rst", "When The Code Changes"),
    ("_development.rst", "Run the Tests"),
    ("_development.rst", "Getting Updates From Sistemi"),
])
def test_sections_named_in_prompts_exist(page, section):
    async def go(c):
        return await c.call_tool("read_doc", {"path": f"docs/source/{page}", "section": section})
    assert not run(go).is_error


def test_forgotten_password_in_instructions():
    assert "Forgotten Admin Password" in prism_assistant.INSTRUCTIONS
    assert "--reset" in prism_assistant.INSTRUCTIONS
    assert "Never suggest deleting or editing users.sqlite" in prism_assistant.INSTRUCTIONS
    assert "./prism.sh admin --reset" in prism_assistant.INSTRUCTIONS


def test_one_computer_in_instructions_and_prompts():
    assert "Prism and Lente on One Computer" in prism_assistant.INSTRUCTIONS
    assert "Never\n  start both from one folder" in prism_assistant.INSTRUCTIONS
    for name in ("plan_deployment", "setup_prism_computer"):
        async def go(c, name=name):
            return await c.get_prompt(name, {})
        text = " ".join(run(go).messages[0].content.text.split())
        assert "Prism and Lente on One Computer" in text


def test_one_computer_development_and_lente_below_another():
    assert "~/git/scripts-dev" in prism_assistant.INSTRUCTIONS
    assert "~/lente/public" in prism_assistant.INSTRUCTIONS


def test_partial_clone_in_instructions():
    """A partial clone by default, but not for the mirror, and never a shallow one"""
    assert "git clone --filter=blob:none" in prism_assistant.INSTRUCTIONS
    assert "Never use --depth" in prism_assistant.INSTRUCTIONS
    assert "full clone, without --filter, for the `--bare`" in prism_assistant.INSTRUCTIONS


def test_check_settings_tool_compares(tmp_path):
    paths = []
    for name in ("prism", "lente"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "settings.json").write_text('{"site_key": "a-site-key-of-24-letters"}')
        paths.append(str(folder / "settings.json"))

    async def go(c):
        return await c.call_tool("check_settings", {"path": paths[0], "compare_with": paths[1]})
    assert "OK site_key is the same" in run(go).content[0].text


def test_search_finds_the_one_computer_section():
    async def go(c):
        return await c.call_tool("search_docs",
                                 {"query": "run Prism and Lente on the same computer"})
    assert "[Prism and Lente on One Computer]" in run(go).content[0].text


def test_add_equipment_prompt_reads_drivers_doc():
    async def go(c):
        return await c.get_prompt("add_equipment", {"equipment": "a power supply"})
    text = run(go).messages[0].content.text
    assert "add a power supply to my test jig" in text
    assert "prism_drivers.rst" in text
    assert "UNIT_STRING" in text  # equipment serial number is recorded


def test_analyze_coverage_prompt_reads_coverage_doc():
    async def go(c):
        return await c.get_prompt("analyze_coverage", {"board": "the main board"})
    text = run(go).messages[0].content.text
    assert "test coverage of the main board" in text
    assert "_coverage.rst" in text
    assert "test points to add" in text
    assert "Pin Budget" in text


def test_key_slot_table_in_instructions_and_prompts():
    assert "Key Slot Plan" in prism_assistant.INSTRUCTIONS
    for name in ("write_test_script", "plan_traceability"):
        async def go(c, name=name):
            return await c.get_prompt(name, {})
        assert "key slot table" in run(go).messages[0].content.text


def test_pogo_board_template_in_instructions_and_prompts():
    assert "a5800-BONDPogo" in prism_assistant.INSTRUCTIONS
    assert "a4402-SCH_05.pdf" in prism_assistant.INSTRUCTIONS
    for name in ("use_bond", "analyze_coverage"):
        async def go(c, name=name):
            return await c.get_prompt(name, {})
        assert "Designing the Pogo Board" in run(go).messages[0].content.text


def test_adc_source_impedance_in_instructions_and_prompts():
    assert "must be less than 10k" in prism_assistant.INSTRUCTIONS
    assert "ADC Source Impedance" in prism_assistant.INSTRUCTIONS
    for name in ("use_bond", "analyze_coverage"):
        async def go(c, name=name):
            return await c.get_prompt(name, {})
        assert "voltage buffer" in run(go).messages[0].content.text


def test_headless_in_instructions_and_prompts():
    assert "prism_headless.rst" in prism_assistant.INSTRUCTIONS
    # [Edge] the GUI stays the choice when there is an operator
    assert "Don't suggest it when an operator" in prism_assistant.INSTRUCTIONS
    for name in ("run_headless", "write_test_script", "plan_deployment"):
        async def go(c, name=name):
            return await c.get_prompt(name, {})
        assert "prism_headless.rst" in run(go).messages[0].content.text


def test_script_prompts_read_script_design():
    async def go(c):
        return (await c.get_prompt("write_test_script", {"product": "P1", "stage": "T01"}),
                await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"}))
    for r in run(go):
        assert "Script Design" in r.messages[0].content.text


def test_script_version_rule_reaches_the_client():
    async def go(c):
        return c.instructions
    text = " ".join(run(go).split())
    assert "propose a new script version before changing it" in text
    assert "still in development is changed in place" in text
    assert "_prodplan.rst Script Versions" in text


def test_flat_test_code_rules():
    assert "inheriting only from TestItem" in prism_assistant.INSTRUCTIONS
    assert "ResultAPI.UNIT_*" in prism_assistant.INSTRUCTIONS

    async def go(c):
        return (await c.get_prompt("write_test_script", {"product": "P1", "stage": "T01"}),
                await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"}))
    for r in run(go):
        text = r.messages[0].content.text
        assert "public/prism/scripts/example" in text
        assert "unit map" in text


def test_fail_msg_rules():
    assert "at most 64" in prism_assistant.INSTRUCTIONS
    assert "fail=ctx.item.fail[i]" in prism_assistant.INSTRUCTIONS

    async def go(c):
        return (await c.get_prompt("write_test_script", {"product": "P1", "stage": "T01"}),
                await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"}),
                await c.get_prompt("migrate_test_code", {}))
    for r in run(go):
        assert "fail=" in r.messages[0].content.text


def test_boolean_and_fork_rules():
    assert "ResultAPI.UNIT_BOOLEAN" in prism_assistant.INSTRUCTIONS
    assert "never keep them in another repo" in prism_assistant.INSTRUCTIONS
    assert "placeholder measurements" in prism_assistant.INSTRUCTIONS

    async def go(c):
        return (await c.get_prompt("write_test_script", {"product": "P1", "stage": "T01"}),
                await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"}))
    for r in run(go):
        text = r.messages[0].content.text
        assert "UNIT_BOOLEAN" in text
        assert "log_bullet()" in text
        assert "placeholder" in text


def test_expect_rules():
    assert "self.expect()" in prism_assistant.INSTRUCTIONS
    assert "migrate_test_code" in prism_assistant.INSTRUCTIONS

    async def go(c):
        return (await c.get_prompt("write_test_script", {"product": "P1", "stage": "T01"}),
                await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"}),
                await c.get_prompt("use_bond", {"product": "P1"}),
                await c.get_prompt("migrate_version", {}))
    for r in run(go):
        assert "self.expect()" in r.messages[0].content.text


def test_dut_command_rules():
    assert "DUT Command Errors" in prism_assistant.INSTRUCTIONS
    assert 'result["error"]' in prism_assistant.INSTRUCTIONS
    assert "never for a test result" in prism_assistant.INSTRUCTIONS

    async def go(c):
        return (await c.get_prompt("write_test_script", {"product": "P1", "stage": "T01"}),
                await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"}),
                await c.get_prompt("migrate_test_code", {"path": "public/prism/scripts"}))
    for r in run(go):
        text = r.messages[0].content.text
        assert "DUT" in text
        assert "fault on the board" in text
    migrate = run(go)[2].messages[0].content.text
    assert '"result": {..., "error": ...}' in migrate
    assert 'r["result"]["value"]' in migrate


def test_one_sided_limit_rules():
    assert "one sided" in prism_assistant.INSTRUCTIONS
    assert "max=ctx.item.max" in prism_assistant.INSTRUCTIONS

    async def go(c):
        return await c.get_prompt("review_test_script", {"script": "P1/P1_T01.scr"})
    assert "made-up second limit" in run(go).messages[0].content.text


def test_migrate_test_code_prompt():
    async def go(c):
        return await c.get_prompt("migrate_test_code", {"path": "public/prism/scripts/ow"})
    text = run(go).messages[0].content.text
    assert "public/prism/scripts/ow" in text
    assert "Test Equipment Errors" in text
    assert "with self.shared_lock" in text
    assert "ask me before writing" in text
