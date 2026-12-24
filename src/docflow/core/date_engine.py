"""Pure date calculations for dependency-driven schedules."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from .graph import topological_order
from .model import Graph, Link, Node, NodeStatus

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
_RU_DATE = re.compile(r"\d{2}\.\d{2}\.\d{4}\Z")


@dataclass(frozen=True, slots=True)
class NodeDateState:
    node_id: str
    node_type: str
    parent_id: str | None
    is_excluded: bool
    done_date: date | None
    start_date: date | None
    end_date: date | None
    manual_override: bool
    lag_in: tuple[tuple[str, int], ...]
    is_group: bool
    children_ids: tuple[str, ...]


def parse_date(value: str) -> date:
    if _ISO_DATE.fullmatch(value):
        return date.fromisoformat(value)
    if _RU_DATE.fullmatch(value):
        return datetime.strptime(value, "%d.%m.%Y").date()
    raise ValueError(f"Invalid date: {value!r}")


def format_date_iso(value: date) -> str:
    return value.isoformat()


def format_date_ru(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def duration_days(start: date, end: date) -> int:
    if end < start:
        raise ValueError("End date cannot be before start date.")
    return (end - start).days


def add_days(value: date, days: int) -> date:
    return value + timedelta(days=days)


def days_until(today: date, end: date) -> int:
    """Return signed calendar days from today to end."""
    return (end - today).days


def _leaf_descendants(
    state: NodeDateState,
    all_states: Mapping[str, NodeDateState],
) -> list[NodeDateState]:
    leaves: list[NodeDateState] = []
    pending = list(state.children_ids)
    visited: set[str] = set()
    while pending:
        node_id = pending.pop()
        if node_id in visited:
            continue
        visited.add(node_id)
        child = all_states.get(node_id)
        if child is None:
            raise ValueError(f"Unknown child node: {node_id!r}")
        if child.is_group:
            pending.extend(child.children_ids)
        else:
            leaves.append(child)
    return leaves


def compute_effective_end(
    state: NodeDateState,
    all_states: Mapping[str, NodeDateState],
) -> date | None:
    if state.done_date is not None:
        return state.done_date
    if state.is_excluded:
        return state.start_date
    if state.is_group:
        leaves = _leaf_descendants(state, all_states)
        active = [leaf for leaf in leaves if not leaf.is_excluded]
        selected = active if active else [leaf for leaf in leaves if leaf.is_excluded]
        ends = [
            end for leaf in selected if (end := compute_effective_end(leaf, all_states)) is not None
        ]
        return max(ends) if ends else None
    return state.end_date


def compute_start(
    node_id: str,
    all_states: Mapping[str, NodeDateState],
) -> date | None:
    state = all_states.get(node_id)
    if state is None:
        raise ValueError(f"Unknown node: {node_id!r}")
    candidates = []
    for predecessor_id, lag_days in state.lag_in:
        predecessor = all_states.get(predecessor_id)
        if predecessor is None:
            raise ValueError(f"Unknown predecessor node: {predecessor_id!r}")
        effective_end = compute_effective_end(predecessor, all_states)
        if effective_end is not None:
            candidates.append(add_days(effective_end, lag_days))
    return max(candidates) if candidates else None


def _graph_ids(
    all_states: Mapping[str, NodeDateState],
) -> tuple[Graph, dict[str, int]]:
    node_ids = tuple(all_states)
    id_map = {node_id: index for index, node_id in enumerate(node_ids)}
    nodes = []
    links = []
    for node_id in node_ids:
        state = all_states[node_id]
        if state.node_id != node_id:
            raise ValueError("State mapping key must match node_id.")
        if state.parent_id is not None and state.parent_id not in id_map:
            raise ValueError(f"Unknown parent node: {state.parent_id!r}")
        status = (
            NodeStatus.DONE
            if state.done_date is not None
            else NodeStatus.EXCLUDED
            if state.is_excluded
            else NodeStatus.ACTIVE
        )
        nodes.append(
            Node(
                id=id_map[node_id],
                parent_id=id_map[state.parent_id] if state.parent_id is not None else None,
                status=status,
            )
        )
        for predecessor_id, lag_days in state.lag_in:
            if predecessor_id not in id_map:
                raise ValueError(f"Unknown predecessor node: {predecessor_id!r}")
            links.append(Link(id_map[predecessor_id], id_map[node_id], lag_days))
    return Graph.of(nodes, links), id_map


def compute_new_dates(
    all_states: Mapping[str, NodeDateState],
) -> dict[str, tuple[date, date]]:
    graph, id_map = _graph_ids(all_states)
    reverse_ids = {index: node_id for node_id, index in id_map.items()}
    working = dict(all_states)
    changes: dict[str, tuple[date, date]] = {}

    for graph_id in topological_order(graph):
        node_id = reverse_ids[graph_id]
        state = working[node_id]
        if state.is_group or state.done_date is not None or state.manual_override:
            continue
        calculated_start = compute_start(node_id, working)
        if calculated_start is None:
            continue
        if state.start_date is None or state.end_date is None:
            continue
        new_start = max(state.start_date, calculated_start)
        if new_start == state.start_date:
            continue
        duration = duration_days(state.start_date, state.end_date)
        new_end = add_days(new_start, duration)
        changes[node_id] = (new_start, new_end)
        working[node_id] = replace(state, start_date=new_start, end_date=new_end)

    return changes
