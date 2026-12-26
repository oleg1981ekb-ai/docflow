"""Pure traffic-light computation for schedule dates."""

from datetime import date

from docflow.core.date_engine import NodeDateState, compute_start


def _leaf_nodes(
    state: NodeDateState,
    states: dict[str, NodeDateState],
) -> list[NodeDateState]:
    """Return all leaf descendant stages of a group state (recursive), excluding excluded."""
    leaves: list[NodeDateState] = []
    pending = list(state.children_ids)
    visited: set[str] = set()
    while pending:
        node_id = pending.pop()
        if node_id in visited:
            continue
        visited.add(node_id)
        child = states[node_id]
        if child.is_group:
            pending.extend(child.children_ids)
        elif not child.is_excluded:
            leaves.append(child)
    return leaves


def _rank(colour: str) -> int:
    return {"🔴": 3, "🟡": 2, "🟢": 1}.get(colour, 1)


def compute_traffic_light(
    state: NodeDateState,
    states: dict[str, NodeDateState],
    *,
    today: date | None = None,
    threshold: int = 14,
) -> str:
    """Return traffic-light colour for a single node state.

    Rules (priority order):
    - done (done_date is not None): 🟢
    - overdue (effective end < today): 🔴
    - manual_override conflict (compute_start > start_date): 🟡
    - within threshold days from today: 🟡
    - otherwise: 🟢
    - group: the most alarming colour of its non-excluded leaf descendants
      (groups without non-excluded leaves return 🟢)
    """
    if today is None:
        today = date.today()

    if state.done_date is not None:
        return "🟢"

    if state.is_group:
        leaves = _leaf_nodes(state, states)
        active_leaves = [leaf for leaf in leaves if not leaf.is_excluded]
        selected = active_leaves if active_leaves else leaves
        if not selected:
            return "🟢"
        colours = [
            compute_traffic_light(leaf, states, today=today, threshold=threshold)
            for leaf in selected
        ]
        return max(colours, key=_rank)

    days_remaining: int | None = None
    if state.end_date is not None:
        days_remaining = (state.end_date - today).days

    if days_remaining is not None and days_remaining < 0:
        return "🔴"

    if state.manual_override:
        computed_start = compute_start(state.node_id, states)
        if (
            computed_start is not None
            and state.start_date is not None
            and computed_start > state.start_date
        ):
            return "🟡"

    if days_remaining is not None and days_remaining <= threshold:
        return "🟡"

    return "🟢"
