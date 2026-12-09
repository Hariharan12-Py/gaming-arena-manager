"""Tests for the gaming-time calculator, independent of MySQL."""

from decimal import Decimal

import pytest

from app.services.billing import ChargeableSegment, calculate_gaming_charge


def segment(seconds: int, rate: str) -> ChargeableSegment:
    return ChargeableSegment(billable_seconds=seconds, hourly_rate=Decimal(rate))


def test_empty_session_has_zero_charge():
    charge = calculate_gaming_charge([])
    assert charge.total_billable_seconds == 0
    assert charge.amount == Decimal("0.00")


def test_one_hour_exact_rate():
    assert calculate_gaming_charge([segment(3600, "150")]).amount == Decimal("150.00")


def test_half_hour_exact_rate():
    assert calculate_gaming_charge([segment(1800, "120")]).amount == Decimal("60.00")


def test_two_rates_after_station_transfer():
    charge = calculate_gaming_charge([segment(1800, "120"), segment(900, "80")])
    assert charge.total_billable_seconds == 2700
    assert charge.amount == Decimal("80.00")


def test_split_intervals_do_not_add_extra_charge():
    charge = calculate_gaming_charge([segment(600, "120"), segment(600, "120")])
    assert charge.amount == Decimal("40.00")


def test_pause_is_excluded_when_only_active_seconds_are_passed():
    assert calculate_gaming_charge([segment(1200, "90")]).amount == Decimal("30.00")


def test_player_count_change_can_have_new_rate():
    assert calculate_gaming_charge([segment(1800, "100"), segment(1800, "180")]).amount == Decimal("140.00")


def test_zero_duration_costs_nothing():
    assert calculate_gaming_charge([segment(0, "300")]).amount == Decimal("0.00")


def test_rounds_once_at_final_total():
    charge = calculate_gaming_charge([segment(1, "10"), segment(1, "10")])
    assert charge.amount == Decimal("0.01")


def test_half_paise_rounds_up():
    assert calculate_gaming_charge([segment(1, "18")]).amount == Decimal("0.01")


@pytest.mark.parametrize("seconds", [-1, 1.5, True])
def test_invalid_duration_rejected(seconds):
    with pytest.raises(ValueError):
        segment(seconds, "100")


@pytest.mark.parametrize("rate", ["-1", "NaN", "Infinity"])
def test_invalid_rate_rejected(rate):
    with pytest.raises(ValueError):
        segment(60, rate)


def test_float_rate_rejected_to_avoid_binary_rounding():
    with pytest.raises(TypeError):
        ChargeableSegment(billable_seconds=30, hourly_rate=120.0)
