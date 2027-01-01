"""Tests for the prism_dev.py runner: fail_fast, items that don't end, exceptions,
jig_reset/close at the end of a run, exit codes, and the prism_result_scan.py and
prism_subs.py helpers it uses.

Run from the scripts repo root: python -m pytest tests
No hardware: the test items and the driver are fakes installed in sys.modules.
"""
import json
import os
import sys
import types

import pytest

import prism_dev
import prism_result_scan
from core import test_item
from core.shared_state import SharedState
from prism_subs import find_sub_items_replace
from public.prism.api import ResultAPI

MODULE = "fake_dev_items"
DRIVER_MODULE = "fake_dev_hwdrv"
DRIVER_TYPE = "FAKE_DEV"
PASS = ResultAPI.RECORD_RESULT_PASS
FAIL = ResultAPI.RECORD_RESULT_FAIL
SKIP = ResultAPI.RECORD_RESULT_SKIP
INC = ResultAPI.RECORD_RESULT_INCOMPLETE
IERR = ResultAPI.RECORD_RESULT_INTERNAL_ERROR


class fake_dev_items(test_item.TestItem):
    """ Each item method ends with the result in its script entry "result",
    "raise" raises that exception, "no_end" returns without item_end(),
    "raise_after_end" raises that exception after item_end() """
    ran = []

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)

    def __getattr__(self, name):
        if not name[:1].isupper():
            raise AttributeError(name)
        return lambda: self._run(name)

    def _run(self, name):
        ctx = self.item_start()
        self.ran.append(name)
        if "raise" in ctx.item:
            raise ctx.item["raise"]
        if ctx.item.get("no_end"):
            return
        self.item_end(ctx.item.get("result", PASS))
        if "raise_after_end" in ctx.item:
            raise ctx.item["raise_after_end"]


@pytest.fixture
def jig(monkeypatch, tmp_path):
    """ :return: dict with the driver calls, results are published in tmp_path """
    calls = []

    class HWDriver:
        def discover_channels(self):
            return 1, DRIVER_TYPE, [{"id": 0,
                                     "close": lambda: calls.append("close"),
                                     "jig_reset": lambda: calls.append("jig_reset")}]

    driver = types.ModuleType(DRIVER_MODULE)
    driver.HWDriver = HWDriver
    items = types.ModuleType(MODULE)
    items.fake_dev_items = fake_dev_items
    monkeypatch.setitem(sys.modules, DRIVER_MODULE, driver)
    monkeypatch.setitem(sys.modules, MODULE, items)
    monkeypatch.setattr(fake_dev_items, "ran", [])
    monkeypatch.chdir(tmp_path)
    return {"calls": calls}


def make_script(*modules, fail_fast=True):
    """ :param modules: per module, a list of items, each "<name>" or ("<name>", {fields}),
                        the last one is the teardown
    """
    tests = []
    for items in modules:
        _items = []
        for i in items:
            name, fields = (i, {}) if isinstance(i, str) else i
            _items.append({"id": name, "enable": True, **fields})
        tests.append({"module": MODULE, "options": {}, "items": _items})
    return {"info": {}, "config": {"fail_fast": fail_fast, "drivers": [DRIVER_MODULE]},
            "tests": tests}


def run(script):
    """ :return: ChanCon, result record items as [(name, result), ...] """
    con = prism_dev.ChanCon(0, script, SharedState(), "dev.scr")
    con.run()
    items = [(i["name"], i["result"]) for i in con.record.record_items_get()]
    return con, items


def test_skip_does_not_end_fail_fast_run(jig):
    # [Unhappy] a SKIP item no longer ends the run, a later FAIL item runs and fails the unit
    script = make_script(["A0", ("A1", {"result": SKIP}), ("A2", {"result": FAIL}),
                          "A3", "A9_TEARDOWN"])
    con, items = run(script)
    assert items == [("A0", PASS), ("A1", SKIP), ("A2", FAIL), ("A9_TEARDOWN", PASS),
                     ("A3", INC)]
    assert con.record.record_meta_get_result() == FAIL


def test_skip_only_passes(jig):
    script = make_script([("A0", {"result": SKIP}), "A9_TEARDOWN"])
    con, items = run(script)
    assert con.record.record_meta_get_result() == PASS


