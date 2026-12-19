"""Tests for core/shared_state.py (the prism_dev copy).

Run from the scripts repo root: python -m pytest tests
"""
from core.shared_state import SharedState

CHAN_TYPE = "FAKE"
SHARED_TYPE = "BLE_LISTENER"


def make_state():
    ss = SharedState()
    ss.add_drivers(CHAN_TYPE, [{"id": 0}, {"id": 1}])
    ss.add_drivers(SHARED_TYPE, [{"id": 0}], shared=True)
    return ss


def test_get_drivers_channel_includes_shared():
    # scripts#61: shared drivers are found by type from any channel, like Prism
    ss = make_state()
    drivers = ss.get_drivers(1, type=SHARED_TYPE)
    assert len(drivers) == 1 and drivers[0]["channel"] is None


def test_get_drivers_channel_any_type():
    ss = make_state()
    drivers = ss.get_drivers(0)
    assert sorted(d["type"] for d in drivers) == sorted([CHAN_TYPE, SHARED_TYPE])
    assert all(d["channel"] in [0, None] for d in drivers)


def test_get_drivers_none_is_shared_only():
    # [Edge] channel None returns only the shared drivers
    ss = make_state()
    drivers = ss.get_drivers(None)
    assert [d["type"] for d in drivers] == [SHARED_TYPE]


def test_get_drivers_unknown_type():
    # [Unhappy] no driver of that type installed
    assert make_state().get_drivers(0, type="NOPE") == []


def test_add_drivers_slot_zero_sorts_by_slot():
    # [Edge] slot 0 is a slot: drivers are sorted by slot, not by id
    ss = SharedState()
    # the first driver has slot 0, the id order is the reverse of the slot order
    ss.add_drivers(CHAN_TYPE, [{"id": "b", "slot": 0}, {"id": "a", "slot": 1}])
    assert [d["obj"]["id"] for d in ss.get_drivers(0)] == ["b"]
    assert [d["obj"]["id"] for d in ss.get_drivers(1)] == ["a"]


def test_add_drivers_some_without_slot_sorts_by_id():
    # [Unhappy] a slot on only some drivers falls back to the id order, the first driver
    # has a slot so it is not enough to look at the first one
    ss = SharedState()
    assert ss.add_drivers(CHAN_TYPE, [{"id": "b", "slot": 1}, {"id": "a"}])
    assert [d["obj"]["id"] for d in ss.get_drivers(0)] == ["a"]
    assert [d["obj"]["id"] for d in ss.get_drivers(1)] == ["b"]


def test_context_get_unknown_channel():
    # [Unhappy] a channel without a context is None, not a KeyError
    ss = make_state()
    assert ss.context_get(3) is None
    ss.context_store(3, {"x": 1})
    assert ss.context_get(3) == {"x": 1}
