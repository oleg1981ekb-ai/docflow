"""Tests for pure date calculations."""

from datetime import date

import pytest

from docflow.core.date_engine import (
    NodeDateState,
    add_days,
    compute_effective_end,
    compute_start,
    days_until,
    duration_days,
    format_date_iso,
    format_date_ru,
    parse_date,
)


def _state(
    node_id: str,
    *,
    parent_id: str | None = None,
    is_excluded: bool = False,
    done_date: date | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    lag_in: tuple[tuple[str, int], ...] = (),
    is_group: bool = False,
    children_ids: tuple[str, ...] = (),
) -> NodeDateState:
    return NodeDateState(
        node_id=node_id,
        node_type="stage",
        parent_id=parent_id,
        is_excluded=is_excluded,
        done_date=done_date,
        start_date=start_date,
        end_date=end_date,
        manual_override=False,
        lag_in=lag_in,
        is_group=is_group,
        children_ids=children_ids,
    )


def test_de1_parse_date_accepts_iso_and_ru_formats() -> None:
    assert parse_date("2026-01-01") == parse_date("01.01.2026") == date(2026, 1, 1)


def test_de2_parse_date_rejects_non_exact_dates() -> None:
    with pytest.raises(ValueError):
        parse_date("февраль 2027")


def test_de3_duration_days_uses_calendar_day_difference() -> None:
    assert duration_days(date(2026, 1, 1), date(2026, 1, 6)) == 5


def test_de4_duration_days_rejects_end_before_start() -> None:
    with pytest.raises(ValueError):
        duration_days(date(2026, 1, 6), date(2026, 1, 1))


def test_de5_add_days_and_formatting_cross_month_and_year() -> None:
    result = add_days(date(2026, 12, 31), 1)
    assert result == date(2027, 1, 1)
    assert format_date_iso(result) == "2027-01-01"
    assert format_date_ru(result) == "01.01.2027"


def test_de6_effective_end_of_active_leaf_is_end_date() -> None:
    node = _state("a", start_date=date(2026, 1, 1), end_date=date(2026, 1, 5))
    assert compute_effective_end(node, {"a": node}) == date(2026, 1, 5)


def test_de7_effective_end_of_done_node_is_done_date() -> None:
    node = _state(
        "a",
        done_date=date(2026, 1, 8),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 5),
    )
    assert compute_effective_end(node, {"a": node}) == date(2026, 1, 8)


def test_de8_effective_end_of_excluded_node_is_start_date() -> None:
    node = _state(
        "a",
        is_excluded=True,
        start_date=date(2026, 1, 3),
        end_date=date(2026, 1, 9),
    )
    assert compute_effective_end(node, {"a": node}) == date(2026, 1, 3)


def test_de9_effective_end_of_group_uses_latest_active_leaf() -> None:
    first = _state("a", parent_id="g", start_date=date(2026, 1, 1), end_date=date(2026, 1, 10))
    second = _state("b", parent_id="g", start_date=date(2026, 1, 1), end_date=date(2026, 1, 15))
    group = _state("g", is_group=True, children_ids=("a", "b"))
    states = {"g": group, "a": first, "b": second}
    assert compute_effective_end(group, states) == date(2026, 1, 15)


def test_de10_effective_end_of_fully_empty_group_is_none() -> None:
    group = _state("g", is_group=True)
    assert compute_effective_end(group, {"g": group}) is None


def test_de11_compute_start_uses_latest_predecessor_plus_lag() -> None:
    early = _state("a", end_date=date(2026, 1, 10))
    later = _state("b", end_date=date(2026, 1, 12))
    successor = _state("c", lag_in=(("a", 5), ("b", 0)))
    assert compute_start("c", {"a": early, "b": later, "c": successor}) == date(2026, 1, 15)


def test_de12_excluded_predecessor_exposes_its_zero_duration_start() -> None:
    excluded = _state(
        "b",
        is_excluded=True,
        start_date=date(2026, 1, 15),
        end_date=date(2026, 1, 20),
    )
    assert compute_effective_end(excluded, {"b": excluded}) == date(2026, 1, 15)


def test_de13_compute_start_without_dated_predecessors_is_none() -> None:
    undated = _state("a")
    successor = _state("b", lag_in=(("a", 3),))
    assert compute_start("b", {"a": undated, "b": successor}) is None


def test_de15_group_uses_excluded_leaf_when_no_active_leaf_exists() -> None:
    excluded = _state(
        "a",
        parent_id="g",
        is_excluded=True,
        start_date=date(2026, 1, 12),
        end_date=date(2026, 1, 17),
    )
    group = _state("g", is_group=True, children_ids=("a",))
    assert compute_effective_end(group, {"g": group, "a": excluded}) == date(2026, 1, 12)


def test_de16_group_uses_latest_excluded_leaf_when_all_are_excluded() -> None:
    first = _state("a", is_excluded=True, start_date=date(2026, 1, 12))
    second = _state("b", is_excluded=True, start_date=date(2026, 1, 18))
    group = _state("g", is_group=True, children_ids=("a", "b"))
    assert compute_effective_end(group, {"g": group, "a": first, "b": second}) == date(2026, 1, 18)


def test_de17_active_leaf_takes_priority_over_later_excluded_leaf() -> None:
    active = _state("a", end_date=date(2026, 1, 10))
    excluded = _state("b", is_excluded=True, start_date=date(2026, 1, 20))
    group = _state("g", is_group=True, children_ids=("a", "b"))
    assert compute_effective_end(group, {"g": group, "a": active, "b": excluded}) == date(
        2026, 1, 10
    )


def test_de18_days_until_positive() -> None:
    assert days_until(date(2026, 6, 15), date(2026, 6, 20)) == 5


def test_de19_days_until_zero() -> None:
    assert days_until(date(2026, 6, 15), date(2026, 6, 15)) == 0


def test_de20_days_until_negative() -> None:
    assert days_until(date(2026, 6, 20), date(2026, 6, 15)) == -5


def test_de21_days_until_cross_month() -> None:
    assert days_until(date(2026, 1, 31), date(2026, 2, 1)) == 1


def test_de22_days_until_cross_year() -> None:
    assert days_until(date(2026, 12, 31), date(2027, 1, 1)) == 1


def test_de23_days_until_consistent_with_add_days() -> None:
    for n in (-5, 0, 7):
        d = date(2026, 6, 1)
        assert days_until(d, add_days(d, n)) == n