def test_internal_error_stops_later_modules(jig):
    # [Unhappy] a passing teardown does not clear an INTERNAL_ERROR, the next module is not run
    script = make_script([("A0", {"result": IERR}), "A1", "A9_TEARDOWN"],
                         ["B0", ("B1", {"enable": False}), "B9_TEARDOWN"])
    con, items = run(script)
    assert items == [("A0", IERR), ("A9_TEARDOWN", PASS),
                     ("A1", INC), ("B0", INC), ("B9_TEARDOWN", INC)]
    assert fake_dev_items.ran == ["A0", "A9_TEARDOWN"]
    assert con.record.record_meta_get_result() == FAIL


def test_no_fail_fast_runs_everything(jig):
    script = make_script([("A0", {"result": FAIL}), "A1", "A9_TEARDOWN"], ["B0", "B9_TEARDOWN"],
                         fail_fast=False)
    con, items = run(script)
    assert [i[1] for i in items] == [FAIL, PASS, PASS, PASS, PASS]
    assert con.record.record_meta_get_result() == FAIL


def test_disabled_module_is_not_run(jig):
    # [Unhappy] scripts#82: "enable": false in the options, the teardown does not run either
    script = make_script(["A0", "A9_TEARDOWN"], ["B0", "B9_TEARDOWN"], ["C0", "C9_TEARDOWN"])
    script["tests"][1]["options"] = {"enable": False}
    con, items = run(script)
    assert fake_dev_items.ran == ["A0", "A9_TEARDOWN", "C0", "C9_TEARDOWN"]
    assert [i[0] for i in items] == fake_dev_items.ran
    assert con.record.record_meta_get_result() == PASS


def test_disabled_module_is_not_recorded_after_fail_fast(jig):
    # [Edge] only modules that would have run are INC
    script = make_script([("A0", {"result": FAIL}), "A9_TEARDOWN"], ["B0", "B9_TEARDOWN"],
                         ["C0", "C9_TEARDOWN"])
    script["tests"][1]["options"] = {"enable": False}
    con, items = run(script)
    assert items == [("A0", FAIL), ("A9_TEARDOWN", PASS), ("C0", INC), ("C9_TEARDOWN", INC)]


def test_module_without_options_runs(jig):
    # [Edge] options is not required, by the linter or Prism
    script = make_script([("A0", {"result": FAIL}), "A9_TEARDOWN"], ["B0", "B9_TEARDOWN"])
    for test in script["tests"]:
        del test["options"]
    con, items = run(script)
    assert items == [("A0", FAIL), ("A9_TEARDOWN", PASS), ("B0", INC), ("B9_TEARDOWN", INC)]


@pytest.mark.parametrize("text, button", [("1", 1), ("2", None), ("-1", None), ("yes", None),
                                          ("", None)])
def test_input_button(monkeypatch, text, button):
    # [Unhappy] scripts#82: text that is not a button number is a timeout, not a crash
    monkeypatch.setattr("builtins.input", lambda prompt: text)
    item = test_item.TestItem(None, 0, None)
    response = item.input_button([{"value": "a"}, {"value": "b"}])
    assert response["success"] is (button is not None)
    assert response["button"] == button
    assert response["err"] == (None if button is not None else "Timeout")


def test_item_without_item_end_is_internal_error(jig):
    # [Unhappy] an item that returns without item_end() does not pass
    script = make_script([("A0", {"no_end": True}), "A9_TEARDOWN"], fail_fast=False)
    con, items = run(script)
    assert items == [("A0", IERR), ("A9_TEARDOWN", PASS)]
    assert con.record.record_meta_get_result() == FAIL


def test_item_end_empty_list_is_internal_error(jig):
    # [Unhappy] item_end([]) has no results, it is not a PASS
    script = make_script([("A0", {"result": []}), "A9_TEARDOWN"])
    con, items = run(script)
    assert items[0] == ("A0", IERR)
    assert con.record.record_meta_get_result() == FAIL


def test_item_end_list_first_non_pass(jig):
    script = make_script([("A0", {"result": [PASS, FAIL, PASS]}), "A9_TEARDOWN"])
    _, items = run(script)
    assert items[0] == ("A0", FAIL)


