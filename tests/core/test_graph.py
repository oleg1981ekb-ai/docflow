"""Примерные тесты графа зависимостей."""

from dataclasses import FrozenInstanceError

import pytest

from docflow.core import (
    CycleError,
    DuplicateLinkError,
    DuplicateNodeError,
    Edge,
    Graph,
    GraphError,
    GroupSuccessorError,
    Link,
    Node,
    NodeStatus,
    ParentCycleError,
    UnknownNodeError,
    add_link,
    children,
    expanded_edges,
    find_cycle,
    is_group,
    leaf_stages,
    topological_order,
)


def test_direct_cycle_is_canonical_and_add_link_is_atomic() -> None:
    cyclic = Graph.of(
        (Node(2, None), Node(1, None)),
        (Link(2, 1), Link(1, 2)),
    )
    expected = (1, 2, 1)

    assert find_cycle(cyclic) == expected

    acyclic = Graph.of((Node(1, None), Node(2, None)), (Link(1, 2),))
    with pytest.raises(CycleError) as error:
        add_link(acyclic, Link(2, 1))

    assert error.value.cycle == expected
    assert acyclic == Graph.of((Node(1, None), Node(2, None)), (Link(1, 2),))


def test_self_link_is_a_cycle() -> None:
    graph = Graph.of((Node(7, None),), (Link(7, 7),))

    assert find_cycle(graph) == (7, 7)


def test_cycle_through_group_expansion() -> None:
    graph = Graph.of(
        (Node(1, None), Node(2, 1), Node(3, 1)),
        (Link(3, 2), Link(1, 3)),
    )

    assert find_cycle(graph) == (2, 3, 2)


def test_group_depending_on_its_own_child_is_a_cycle() -> None:
    graph = Graph.of((Node(1, None), Node(2, 1)), (Link(1, 2),))

    assert find_cycle(graph) == (2, 2)


def test_excluded_node_does_not_remove_cycle() -> None:
    links = (Link(1, 2), Link(2, 3), Link(3, 1))
    excluded = Graph.of(
        (Node(1, None), Node(2, None, NodeStatus.EXCLUDED), Node(3, None)),
        links,
    )
    active = Graph.of((Node(1, None), Node(2, None), Node(3, None)), links)

    assert find_cycle(excluded) == (1, 2, 3, 1)
    assert find_cycle(excluded) == find_cycle(active)


def test_group_predecessor_expands_to_all_leaf_stages() -> None:
    graph = Graph.of(
        (Node(1, None), Node(2, 1), Node(3, 1), Node(4, None)),
        (Link(1, 4),),
    )

    assert expanded_edges(graph) == (Edge(2, 4, 0), Edge(3, 4, 0))
    assert find_cycle(graph) is None


def test_leaf_stages_expand_nested_groups() -> None:
    graph = Graph.of((Node(1, None), Node(2, 1), Node(3, 2), Node(4, 1)))

    assert children(graph, 1) == (2, 4)
    assert is_group(graph, 1)
    assert not is_group(graph, 3)
    assert leaf_stages(graph, 1) == (3, 4)
    assert leaf_stages(graph, 2) == (3,)


def test_group_cannot_be_a_link_successor() -> None:
    with pytest.raises(GroupSuccessorError) as error:
        Graph.of((Node(1, None), Node(2, 1), Node(3, None)), (Link(3, 1),))
    assert error.value.code == "group_successor"

    original = Graph.of((Node(1, None), Node(2, None)), (Link(2, 1),))
    with pytest.raises(GroupSuccessorError) as error:
        Graph.of((*original.nodes, Node(3, 1)), original.links)
    assert error.value.code == "group_successor"


def test_structure_errors_have_stable_codes() -> None:
    cases: tuple[tuple[tuple[Node, ...], tuple[Link, ...], type[GraphError], str], ...] = (
        ((Node(1, None), Node(1, None)), (), DuplicateNodeError, "duplicate_node"),
        ((Node(1, 9),), (), UnknownNodeError, "unknown_node"),
        ((Node(1, None),), (Link(1, 9),), UnknownNodeError, "unknown_node"),
        ((Node(1, 2), Node(2, 1)), (), ParentCycleError, "parent_cycle"),
        (
            (Node(1, None), Node(2, None)),
            (Link(1, 2), Link(1, 2, 1)),
            DuplicateLinkError,
            "duplicate_link",
        ),
    )

    for nodes, links, error_type, expected_code in cases:
        with pytest.raises(error_type) as error:
            Graph.of(nodes, links)
        assert error.value.code == expected_code


def test_topological_order_and_cycle_error() -> None:
    graph = Graph.of(
        (Node(3, None), Node(1, None), Node(2, None)),
        (Link(1, 3),),
    )
    order = topological_order(graph)
    positions = {node_id: index for index, node_id in enumerate(order)}

    assert order == (1, 2, 3)
    assert all(positions[edge.pred] < positions[edge.succ] for edge in expanded_edges(graph))

    cyclic = Graph.of((Node(1, None), Node(2, None)), (Link(1, 2), Link(2, 1)))
    with pytest.raises(CycleError) as error:
        topological_order(cyclic)
    assert error.value.cycle == (1, 2, 1)


def test_graph_models_are_immutable_and_add_link_preserves_source() -> None:
    graph = Graph.of((Node(1, None), Node(2, None)))
    node = graph.nodes[0]
    link = Link(1, 2)
    edge = Edge(1, 2, 0)

    for instance, attribute in (
        (graph, "nodes"),
        (node, "id"),
        (link, "lag"),
        (edge, "succ"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(instance, attribute, 99)

    updated = add_link(graph, link)

    assert updated.links == (link,)
    assert graph.links == ()
