"""Tests for reading presence from an entity."""

from __future__ import annotations

from homeassistant.core import State
import pytest

from custom_components.smart_heating_schedule.presence import is_home


@pytest.mark.parametrize(
    ("entity_id", "state", "on_means_home", "expected"),
    [
        ("binary_sensor.presence", "on", True, True),
        ("binary_sensor.presence", "off", True, False),
        ("binary_sensor.vacation", "on", False, False),
        ("binary_sensor.vacation", "off", False, True),
        ("input_boolean.vacation", "on", False, False),
        ("input_boolean.vacation", "off", False, True),
        ("binary_sensor.vacation", "unavailable", False, None),
        # Other domains ignore the setting.
        ("person.peter", "home", False, True),
        ("zone.home", "0", False, False),
    ],
)
def test_is_home(entity_id: str, state: str, on_means_home: bool, expected: bool | None) -> None:
    assert is_home(State(entity_id, state), on_means_home=on_means_home) is expected