def test_no_items_recorded_fails(jig):
    # [Edge] a record without items is not a PASS
    script = make_script([("A9_TEARDOWN", {"enable": False})])
    con, items = run(script)
    assert items == []
    assert con.record.record_meta_get_result() == FAIL


def test_exception_runs_teardown_and_publishes(jig):
    # [Unhappy] an exception from test code still runs the teardown and writes the result
    script = make_script([("A0", {"raise": RuntimeError("bug")}), "A1", "A9_TEARDOWN"])
    con = prism_dev.ChanCon(0, script, SharedState(), "dev.scr")
    with pytest.raises(RuntimeError):
        con.run()
    items = [(i["name"], i["result"]) for i in con.record.record_items_get()]
    assert items == [("A0", IERR), ("A9_TEARDOWN", PASS)]
    ruid = con.record.get_ruid()
    with open("result_{}.json".format(ruid)) as f:
        assert json.load(f)["result"]["meta"]["result"] == FAIL


def published_meta_result(con):
    with open("result_{}.json".format(con.record.get_ruid())) as f:
        return json.load(f)["result"]["meta"]["result"]


def test_exception_between_modules_is_not_pass(jig):
    # [Unhappy] module A passes, module B can not be loaded: the run did not finish, the
    # published result is not a PASS though every recorded item passed
    script = make_script(["A0", "A9_TEARDOWN"], ["B0", "B9_TEARDOWN"])
    script["tests"][1]["module"] = "fake_dev_no_such_module"
    con = prism_dev.ChanCon(0, script, SharedState(), "dev.scr")
    with pytest.raises(ImportError):
        con.run()
    items = [(i["name"], i["result"]) for i in con.record.record_items_get()]
    assert items == [("A0", PASS), ("A9_TEARDOWN", PASS)]
    assert con.record.record_meta_get_result() == FAIL
    assert published_meta_result(con) == FAIL


@pytest.mark.parametrize("exc", [RuntimeError("bug"), KeyboardInterrupt()])
def test_exception_after_item_end_is_not_pass(jig, exc):
    # [Unhappy] an item raises after item_end(PASS), the teardown runs, the result is not PASS
    script = make_script([("A0", {"raise_after_end": exc}), "A1", "A9_TEARDOWN"])
    con = prism_dev.ChanCon(0, script, SharedState(), "dev.scr")
    with pytest.raises(type(exc)):
        con.run()
    assert fake_dev_items.ran == ["A0", "A9_TEARDOWN"]
    items = [(i["name"], i["result"]) for i in con.record.record_items_get()]
    assert items == [("A0", PASS), ("A9_TEARDOWN", PASS)]
    assert published_meta_result(con) == FAIL


def test_ctrl_c_runs_teardown_once(jig):
    # [Unhappy] Ctrl-C in the teardown does not run it again
    script = make_script(["A0", ("A9_TEARDOWN", {"raise": KeyboardInterrupt()})])
    con = prism_dev.ChanCon(0, script, SharedState(), "dev.scr")
    with pytest.raises(KeyboardInterrupt):
        con.run()
    assert fake_dev_items.ran == ["A0", "A9_TEARDOWN"]
    assert os.path.isfile("result_{}.json".format(con.record.get_ruid()))


def test_publish_keeps_ruid(jig):
    # the RUID read during the test (e.g. printed on a label) names the saved record
    con = prism_dev.ChanCon(0, make_script(["A9_TEARDOWN"]), SharedState(), "dev.scr")
    ruid = con.record.get_ruid()
    result_file = con.run()
    assert result_file == "result_{}.json".format(ruid)
    with open(result_file) as f:
        assert json.load(f)["result"]["meta"]["ruid"] == ruid


