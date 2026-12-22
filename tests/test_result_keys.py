"""Tests for public/prism/ResultBaseKeysV1.py add_key(), blob() and measurement() limits
and fail=, and the result record in core/resultBaseClass.py.

Run from the scripts repo root: python -m pytest tests
"""
import json

import pytest

from public.prism.api import ResultAPI
from public.prism.ResultBaseKeysV1 import ResultBaseKeysV1

KEY_NAME = "sn"
MEAS_VALUE_MAX_LEN = 128  # Lente measurement.value column


def make_record():
    r = ResultBaseKeysV1(0, script_filename="test.scr")
    r._item = {"name": "tst00xx.TST000", "measurements": [], "fail_msg": {}}
    return r


def test_add_key_at_limit():
    r = make_record()
    value = "x" * (ResultBaseKeysV1.KEY_MAX_LEN - len(KEY_NAME) - 1)
    assert r.add_key(KEY_NAME, value, slot=0)
    assert len(r.get_keys()["key0"]) == ResultBaseKeysV1.KEY_MAX_LEN


def test_add_key_too_long():
    # [Unhappy] scripts#62: a key longer than the Lente column fails on the station
    r = make_record()
    value = "x" * (ResultBaseKeysV1.KEY_MAX_LEN - len(KEY_NAME))
    assert not r.add_key(KEY_NAME, value, slot=0)
    assert not r.add_key(KEY_NAME, value)
    assert r.get_keys() == {}


def test_add_key_next_slot():
    r = make_record()
    assert r.add_key("a", 1)
    assert r.add_key("b", 2)
    assert r.get_keys() == {"key0": "a:1", "key1": "b:2"}


def test_add_key_slot_out_of_range():
    # [Edge] negative and past-the-end slots are refused
    r = make_record()
    assert not r.add_key(KEY_NAME, "1", slot=-1)
    assert not r.add_key(KEY_NAME, "1", slot=ResultBaseKeysV1.MAX_KEYS)
    assert r.get_keys() == {}


def test_add_key_slots_full():
    # [Unhappy]
    r = make_record()
    for i in range(ResultBaseKeysV1.MAX_KEYS):
        assert r.add_key(f"k{i}", i)
    assert not r.add_key("extra", 1)


def test_measurement_string_too_long():
    # [Unhappy] scripts#62: string values are already checked against the column size
    r = make_record()
    success, result, _ = r.measurement("ver", "v" * (MEAS_VALUE_MAX_LEN + 1),
                                       ResultAPI.UNIT_STRING)
    assert not success
    assert result == ResultAPI.RECORD_RESULT_INTERNAL_ERROR
    success, result, _ = r.measurement("ver", "v" * MEAS_VALUE_MAX_LEN, ResultAPI.UNIT_STRING)
    assert success and result == ResultAPI.RECORD_RESULT_PASS


FAIL_ENTRY = {"fid": "TST000-0", "msg": "3V_OUT low: check U7 R49"}


def test_measurement_fail_entry_recorded_on_fail():
    # scripts#66: fail= attaches the script fail entry when the measurement fails
    r = make_record()
    success, result, _ = r.measurement("v3", 2.1, ResultAPI.UNIT_VOLTS, 3.0, 3.6, fail=FAIL_ENTRY)
    assert success
    assert result == ResultAPI.RECORD_RESULT_FAIL
    assert r.record_item_get()["fail_msg"] == FAIL_ENTRY


def test_measurement_fail_entry_not_recorded_on_pass():
    r = make_record()
    success, result, _ = r.measurement("v3", 3.3, ResultAPI.UNIT_VOLTS, 3.0, 3.6, fail=FAIL_ENTRY)
    assert success
    assert result == ResultAPI.RECORD_RESULT_PASS
    assert r.record_item_get()["fail_msg"] == {}


def test_measurement_fail_entry_with_bool_and_force_fail():
    # [Edge] boolean check and force_fail use the same rule
    r = make_record()
    _, result, _ = r.measurement("dsr_off", False, ResultAPI.UNIT_BOOLEAN, fail=FAIL_ENTRY)
    assert result == ResultAPI.RECORD_RESULT_FAIL
    assert r.record_item_get()["fail_msg"] == FAIL_ENTRY

    r = make_record()
    _, result, _ = r.measurement("ver", "1.0", ResultAPI.UNIT_STRING, force_fail=True,
                                 fail=FAIL_ENTRY)
    assert result == ResultAPI.RECORD_RESULT_FAIL
    assert r.record_item_get()["fail_msg"] == FAIL_ENTRY


def test_measurement_fail_entry_not_a_dict():
    # [Unhappy] passing the index instead of ctx.item.fail[i] is an authoring error
    r = make_record()
    success, result, _ = r.measurement("v3", 2.1, ResultAPI.UNIT_VOLTS, 3.0, 3.6, fail=0)
    assert not success
    assert result == ResultAPI.RECORD_RESULT_INTERNAL_ERROR
    assert r.record_item_get()["measurements"] == []


