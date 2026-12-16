"""Load the persisted schedule into the pure core graph and date state."""

import re
import sqlite3
from collections import defaultdict
from typing import Any

from docflow.core.date_engine import NodeDateState, parse_date
from docflow.core.errors import GroupSuccessorError
from docflow.core.model import Graph, Link, Node, NodeStatus

from .errors import OperationError


def _row_dicts(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    columns = tuple(column[0] for column in cursor.description or ())
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _number_sort_key(node: dict[str, Any]) -> tuple[int, tuple[int, ...], str, str]:
    number = node["number"]
    text = str(number) if number is not None else ""
    components = re.split(r"[.#]", text)
    if components and all(component.isdigit() for component in components):
        return (0, tuple(int(component) for component in components), "", str(node["id"]))
    return (1, (), text, str(node["id"]))


def load_graph(
    conn: sqlite3.Connection,
) -> tuple[Graph, dict[str, NodeDateState]]:
    nodes = _row_dicts(
        conn.execute(
            "SELECT id, parent_id, node_type, number, is_excluded, done_date, start_date, "
            "end_date, manual_override FROM nodes ORDER BY id"
        )
    )
    dependencies = _row_dicts(
        conn.execute("SELECT pred_id, succ_id, lag_days FROM dependencies ORDER BY id")
    )
    nodes.sort(key=_number_sort_key)
    node_ids = tuple(str(node["id"]) for node in nodes)
    graph_id = {node_id: index for index, node_id in enumerate(node_ids)}
    nodes_by_id = {str(node["id"]): node for node in nodes}
    children: dict[str, list[str]] = defaultdict(list)
    lag_in: dict[str, list[tuple[str, int]]] = defaultdict(list)
    graph_links: list[Link] = []

    for node in nodes:
        parent_id = node["parent_id"]
        if parent_id is not None:
            children[str(parent_id)].append(str(node["id"]))
    for dependency in dependencies:
        predecessor_id = str(dependency["pred_id"])
        successor_id = str(dependency["succ_id"])
        lag_days = int(dependency["lag_days"])
        lag_in[successor_id].append((predecessor_id, lag_days))
        graph_links.append(Link(graph_id[predecessor_id], graph_id[successor_id], lag_days))

    graph_nodes = []
    states: dict[str, NodeDateState] = {}
    for node_id in node_ids:
        node = nodes_by_id[node_id]
        done_date = parse_date(node["done_date"]) if node["done_date"] is not None else None
        is_excluded = bool(node["is_excluded"])
        status = (
            NodeStatus.DONE
            if done_date is not None
            else NodeStatus.EXCLUDED
            if is_excluded
            else NodeStatus.ACTIVE
        )
        parent_id = str(node["parent_id"]) if node["parent_id"] is not None else None
        graph_nodes.append(
            Node(
                id=graph_id[node_id],
                parent_id=graph_id[parent_id] if parent_id is not None else None,
                status=status,
            )
        )
        states[node_id] = NodeDateState(
            node_id=node_id,
            node_type=str(node["node_type"]),
            parent_id=parent_id,
            is_excluded=is_excluded,
            done_date=done_date,
            start_date=parse_date(node["start_date"]) if node["start_date"] is not None else None,
            end_date=parse_date(node["end_date"]) if node["end_date"] is not None else None,
            manual_override=bool(node["manual_override"]),
            lag_in=tuple(lag_in[node_id]),
            is_group=bool(children[node_id]),
            children_ids=tuple(sorted(children[node_id])),
        )

    try:
        graph = Graph.of(graph_nodes, graph_links)
    except GroupSuccessorError as exc:
        raise OperationError("SUCC_MUST_BE_STAGE", str(exc)) from exc
    return graph, states