@pytest.mark.parametrize("modules, retcode", [
    ([["A9_TEARDOWN"]], 0),
    ([[("A0", {"result": FAIL}), "A9_TEARDOWN"]], 1),
])
def test_main_exit_code_and_jig_reset(jig, monkeypatch, modules, retcode):
    # the exit code follows the result, the jig is reset before the driver is closed
    script = make_script(*modules)
    monkeypatch.setattr(prism_dev, "setup_logging", lambda **kw: None)
    monkeypatch.setattr(prism_dev, "parse_args", lambda: {
        "script": "dev.scr", "lint": False, "result_scan": True})
    monkeypatch.setattr(prism_dev, "read_json_file_to_dict", lambda f: (True, script))
    monkeypatch.setattr(prism_dev, "script_validated", lambda s: True)
    assert prism_dev.main() == retcode
    assert jig["calls"] == ["jig_reset", "close"]


def test_main_closes_drivers_on_exception(jig, monkeypatch):
    # [Unhappy] the driver is reset and closed when the test code raises
    script = make_script([("A0", {"raise": RuntimeError("bug")}), "A9_TEARDOWN"])
    monkeypatch.setattr(prism_dev, "setup_logging", lambda **kw: None)
    monkeypatch.setattr(prism_dev, "parse_args", lambda: {
        "script": "dev.scr", "lint": False, "result_scan": False})
    monkeypatch.setattr(prism_dev, "read_json_file_to_dict", lambda f: (True, script))
    monkeypatch.setattr(prism_dev, "script_validated", lambda s: True)
    with pytest.raises(RuntimeError):
        prism_dev.main()
    assert jig["calls"] == ["jig_reset", "close"]


def test_close_drivers_continues_after_error():
    # [Unhappy] a jig_reset that raises does not stop the close
    calls = []

    def bad_reset():
        raise OSError("port gone")

    ss = SharedState()
    ss.add_drivers(DRIVER_TYPE, [{"id": 0, "jig_reset": bad_reset,
                                  "close": lambda: calls.append("close")}])
    ss.add_drivers("SHARED", [{"id": 0, "jig_reset": None,
                               "close": lambda: calls.append("shared")}], shared=True)
    prism_dev.close_drivers(ss)
    assert calls == ["close", "shared"]


def test_add_key_from_test_item(jig):
    # TestItem.add_key() adds to the record, like ctx.record.add_key()
    con = prism_dev.ChanCon(0, make_script(["A0"]), SharedState(), "dev.scr")
    item = fake_dev_items(con, 0, SharedState())
    assert item.add_key("sn", "123", slot=1)
    assert con.record.get_keys() == {"key1": "sn:123"}


# ---- prism_result_scan ------------------------------------------------------------------

def write_result(tmp_path, names):
    f = tmp_path / "result.json"
    items = [{"measurements": [{"name": n} for n in names]}]
    f.write_text(json.dumps({"result": {"items": items}}))
    return str(f)


def test_result_scan_ok(tmp_path, capsys):
    assert prism_result_scan.scan_result_file(write_result(tmp_path, ["a.x", "a.y"])) == 0


def test_result_scan_duplicates(tmp_path, capsys):
    # [Unhappy] duplicate measurement names are an error
    assert prism_result_scan.scan_result_file(write_result(tmp_path, ["a.x", "a.x"])) == 1
    assert "DUPLICATE" in capsys.readouterr().out


def test_result_scan_missing_file(tmp_path, capsys):
    # [Unhappy]
    assert prism_result_scan.scan_result_file(str(tmp_path / "nope.json")) == 1


def test_result_scan_main_exit_code(tmp_path, capsys, monkeypatch):
    f = write_result(tmp_path, ["a.x", "a.x"])
    monkeypatch.setattr(sys, "argv", ["prism_result_scan.py", "--result", f])
    assert prism_result_scan.main() == 1


# ---- prism_subs -------------------------------------------------------------------------

SUBS_SCRIPT = {"subs": {"Lot": {"type": "str"}, "LotNumber": {"type": "str"},
                        "Max": {"type": "num"}},
               "info": {"lot": "%%Lot", "lot_number": "%%LotNumber", "lots": "%%Lot/%%Lot"},
               "max": "%%Max"}


def subs(replacements):
    text = find_sub_items_replace(json.dumps(SUBS_SCRIPT), replacements)
    return None if text is None else json.loads(text)