def test_measurement_one_sided_max():
    # scripts#67: a float with max only checks max, min is stored as None
    r = make_record()
    success, result, bullet = r.measurement("v_off", 12.0, ResultAPI.UNIT_MILLIVOLTS, max=100)
    assert success and result == ResultAPI.RECORD_RESULT_PASS
    m = r.record_item_get()["measurements"][-1]
    assert m["min"] is None and m["max"] == "100" and m["value"] == "12"
    assert bullet == "v_off: 12 <= 100 milliVolts :: PASS"

    success, result, _ = r.measurement("v_off2", 150.0, ResultAPI.UNIT_MILLIVOLTS, max=100)
    assert success and result == ResultAPI.RECORD_RESULT_FAIL


def test_measurement_one_sided_min():
    r = make_record()
    success, result, bullet = r.measurement("ratio", 0.98, ResultAPI.UNIT_FLOAT, min=0.97)
    assert success and result == ResultAPI.RECORD_RESULT_PASS
    m = r.record_item_get()["measurements"][-1]
    assert m["min"] == "0.97" and m["max"] is None
    assert bullet == "ratio: 0.97 <= 0.98 Float :: PASS"

    _, result, _ = r.measurement("ratio2", 0.9, ResultAPI.UNIT_FLOAT, min=0.97)
    assert result == ResultAPI.RECORD_RESULT_FAIL


def test_measurement_one_sided_int():
    # [Edge] an error count with max only; the limit itself passes
    r = make_record()
    _, result, _ = r.measurement("errors", 0, ResultAPI.UNIT_INT, max=0)
    assert result == ResultAPI.RECORD_RESULT_PASS
    _, result, _ = r.measurement("errors2", 1, ResultAPI.UNIT_INT, max=0, fail=FAIL_ENTRY)
    assert result == ResultAPI.RECORD_RESULT_FAIL
    assert r.record_item_get()["fail_msg"] == FAIL_ENTRY


def test_measurement_one_sided_force_fail_and_types():
    r = make_record()
    _, result, _ = r.measurement("i", 1.0, ResultAPI.UNIT_MILLIAMPS, max=5, force_fail=True)
    assert result == ResultAPI.RECORD_RESULT_FAIL
    # [Unhappy] a str value with a limit is still a type mismatch
    success, result, _ = r.measurement("n", "3", ResultAPI.UNIT_STRING, max=5.0)
    assert not success and result == ResultAPI.RECORD_RESULT_INTERNAL_ERROR


def test_measurement_int_value_float_limits():
    # [Edge] a reading of 0.0 that a JSON encoder sent as 0 is checked as a float
    r = make_record()
    success, result, bullet = r.measurement("ima", 0, ResultAPI.UNIT_MILLIAMPS, 5.0, 50.0)
    assert success and result == ResultAPI.RECORD_RESULT_FAIL
    m = r.record_item_get()["measurements"][-1]
    assert (m["min"], m["value"], m["max"]) == ("5", "0", "50")
    assert bullet == "ima: 5 <= 0 <= 50 milliAmps :: FAIL"

    success, result, _ = r.measurement("ima2", 10, ResultAPI.UNIT_MILLIAMPS, max=50.0)
    assert success and result == ResultAPI.RECORD_RESULT_PASS
    # int limits with an int value stay an int check
    success, result, _ = r.measurement("n", 3, ResultAPI.UNIT_INT, max=5)
    assert success and result == ResultAPI.RECORD_RESULT_PASS


def test_measurement_bool_value_float_limits():
    # [Unhappy] a bool is not promoted, a bool with limits is a type mismatch
    r = make_record()
    success, result, _ = r.measurement("b", True, ResultAPI.UNIT_BOOLEAN, max=5.0)
    assert not success and result == ResultAPI.RECORD_RESULT_INTERNAL_ERROR


def test_measurement_two_sided_unchanged():
    r = make_record()
    _, result, bullet = r.measurement("v3", 3.3, ResultAPI.UNIT_VOLTS, 3.0, 3.6)
    assert result == ResultAPI.RECORD_RESULT_PASS
    assert bullet == "v3: 3 <= 3.3 <= 3.6 Volts :: PASS"


def test_blob_own_name_is_not_stored(caplog):
    # [Unhappy] a "name" key in the blob does not replace the checked name, the key order is kept
    r = make_record()
    r.record_item_create("public.prism.scripts.tst00xx.TST000")
    blob = {**ResultAPI.BLOB_UNKNOWN, "name": "wave"}
    assert r.blob("a", blob) == (True, None)
    assert r.blob("a", blob) == (False, "Duplicate blob name tst00xx.TST000.a")
    stored = r.record_item_get()["blobs"]
    assert [b["name"] for b in stored] == ["tst00xx.TST000.a"]
    assert list(stored[0]) == ["name", "type", "data"]
    assert "its own name wave is not stored" in caplog.text
    assert blob["name"] == "wave"  # the caller's dict is not changed


