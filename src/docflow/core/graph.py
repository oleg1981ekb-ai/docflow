"""Чистые операции над структурой графа зависимостей."""

from heapq import heapify, heappop, heappush

from .errors import CycleError, UnknownNodeError
from .model import Edge, Graph, Link


def _children_by_parent(graph: Graph) -> dict[int, tuple[int, ...]]:
    children: dict[int, list[int]] = {}
    for node in graph.nodes:
        if node.parent_id is not None:
            children.setdefault(node.parent_id, []).append(node.id)
    return {parent_id: tuple(sorted(child_ids)) for parent_id, child_ids in children.items()}


def children(graph: Graph, node_id: int) -> tuple[int, ...]:
    if node_id not in {node.id for node in graph.nodes}:
        raise UnknownNodeError(node_id)
    return _children_by_parent(graph).get(node_id, ())


def is_group(graph: Graph, node_id: int) -> bool:
    return bool(children(graph, node_id))


def leaf_stages(graph: Graph, node_id: int) -> tuple[int, ...]:
    node_ids = {node.id for node in graph.nodes}
    if node_id not in node_ids:
        raise UnknownNodeError(node_id)

    children_map = _children_by_parent(graph)
    leaves: list[int] = []
    pending = [node_id]
    while pending:
        current = pending.pop()
        child_ids = children_map.get(current, ())
        if child_ids:
            pending.extend(child_ids)
        else:
            leaves.append(current)
    return tuple(sorted(leaves))


def expanded_edges(graph: Graph) -> tuple[Edge, ...]:
    edges = {
        Edge(pred, link.succ, link.lag)
        for link in graph.links
        for pred in leaf_stages(graph, link.pred)
    }
    return tuple(sorted(edges, key=lambda edge: (edge.pred, edge.succ, edge.lag)))


def _canonical_cycle(cycle: tuple[int, ...]) -> tuple[int, ...]:
    open_cycle = cycle[:-1]
    start = min(range(len(open_cycle)), key=lambda index: open_cycle[index])
    rotated = open_cycle[start:] + open_cycle[:start]
    return (*rotated, rotated[0])


def find_cycle(graph: Graph) -> tuple[int, ...] | None:
    leaf_ids = tuple(node.id for node in graph.nodes if not is_group(graph, node.id))
    adjacency: dict[int, set[int]] = {node_id: set() for node_id in leaf_ids}
    for edge in expanded_edges(graph):
        adjacency[edge.pred].add(edge.succ)

    states = {node_id: 0 for node_id in leaf_ids}
    path: list[int] = []

    def visit(node_id: int) -> tuple[int, ...] | None:
        states[node_id] = 1
        path.append(node_id)
        for successor in sorted(adjacency[node_id]):
            if states[successor] == 0:
                cycle = visit(successor)
                if cycle is not None:
                    return cycle
            elif states[successor] == 1:
                start = path.index(successor)
                return _canonical_cycle((*path[start:], successor))
        path.pop()
        states[node_id] = 2
        return None

    for node_id in leaf_ids:
        if states[node_id] == 0:
            cycle = visit(node_id)
            if cycle is not None:
                return cycle
    return None


def topological_order(graph: Graph) -> tuple[int, ...]:
    cycle = find_cycle(graph)
    if cycle is not None:
        raise CycleError(cycle)

    leaf_ids = tuple(node.id for node in graph.nodes if not is_group(graph, node.id))
    adjacency: dict[int, set[int]] = {node_id: set() for node_id in leaf_ids}
    in_degree = {node_id: 0 for node_id in leaf_ids}
    for edge in expanded_edges(graph):
        if edge.succ not in adjacency[edge.pred]:
            adjacency[edge.pred].add(edge.succ)
            in_degree[edge.succ] += 1

    ready = [node_id for node_id in leaf_ids if in_degree[node_id] == 0]
    heapify(ready)
    result: list[int] = []
    while ready:
        node_id = heappop(ready)
        result.append(node_id)
        for successor in sorted(adjacency[node_id]):
            in_degree[successor] -= 1
            if in_degree[successor] == 0:
                heappush(ready, successor)
    return tuple(result)


def add_link(graph: Graph, link: Link) -> Graph:
    updated = Graph.of(graph.nodes, (*graph.links, link))
    cycle = find_cycle(updated)
    if cycle is not None:
        raise CycleError(cycle)
    return updated