def test_subs_whole_name_only():
    # [Edge] "%%Lot" does not replace the start of "%%LotNumber", in either order
    for order in [[{"Lot": "L1"}, {"LotNumber": "N2"}], [{"LotNumber": "N2"}, {"Lot": "L1"}]]:
        script = subs(order + [{"Max": "9"}])
        assert script["info"] == {"lot": "L1", "lot_number": "N2", "lots": "L1/L1"}
        assert script["max"] == 9


def test_subs_str_value_escaped():
    # [Edge] quotes and backslashes in a value stay in the string
    value = 'a "b" c:\\d'
    script = subs([{"Lot": value}, {"LotNumber": "x"}, {"Max": "1.5"}])
    assert script["info"]["lot"] == value
    assert script["max"] == 1.5


@pytest.mark.parametrize("value", ["abc", "", "true", "1,2"])
def test_subs_num_not_a_number(value):
    # [Unhappy] a num sub must be a number, not invalid JSON
    assert subs([{"Max": value}]) is None


def test_subs_invalid_script_text():
    # [Unhappy]
    assert find_sub_items_replace("{not json", [{"Lot": "1"}]) is None


def test_apply_sub_defaults_bad_num_default():
    # [Unhappy] a num sub default that is not a number fails, it does not crash
    script = {"subs": {"Max": {"type": "num", "default": "nine"}}, "max": "%%Max"}
    assert prism_dev.apply_sub_defaults(script) is None


def test_bullet_limit_matches_prism():
    """[Edge] prism_dev cut bullets at 50 characters, Prism at 60, a PASS went missing"""
    shown = []
    con = types.SimpleNamespace(log_bullet=lambda text, over: shown.append(text))
    item = test_item.TestItem(con, 0, None)
    bullet = "adc_cal_hdr_1: 2485 <= 2505 <= 2515 milliVolts :: PASS"
    item.log_bullet(bullet)
    item.log_bullet("x" * 70)
    assert shown == [bullet, "x" * 60]
    prism = os.path.join(os.path.dirname(__file__), "..", "..", "a08-prismNG", "core",
                         "test_item.py")
    if os.path.exists(prism):
        limit = test_item.TestItem.BULLET_TEXT_MAX_LENGTH
        with open(prism) as f:
            assert f"BULLET_TEXT_MAX_LENGTH = {limit}" in f.read()


# ---- --sub KEY=VALUE ---------------------------------------------------------------------------

SUB_SCRIPT = {"subs": {"BondName": {"type": "str", "widget": "textinput",
                                    "regex": "^[A-Z]{1,3}$"},
                       "Max": {"type": "num", "default": 2}},
              "info": {"lot": "%%BondName", "max": "%%Max"}}


def test_sub_value_replaces_default():
    import copy
    script = prism_dev.apply_sub_defaults(copy.deepcopy(SUB_SCRIPT), {"BondName": "AB", "Max": "5"})
    assert script["info"] == {"lot": "AB", "max": 5}


@pytest.mark.parametrize("values", [{"BondName": "abcd"}, {"Nope": "x"}])
def test_sub_value_bad_or_unknown(values):
    """[Unhappy] a --sub value the operator could not type in Prism, or a typo in its name"""
    import copy
    assert prism_dev.apply_sub_defaults(copy.deepcopy(SUB_SCRIPT), values) is None


@pytest.mark.parametrize("subs, expected", [
    ([], {}), (["A=1", "B=x=y"], {"A": "1", "B": "x=y"}), (["A"], None), (["=1"], None),
])
def test_parse_sub_values(subs, expected):
    assert prism_dev.parse_sub_values(subs) == expected


@pytest.mark.parametrize("problem, ci, warned", [
    ("the pre-commit hook is not installed", "", True),   # [Unhappy]
    ("the pre-commit hook is not installed", "true", False),  # [Edge] nobody commits in CI
    (None, "", False),
])
def test_lint_warns_of_missing_hook(monkeypatch, caplog, problem, ci, warned):
    """ The warning does not change the result of the lint """
    monkeypatch.setenv(prism_dev.CI_ENV, ci)
    monkeypatch.setattr(prism_dev, "hook_problem", lambda _root: problem)
    monkeypatch.setattr(prism_dev, "lint_script", lambda *_a, **_k: [])
    assert prism_dev.lint({}, subs_applied=True) is True
    assert ("pre-commit hook" in caplog.text) is warned
