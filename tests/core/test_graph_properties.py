"""Property-based тесты инвариантов графа."""

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.strategies import DataObject, DrawFn

from docflow.core import (
    CycleError,
    Graph,
    Link,
    Node,
    NodeStatus,
    add_link,
    expanded_edges,
    find_cycle,
    topological_order,
)


@st.composite
def graph_strategy(draw: DrawFn) -> Graph:
    node_count = draw(st.integers(min_value=0, max_value=12))
    nodes: list[Node] = []
    for node_id in range(node_count):
        parent_id = draw(st.sampled_from([None, *range(node_id)]))
        status = draw(st.sampled_from(tuple(NodeStatus)))
        nodes.append(Node(node_id, parent_id, status))

    parent_ids = {node.parent_id for node in nodes if node.parent_id is not None}
    leaves = [node.id for node in nodes if node.id not in parent_ids]
    candidate_pairs = [(pred, succ) for pred in range(node_count) for succ in leaves]
    pairs = (
        draw(st.lists(st.sampled_from(candidate_pairs), unique=True, max_size=15))
        if candidate_pairs
        else []
    )
    links = [Link(pred, succ, draw(st.integers(min_value=-5, max_value=5))) for pred, succ in pairs]
    return Graph.of(nodes, links)


@settings(max_examples=200, deadline=None)
@given(graph_strategy())
def test_cycle_and_topological_order_are_equivalent(graph: Graph) -> None:
    edges = expanded_edges(graph)
    cycle = find_cycle(graph)
    if cycle is None:
        order = topological_order(graph)
        leaves = {
            node.id
            for node in graph.nodes
            if node.id
            not in {child.parent_id for child in graph.nodes if child.parent_id is not None}
        }
        assert len(order) == len(leaves)
        assert set(order) == leaves
        positions = {node_id: index for index, node_id in enumerate(order)}
        assert all(positions[edge.pred] < positions[edge.succ] for edge in edges)
    else:
        assert cycle[0] == cycle[-1]
        assert cycle[0] == min(cycle[:-1])
        pairs = {(edge.pred, edge.succ) for edge in edges}
        assert all((pred, succ) in pairs for pred, succ in zip(cycle, cycle[1:], strict=False))
        try:
            topological_order(graph)
        except CycleError as error:
            assert error.cycle == cycle
        else:
            raise AssertionError("Топологическая сортировка не обнаружила найденный цикл.")


@settings(max_examples=200, deadline=None)
@given(graph_strategy(), st.data())
def test_add_link_is_atomic_and_keeps_acyclic_results(
    graph: Graph,
    data: DataObject,
) -> None:
    if find_cycle(graph) is not None:
        return

    node_ids = {node.id for node in graph.nodes}
    parent_ids = {node.parent_id for node in graph.nodes if node.parent_id is not None}
    leaves = node_ids - parent_ids
    existing_pairs = {(link.pred, link.succ) for link in graph.links}
    candidates = [
        (pred, succ)
        for pred in sorted(node_ids)
        for succ in sorted(leaves)
        if (pred, succ) not in existing_pairs
    ]
    if not candidates:
        return

    pred, succ = data.draw(st.sampled_from(candidates))
    link = Link(pred, succ, data.draw(st.integers(min_value=-5, max_value=5)))
    original = graph
    try:
        updated = add_link(graph, link)
    except CycleError:
        assert graph == original
    else:
        assert find_cycle(updated) is None
    assert graph == original


@settings(max_examples=200, deadline=None)
@given(graph_strategy(), st.data())
def test_graph_results_do_not_depend_on_input_order(
    graph: Graph,
    data: DataObject,
) -> None:
    shuffled_nodes = data.draw(st.permutations(graph.nodes))
    shuffled_links = data.draw(st.permutations(graph.links))
    shuffled = Graph.of(shuffled_nodes, shuffled_links)

    assert shuffled == graph
    assert find_cycle(shuffled) == find_cycle(graph)
    if find_cycle(graph) is None:
        assert topological_order(shuffled) == topological_order(graph)


@settings(max_examples=200, deadline=None)
@given(graph_strategy())
def test_statuses_do_not_affect_expansion_or_cycles(graph: Graph) -> None:
    next_status = {
        NodeStatus.ACTIVE: NodeStatus.EXCLUDED,
        NodeStatus.EXCLUDED: NodeStatus.DONE,
        NodeStatus.DONE: NodeStatus.ACTIVE,
    }
    changed_statuses = Graph.of(
        (Node(node.id, node.parent_id, next_status[node.status]) for node in graph.nodes),
        graph.links,
    )

    assert expanded_edges(changed_statuses) == expanded_edges(graph)
    assert find_cycle(changed_statuses) == find_cycle(graph)
