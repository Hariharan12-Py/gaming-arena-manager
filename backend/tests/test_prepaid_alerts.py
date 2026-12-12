"""Pure deterministic prepaid warning threshold checks."""

import pytest

from app.services.prepaid_alerts import calculate_prepaid_time_state


@pytest.mark.parametrize(
    ("remaining", "state", "level"),
    [
        (301, "NORMAL", "NONE"),
        (300, "EXPIRING_SOON", "FIVE_MINUTES"),
        (61, "EXPIRING_SOON", "FIVE_MINUTES"),
        (60, "EXPIRING_SOON", "ONE_MINUTE"),
        (1, "EXPIRING_SOON", "ONE_MINUTE"),
        (0, "EXPIRED", "EXPIRED"),
        (-60, "EXPIRED", "EXPIRED"),
    ],
)
def test_active_alert_boundaries(remaining, state, level):
    result = calculate_prepaid_time_state(3600, 3600 - remaining, "ACTIVE")
    assert result.raw_remaining_seconds == remaining
    assert result.remaining_seconds == max(remaining, 0)
    assert result.overtime_seconds == max(-remaining, 0)
    assert result.alert_state == state
    assert result.warning_level == level
    assert result.expired == (remaining <= 0)


@pytest.mark.parametrize("remaining", [120, 0, -90])
def test_paused_sessions_do_not_sound_alerts(remaining):
    result = calculate_prepaid_time_state(3600, 3600 - remaining, "PAUSED")
    assert result.alert_state == "NONE"
    assert result.warning_level == "NONE"
    assert result.expired == (remaining <= 0)


def test_extension_absorbs_overrun():
    before = calculate_prepaid_time_state(1800, 2400, "ACTIVE")
    after = calculate_prepaid_time_state(3600, 2400, "ACTIVE")
    assert before.overtime_seconds == 600
    assert before.remaining_seconds == 0
    assert after.overtime_seconds == 0
    assert after.remaining_seconds == 1200
    assert after.alert_state == "NORMAL"


@pytest.mark.parametrize(("purchased", "consumed"), [(-1, 0), (3600, -1)])
def test_invalid_negative_durations_rejected(purchased, consumed):
    with pytest.raises(ValueError):
        calculate_prepaid_time_state(purchased, consumed, "ACTIVE")