def test_blobs_with_the_same_name_are_refused():
    # [Unhappy] also when their own "name" keys differ, those are not stored
    r = make_record()
    r.record_item_create("tst00xx.TST000")
    assert r.blob("a", {**ResultAPI.BLOB_UNKNOWN, "name": "ch1"}) == (True, None)
    success, msg = r.blob("a", {**ResultAPI.BLOB_UNKNOWN, "name": "ch2"})
    assert not success and "Duplicate blob name" in msg


def test_blob_without_own_name(caplog):
    r = make_record()
    r.record_item_create("tst00xx.TST000")
    assert r.blob("a", ResultAPI.BLOB_UNKNOWN) == (True, None)
    assert r.record_item_get()["blobs"] == [
        {"name": "tst00xx.TST000.a", **ResultAPI.BLOB_UNKNOWN}]
    assert "is not stored" not in caplog.text


# ---- result record (core/resultBaseClass.py) ----------------------------------------------

def record_items(r, results):
    """ record one item per result, as the runner does """
    for i, result in enumerate(results):
        r.record_item_create("TST{:03}".format(i))
        r.record_test_set_result(result)
        r.record_item_end()


@pytest.mark.parametrize("results, meta", [
    ([ResultAPI.RECORD_RESULT_PASS, ResultAPI.RECORD_RESULT_SKIP], ResultAPI.RECORD_RESULT_PASS),
    ([ResultAPI.RECORD_RESULT_SKIP], ResultAPI.RECORD_RESULT_SKIP),
    ([ResultAPI.RECORD_RESULT_SKIP, ResultAPI.RECORD_RESULT_PASS], ResultAPI.RECORD_RESULT_PASS),
    ([ResultAPI.RECORD_RESULT_FAIL, ResultAPI.RECORD_RESULT_PASS], ResultAPI.RECORD_RESULT_FAIL),
    # an equipment error or timeout is kept, a later passing item does not clear it
    ([ResultAPI.RECORD_RESULT_INTERNAL_ERROR, ResultAPI.RECORD_RESULT_PASS],
     ResultAPI.RECORD_RESULT_INTERNAL_ERROR),
    ([ResultAPI.RECORD_RESULT_TIMEOUT, ResultAPI.RECORD_RESULT_FAIL],
     ResultAPI.RECORD_RESULT_TIMEOUT),
])
def test_meta_result_while_running(results, meta):
    r = ResultBaseKeysV1(0, script_filename="test.scr")
    record_items(r, results)
    assert r.record_meta_get_result() == meta


@pytest.mark.parametrize("results, meta", [
    ([ResultAPI.RECORD_RESULT_PASS, ResultAPI.RECORD_RESULT_SKIP,
      ResultAPI.RECORD_RESULT_DISABLED], ResultAPI.RECORD_RESULT_PASS),
    ([ResultAPI.RECORD_RESULT_PASS, ResultAPI.RECORD_RESULT_INCOMPLETE],
     ResultAPI.RECORD_RESULT_FAIL),
    ([ResultAPI.RECORD_RESULT_PASS, "NOT_A_RESULT"], ResultAPI.RECORD_RESULT_FAIL),
    # [Edge] no items recorded is not a PASS
    ([], ResultAPI.RECORD_RESULT_FAIL),
])
def test_meta_fini(results, meta):
    r = ResultBaseKeysV1(0, script_filename="test.scr")
    r.record_record_meta_init()
    record_items(r, results)
    r.record_record_meta_fini()
    assert r.record_meta_get_result() == meta


def test_publish_keeps_ruid(tmp_path, monkeypatch):
    # the RUID read during the test (e.g. for a label) is the RUID of the saved record
    monkeypatch.chdir(tmp_path)
    r = ResultBaseKeysV1(0, script_filename="test.scr")
    ruid = r.get_ruid()
    assert r.record_publish() == "result_{}.json".format(ruid)
    assert r.get_ruid() == ruid
    with open("result_{}.json".format(ruid)) as f:
        assert json.load(f)["result"]["meta"]["ruid"] == ruid


def test_meta_duration():
    r = ResultBaseKeysV1(0, script_filename="test.scr")
    assert r.record_meta_get_duration() is None
    # [Edge] isoformat() has no fraction when the microseconds are 0
    r.record_record_meta_set({"start": "2026-01-02T03:04:05", "end": "2026-01-02T03:04:06.500000"})
    assert r.record_meta_get_duration() == 1.5
    r.record_record_meta_set({"end": ""})
    assert r.record_meta_get_duration() is None
