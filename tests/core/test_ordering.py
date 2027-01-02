"""Tests for the canonical node ordering core (SPEC §7.2)."""

from docflow.core.ordering import number_sort_key, sibling_sort_key


def test_number_sort_key_numeric_components() -> None:
    two = number_sort_key("5.2")
    nine = number_sort_key("5.9")
    ten = number_sort_key("5.10")
    assert two is not None
    assert nine is not None
    assert ten is not None
    assert two < nine < ten

    tiny = number_sort_key("5.23.2")
    tiny_ten = number_sort_key("5.23.10")
    assert tiny is not None
    assert tiny_ten is not None
    assert tiny < tiny_ten

    single_nine = number_sort_key("9")
    single_ten = number_sort_key("10")
    assert single_nine is not None
    assert single_ten is not None
    assert single_nine < single_ten


def test_number_sort_key_returns_none_without_numeric_number() -> None:
    assert number_sort_key(None) is None
    assert number_sort_key("") is None
    assert number_sort_key("   ") is None
    assert number_sort_key("5a") is None


def test_sibling_sort_key_puts_numbered_nodes_first() -> None:
    numbered = sibling_sort_key("5.9", 1000, "2027-01-01T00:00:00Z", "zzz")
    unnumbered = sibling_sort_key(None, 0, "2026-01-01T00:00:00Z", "aaa")
    assert numbered == (0, (5, 9))
    assert unnumbered[0] == 1
    assert numbered < unnumbered


def test_sibling_sort_key_fallback_uses_sort_order_then_created_then_id() -> None:
    first = sibling_sort_key(None, 1, "2027-01-01T00:00:00Z", "id-a")
    second = sibling_sort_key(None, 1, "2027-01-02T00:00:00Z", "id-b")
    later_sort_order = sibling_sort_key(None, 2, "2026-01-01T00:00:00Z", "id-c")
    assert first < second < later_sort_order


def test_sibling_sort_key_tie_breaks_by_id() -> None:
    assert sibling_sort_key(None, 0, "same", "id-a") < sibling_sort_key(None, 0, "same", "id-b")
