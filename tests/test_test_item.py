"""Tests for core/test_item.py (the prism_dev copy).

Run from the scripts repo root: python -m pytest tests
"""
import pytest

from core.test_item import TestItem as Item  # not collected by pytest under this name

BUTTONS = [{"value": "one"}, {"value": "two"}]
TIMEOUT = {"success": False, "button": None, "err": "Timeout"}


@pytest.mark.parametrize("typed, expect", [
    ("1", {"success": True, "button": 1, "err": None}),
    ("2", TIMEOUT),    # [Unhappy] no such button
    ("-1", TIMEOUT),   # [Unhappy]
    ("", TIMEOUT),     # [Unhappy] only Enter, was a ValueError that ended the run
    ("yes", TIMEOUT),  # [Unhappy] not a number
])
def test_input_button(monkeypatch, typed, expect):
    monkeypatch.setattr("builtins.input", lambda prompt: typed)
    assert Item(None, 0, None).input_button(BUTTONS) == expect
