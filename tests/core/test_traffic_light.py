"""Tests for traffic-light computation per SPEC §10 and ADR-0007."""

from datetime import date

from docflow.core.date_engine import NodeDateState
from docflow.core.traffic_light import compute_traffic_light


def test_tl_done_returns_green() -> None:
    """Done stage always returns 🟢 regardless of dates."""
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=date.today(),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 10),
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    assert compute_traffic_light(state, {}) == "🟢"


def test_tl_overdue_returns_red() -> None:
    """Stage with end_date before today returns 🔴."""
    today = date(2026, 1, 15)
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 10),  # before today
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    assert compute_traffic_light(state, {}, today=today) == "🔴"


def test_tl_within_threshold_returns_yellow() -> None:
    """Stage within threshold days from today returns 🟡."""
    today = date(2026, 1, 15)
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 20),  # 5 days from today
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    assert compute_traffic_light(state, {}, today=today, threshold=14) == "🟡"


def test_tl_beyond_threshold_returns_green() -> None:
    """Stage beyond threshold days from today returns 🟢."""
    today = date(2026, 1, 15)
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 2, 1),  # 17 days from today (>14)
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    assert compute_traffic_light(state, {}, today=today, threshold=14) == "🟢"


def test_tl_group_with_visible_active_leaf() -> None:
    """Group traffic light = most alarming of its active non-excluded leaf descendants."""
    today = date(2026, 1, 15)

    leaf1 = NodeDateState(
        node_id="2",
        node_type="stage",
        parent_id="1",
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 10),  # overdue → 🔴
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )

    leaf2 = NodeDateState(
        node_id="3",
        node_type="stage",
        parent_id="1",
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 20),  # within 14 → 🟡
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )

    group = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=None,
        manual_override=False,
        lag_in=(),
        is_group=True,
        children_ids=("2", "3"),
    )

    states = {"1": group, "2": leaf1, "3": leaf2}
    result = compute_traffic_light(group, states, today=today)
    # Most alarming: leaf1 🔴 is worse than leaf2 🟡, so result should be 🔴
    assert result == "🔴"


def test_tl_group_all_excluded_falls_back_to_leaves() -> None:
    """Group with all leaves excluded falls back to those leaves."""
    today = date(2026, 1, 15)

    leaf = NodeDateState(
        node_id="2",
        node_type="stage",
        parent_id="1",
        is_excluded=True,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 10),  # before today -> red
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )

    group = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=None,
        manual_override=False,
        lag_in=(),
        is_group=True,
        children_ids=("2",),
    )

    states = {"1": group, "2": leaf}
    result = compute_traffic_light(group, states, today=today)
    assert result == "🔴"


def test_tl_effective_end_none_returns_green() -> None:
    """Node without effective end date returns 🟢."""
    today = date(2026, 1, 15)
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=None,
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    assert compute_traffic_light(state, {}, today=today) == "🟢"


def test_tl_within_14_boundary() -> None:
    """Edge: exactly 14 days from today returns 🟡 (per §10 boundary tests)."""
    today = date(2026, 1, 15)
    end_date = date(2026, 1, 29)  # exactly 14 days
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=end_date,
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    # 14 days inclusive returns 🟡 per spec boundary test point 251
    result = compute_traffic_light(state, {}, today=today, threshold=14)
    assert result == "🟡"


def test_tl_15_days_beyond_boundary() -> None:
    """Edge: 15 days from today returns 🟢 (per §10 boundary tests)."""
    today = date(2026, 1, 15)
    end_date = date(2026, 1, 30)  # 15 days
    state = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=end_date,
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )
    result = compute_traffic_light(state, {}, today=today, threshold=14)
    assert result == "🟢"


def test_tl_group_with_mixed_excluded() -> None:
    """Group with some excluded and some active leaves returns most alarming of active."""
    today = date(2026, 1, 15)

    excluded_leaf = NodeDateState(
        node_id="2",
        node_type="stage",
        parent_id="1",
        is_excluded=True,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 5),  # overdue but excluded
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )

    active_leaf = NodeDateState(
        node_id="3",
        node_type="stage",
        parent_id="1",
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 20),  # within 14 → 🟡
        manual_override=False,
        lag_in=(),
        is_group=False,
        children_ids=(),
    )

    group = NodeDateState(
        node_id="1",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 1),
        end_date=None,
        manual_override=False,
        lag_in=(),
        is_group=True,
        children_ids=("2", "3"),
    )

    states = {"1": group, "2": excluded_leaf, "3": active_leaf}
    result = compute_traffic_light(group, states, today=today)
    # Active leaf 🟡 is the most alarming visible one; excluded leaf doesn't count
    assert result == "🟡"
