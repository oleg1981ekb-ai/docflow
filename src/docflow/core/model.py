"""Неизменяемые модели графа зависимостей."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from .errors import (
    DuplicateLinkError,
    DuplicateNodeError,
    GroupSuccessorError,
    ParentCycleError,
    UnknownNodeError,
)


class NodeStatus(StrEnum):
    ACTIVE = "active"
    EXCLUDED = "excluded"
    DONE = "done"


@dataclass(frozen=True, slots=True)
class Node:
    id: int
    parent_id: int | None
    status: NodeStatus = NodeStatus.ACTIVE


@dataclass(frozen=True, slots=True)
class Link:
    pred: int
    succ: int
    lag: int = 0


@dataclass(frozen=True, slots=True)
class Edge:
    pred: int
    succ: int
    lag: int


def _find_parent_cycle(nodes_by_id: dict[int, Node]) -> tuple[int, ...] | None:
    complete: set[int] = set()
    for start in sorted(nodes_by_id):
        path: list[int] = []
        positions: dict[int, int] = {}
        current: int | None = start
        while current is not None and current not in complete:
            if current in positions:
                return (*path[positions[current] :], current)
            positions[current] = len(path)
            path.append(current)
            current = nodes_by_id[current].parent_id
        complete.update(path)
    return None


@dataclass(frozen=True, slots=True, init=False)
class Graph:
    nodes: tuple[Node, ...]
    links: tuple[Link, ...]

    @classmethod
    def of(cls, nodes: Iterable[Node], links: Iterable[Link] = ()) -> Graph:
        node_items = tuple(sorted(nodes, key=lambda node: node.id))
        seen_ids: set[int] = set()
        for node in node_items:
            if node.id in seen_ids:
                raise DuplicateNodeError(node.id)
            seen_ids.add(node.id)

        nodes_by_id = {node.id: node for node in node_items}
        for node in node_items:
            if node.parent_id is not None and node.parent_id not in nodes_by_id:
                raise UnknownNodeError(node.parent_id, "родительский узел")

        parent_cycle = _find_parent_cycle(nodes_by_id)
        if parent_cycle is not None:
            raise ParentCycleError(parent_cycle)

        link_items = tuple(sorted(links, key=lambda link: (link.pred, link.succ, link.lag)))
        for link in link_items:
            if link.pred not in nodes_by_id:
                raise UnknownNodeError(link.pred, "узел связи")
            if link.succ not in nodes_by_id:
                raise UnknownNodeError(link.succ, "узел связи")

        seen_pairs: set[tuple[int, int]] = set()
        for link in link_items:
            pair = (link.pred, link.succ)
            if pair in seen_pairs:
                raise DuplicateLinkError(*pair)
            seen_pairs.add(pair)

        group_ids = {node.parent_id for node in node_items if node.parent_id is not None}
        for link in link_items:
            if link.succ in group_ids:
                raise GroupSuccessorError(link.succ)

        graph = object.__new__(cls)
        object.__setattr__(graph, "nodes", node_items)
        object.__setattr__(
            graph,
            "links",
            tuple(sorted(link_items, key=lambda link: (link.pred, link.succ))),
        )
        return graph
