"""Validation and normalization for version 1 JSON packs."""

import sqlite3
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from docflow.core.date_engine import parse_date
from docflow.core.errors import DuplicateLinkError, GroupSuccessorError, ParentCycleError
from docflow.core.graph import find_cycle
from docflow.core.model import Graph, Link, Node, NodeStatus
from docflow.operations.audit import utc_now
from docflow.operations.node import _compute_baseline

from .errors import PackError, pack_error

NODE_TYPES = frozenset({"stage", "document", "sheet", "decision"})
FIELD_TYPES = frozenset({"text", "number", "date", "bool"})


@dataclass(frozen=True)
class ValidatedNode:
    key: str
    parent: str | None
    existing_parent_id: str | None
    node_type: str
    number: str | None
    name: str
    sort_order: int
    is_excluded: int
    manual_override: int
    executor: str | None
    internal_note: str | None
    start_date: str | None
    end_date: str | None
    baseline_start: str | None
    baseline_end: str | None
    done_date: str | None
    confirmation: str | None
    created_at: str
    updated_at: str
    index: int


@dataclass(frozen=True)
class ValidatedLink:
    from_key: str
    to_key: str
    lag: int
    created_at: str


@dataclass(frozen=True)
class ValidatedProgress:
    node_ref: str
    existing_node_id: str | None
    created_at: str
    text: str


@dataclass(frozen=True)
class ValidatedField:
    node_ref: str
    existing_node_id: str | None
    field_name: str
    field_type: str
    value: str


@dataclass(frozen=True)
class ValidatedPack:
    nodes: tuple[ValidatedNode, ...]
    links: tuple[ValidatedLink, ...]
    progress_log: tuple[ValidatedProgress, ...]
    custom_fields: tuple[ValidatedField, ...]

    @property
    def counts(self) -> dict[str, int]:
        return {
            "nodes": len(self.nodes),
            "links": len(self.links),
            "progress_log": len(self.progress_log),
            "custom_fields": len(self.custom_fields),
        }

    def node_order(self) -> list[ValidatedNode]:
        nodes_by_key = {node.key: node for node in self.nodes}
        children: dict[str, list[ValidatedNode]] = defaultdict(list)
        roots: list[ValidatedNode] = []
        for node in self.nodes:
            if node.parent in nodes_by_key:
                children[node.parent].append(node)
            else:
                roots.append(node)

        def sort_key(node: ValidatedNode) -> tuple[int, int, str]:
            return node.sort_order, node.index, node.key

        roots.sort(key=sort_key)
        for child_nodes in children.values():
            child_nodes.sort(key=sort_key)

        ordered: list[ValidatedNode] = []
        queue: deque[ValidatedNode] = deque(roots)
        while queue:
            node = queue.popleft()
            ordered.append(node)
            queue.extend(children.get(node.key, ()))
        return ordered


def _error(
    code: str,
    message: str,
    *,
    node: str | None = None,
    field: str | None = None,
) -> PackError:
    return pack_error(code, message, node=node, field=field)


def _required_string(
    record: dict[str, Any],
    field: str,
    *,
    node: str | None = None,
    nonempty: bool = True,
) -> str:
    value = record.get(field)
    if not isinstance(value, str) or (nonempty and not value.strip()):
        raise _error(
            "MISSING_REQUIRED_FIELD",
            f"Поле {field!r} должно быть непустой строкой.",
            node=node,
            field=field,
        )
    return value


def _optional_string(
    record: dict[str, Any],
    field: str,
    *,
    node: str,
) -> str | None:
    value = record.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise _error(
            "MISSING_REQUIRED_FIELD",
            f"Поле {field!r} должно быть строкой или null.",
            node=node,
            field=field,
        )
    return value


def _date_value(record: dict[str, Any], field: str, *, node: str) -> str | None:
    value = record.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise _error(
            "INVALID_DATE_FORMAT",
            f"Поле {field!r} должно содержать точную дату.",
            node=node,
            field=field,
        )
    try:
        return parse_date(value).isoformat()
    except ValueError as exc:
        raise _error(
            "INVALID_DATE_FORMAT",
            f"Поле {field!r} должно содержать дату YYYY-MM-DD или DD.MM.YYYY.",
            node=node,
            field=field,
        ) from exc


def _date_range(
    start: str | None,
    end: str | None,
    *,
    node: str,
    end_field: str,
) -> None:
    if start is not None and end is not None and end < start:
        raise _error(
            "INVALID_DATE_RANGE",
            "Дата окончания не может быть раньше даты начала.",
            node=node,
            field=end_field,
        )


def _flag(record: dict[str, Any], field: str, *, node: str, default: int = 0) -> int:
    value = record.get(field, default)
    if isinstance(value, bool):
        return int(value)
    if type(value) is int and value in (0, 1):
        return value
    raise _error(
        "MISSING_REQUIRED_FIELD",
        f"Поле {field!r} должно быть 0 или 1.",
        node=node,
        field=field,
    )


def _existing_numbers(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = defaultdict(list)
    cursor = conn.execute(
        "SELECT id, parent_id, node_type, number, start_date, end_date, "
        "baseline_start, baseline_end FROM nodes WHERE number IS NOT NULL ORDER BY id"
    )
    for row in cursor.fetchall():
        item = dict(zip((column[0] for column in cursor.description or ()), row, strict=True))
        result[str(item["number"])].append(item)
    return result


def _resolve_existing_node(
    number: str,
    numbers: dict[str, list[dict[str, Any]]],
    *,
    node: str,
    field: str,
    unknown_code: str,
) -> dict[str, Any]:
    matches = numbers.get(number, [])
    if len(matches) != 1:
        raise _error(
            unknown_code,
            f"Ссылка {number!r} не найдена или неоднозначна.",
            node=node,
            field=field,
        )
    return matches[0]


def _normalize_node(
    record: dict[str, Any],
    index: int,
    keys: set[str],
    numbers: dict[str, list[dict[str, Any]]],
    children_in_pack: set[str],
) -> ValidatedNode:
    key = _required_string(record, "key")
    node_type_value = record.get("node_type", "stage")
    if not isinstance(node_type_value, str) or node_type_value not in NODE_TYPES:
        raise _error(
            "INVALID_NODE_TYPE",
            f"Тип узла {node_type_value!r} не поддерживается.",
            node=key,
            field="node_type",
        )
    node_type = node_type_value
    name = _required_string(record, "name", node=key)

    parent_value = record.get("parent")
    if parent_value is not None and not isinstance(parent_value, str):
        raise _error(
            "UNKNOWN_PARENT_KEY",
            "Родитель должен быть key, номером существующего узла или null.",
            node=key,
            field="parent",
        )
    parent = parent_value
    existing_parent_id: str | None = None
    if parent is not None and parent not in keys:
        parent_record = _resolve_existing_node(
            parent,
            numbers,
            node=key,
            field="parent",
            unknown_code="UNKNOWN_PARENT_KEY",
        )
        if parent_record["node_type"] != "stage":
            raise _error(
                "INVALID_NODE_REFERENCE",
                "Родителем может быть только этап или группа.",
                node=key,
                field="parent",
            )
        existing_parent_id = str(parent_record["id"])

    number = _optional_string(record, "number", node=key)
    sort_order = record.get("sort_order", index)
    if type(sort_order) is not int:
        raise _error(
            "MISSING_REQUIRED_FIELD",
            "Поле 'sort_order' должно быть целым числом.",
            node=key,
            field="sort_order",
        )
    is_excluded = _flag(record, "is_excluded", node=key)
    manual_override = _flag(record, "manual_override", node=key)
    executor = _optional_string(record, "executor", node=key)
    internal_note = _optional_string(record, "internal_note", node=key)

    has_children = key in children_in_pack
    date_fields = ("start", "end", "baseline_start", "baseline_end")
    if node_type == "stage" and has_children:
        for field in date_fields:
            if record.get(field) is not None:
                raise _error(
                    "GROUP_HAS_DATES",
                    "group stage must have no own dates or baseline",
                    node=key,
                    field=field,
                )
        if manual_override or record.get("done_date") is not None or record.get("confirmation"):
            raise _error(
                "INVALID_NODE_REFERENCE",
                "Group stage cannot have fixation or completion state.",
                node=key,
                field="manual_override",
            )
        if is_excluded:
            raise _error(
                "INVALID_NODE_REFERENCE",
                "Group stage cannot be excluded.",
                node=key,
                field="is_excluded",
            )
    elif node_type != "stage" and has_children:
        raise _error(
            "INVALID_NODE_REFERENCE",
            "Only stage nodes can have children.",
            node=key,
            field="parent",
        )

    start = _date_value(record, "start", node=key)
    end = _date_value(record, "end", node=key)
    if node_type == "stage" and not has_children:
        if start is None:
            raise _error(
                "MISSING_REQUIRED_FIELD",
                "leaf stage requires start and end dates",
                node=key,
                field="start",
            )
        if end is None:
            raise _error(
                "MISSING_REQUIRED_FIELD",
                "leaf stage requires start and end dates",
                node=key,
                field="end",
            )
    _date_range(start, end, node=key, end_field="end")

    baseline_start = _date_value(record, "baseline_start", node=key)
    baseline_end = _date_value(record, "baseline_end", node=key)
    baseline_start, baseline_end = _compute_baseline(
        node_type,
        has_children,
        start,
        end,
        baseline_start,
        baseline_end,
    )
    _date_range(baseline_start, baseline_end, node=key, end_field="baseline_end")

    done_date = _date_value(record, "done_date", node=key)
    confirmation = _optional_string(record, "confirmation", node=key)
    if (done_date is None) != (confirmation is None) or (
        confirmation is not None and not confirmation.strip()
    ):
        raise _error(
            "INCOMPLETE_DONE",
            "Дата исполнения и подтверждение должны быть указаны вместе.",
            node=key,
            field="confirmation" if done_date is not None else "done_date",
        )
    if node_type == "stage" and has_children and done_date is not None:
        raise _error(
            "INVALID_NODE_REFERENCE",
            "Group stage cannot be marked done.",
            node=key,
            field="done_date",
        )

    created_at = _optional_string(record, "created_at", node=key) or utc_now()
    updated_at = _optional_string(record, "updated_at", node=key) or utc_now()
    return ValidatedNode(
        key=key,
        parent=parent,
        existing_parent_id=existing_parent_id,
        node_type=node_type,
        number=number,
        name=name,
        sort_order=sort_order,
        is_excluded=is_excluded,
        manual_override=manual_override,
        executor=executor,
        internal_note=internal_note,
        start_date=start,
        end_date=end,
        baseline_start=baseline_start,
        baseline_end=baseline_end,
        done_date=done_date,
        confirmation=confirmation,
        created_at=created_at,
        updated_at=updated_at,
        index=index,
    )


def _list_section(pack: dict[str, Any], field: str) -> list[dict[str, Any]]:
    value = pack.get(field, [])
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise _error(
            "MISSING_REQUIRED_FIELD",
            f"Раздел {field!r} должен быть массивом объектов.",
            field=field,
        )
    return value


def _validate_error_precedence(
    raw_nodes: list[dict[str, Any]],
    raw_links: list[dict[str, Any]],
    raw_progress: list[dict[str, Any]],
    raw_fields: list[dict[str, Any]],
    keys: set[str],
) -> None:
    for record in raw_nodes:
        node_type = record.get("node_type", "stage")
        if not isinstance(node_type, str) or node_type not in NODE_TYPES:
            raise _error(
                "INVALID_NODE_TYPE",
                f"Тип узла {node_type!r} не поддерживается.",
                node=str(record.get("key")),
                field="node_type",
            )

    for record in raw_nodes:
        key = _required_string(record, "key")
        _required_string(record, "name", node=key)
    for record in raw_links:
        _required_string(record, "from")
        _required_string(record, "to")
    for record in raw_progress:
        node = _required_string(record, "node")
        _required_string(record, "text", node=node)
    for record in raw_fields:
        node = _required_string(record, "node")
        _required_string(record, "field_name", node=node)
        _required_string(record, "field_type", node=node)
        _required_string(record, "value", node=node)

    children = {
        str(record.get("parent"))
        for record in raw_nodes
        if isinstance(record.get("parent"), str) and record.get("parent") in keys
    }
    for record in raw_nodes:
        key = str(record["key"])
        if record.get("node_type", "stage") != "stage":
            continue
        if key in children:
            for field in ("start", "end", "baseline_start", "baseline_end"):
                if record.get(field) is not None:
                    raise _error(
                        "GROUP_HAS_DATES",
                        "group stage must have no own dates or baseline",
                        node=key,
                        field=field,
                    )
        else:
            for field in ("start", "end"):
                if record.get(field) is None:
                    raise _error(
                        "MISSING_REQUIRED_FIELD",
                        "leaf stage requires start and end dates",
                        node=key,
                        field=field,
                    )

    date_fields = ("start", "end", "baseline_start", "baseline_end", "done_date")
    parsed_dates: dict[str, dict[str, str | None]] = {}
    for record in raw_nodes:
        key = str(record["key"])
        parsed_dates[key] = {field: _date_value(record, field, node=key) for field in date_fields}

    for record in raw_nodes:
        key = str(record["key"])
        dates = parsed_dates[key]
        _date_range(dates["start"], dates["end"], node=key, end_field="end")
        baseline_start, baseline_end = _compute_baseline(
            record.get("node_type", "stage"),
            key in children,
            dates["start"],
            dates["end"],
            dates["baseline_start"],
            dates["baseline_end"],
        )
        _date_range(
            baseline_start,
            baseline_end,
            node=key,
            end_field="baseline_end",
        )

    for record in raw_nodes:
        key = str(record["key"])
        done_date = parsed_dates[key]["done_date"]
        confirmation = record.get("confirmation")
        if confirmation is not None and not isinstance(confirmation, str):
            raise _error(
                "MISSING_REQUIRED_FIELD",
                "Поле 'confirmation' должно быть строкой или null.",
                node=key,
                field="confirmation",
            )
        if (done_date is None) != (confirmation is None) or (
            confirmation is not None and not confirmation.strip()
        ):
            raise _error(
                "INCOMPLETE_DONE",
                "Дата исполнения и подтверждение должны быть указаны вместе.",
                node=key,
                field="confirmation" if done_date is not None else "done_date",
            )

    for record in raw_fields:
        field_type = record["field_type"]
        if field_type not in FIELD_TYPES:
            raise _error(
                "INVALID_FIELD_TYPE",
                f"Тип пользовательского поля {field_type!r} не поддерживается.",
                node=str(record["node"]),
                field="field_type",
            )


def _validate_graph(nodes: tuple[ValidatedNode, ...], links: tuple[ValidatedLink, ...]) -> None:
    key_to_id = {node.key: node.index for node in nodes}
    group_keys = {node.parent for node in nodes if node.parent in key_to_id}
    for link in links:
        if link.to_key in group_keys:
            raise _error(
                "INVALID_NODE_REFERENCE",
                "A group cannot be a dependency successor.",
                node=link.to_key,
                field="to",
            )
    graph_nodes = [
        Node(
            id=node.index,
            parent_id=key_to_id.get(node.parent) if node.parent in key_to_id else None,
            status=(
                NodeStatus.DONE
                if node.done_date is not None
                else NodeStatus.EXCLUDED
                if node.is_excluded
                else NodeStatus.ACTIVE
            ),
        )
        for node in nodes
    ]
    graph_links = [
        Link(key_to_id[link.from_key], key_to_id[link.to_key], link.lag) for link in links
    ]
    try:
        graph = Graph.of(graph_nodes, graph_links)
    except GroupSuccessorError as exc:
        raise _error(
            "INVALID_NODE_REFERENCE",
            "A group cannot be a dependency successor.",
            field="to",
        ) from exc
    except ParentCycleError as exc:
        raise _error(
            "CYCLE_DETECTED",
            "Parent references form a cycle.",
            field="parent",
        ) from exc
    except DuplicateLinkError as exc:
        raise _error(
            "INVALID_NODE_REFERENCE",
            "Duplicate links between the same nodes are not allowed.",
            field="links",
        ) from exc
    cycle = find_cycle(graph)
    if cycle is not None:
        cycle_key = next(node.key for node in nodes if node.index == cycle[0])
        raise _error(
            "CYCLE_DETECTED",
            "Обнаружен цикл зависимостей",
            node=cycle_key,
        )


def validate_pack(conn: sqlite3.Connection, pack: Any) -> ValidatedPack:
    if not isinstance(pack, dict):
        raise _error("MISSING_REQUIRED_FIELD", "Пакет должен быть JSON-объектом.")
    if "version" not in pack:
        raise _error("PACK_VERSION_REQUIRED", "Укажите версию схемы пакета.", field="version")
    version = pack["version"]
    if type(version) is not int or version != 1:
        raise _error(
            "UNSUPPORTED_PACK_VERSION",
            f"Версия пакета {version!r} не поддерживается.",
            field="version",
        )

    raw_nodes = _list_section(pack, "nodes")
    raw_links = _list_section(pack, "links")
    raw_progress = _list_section(pack, "progress_log")
    raw_fields = _list_section(pack, "custom_fields")
    numbers = _existing_numbers(conn)

    keys: set[str] = set()
    for record in raw_nodes:
        key = _required_string(record, "key")
        if key in keys:
            raise _error(
                "DUPLICATE_KEY",
                f"Ключ узла {key!r} повторяется в пакете.",
                node=key,
                field="key",
            )
        keys.add(key)

    for record in raw_nodes:
        parent = record.get("parent")
        if parent is not None and not isinstance(parent, str):
            raise _error(
                "UNKNOWN_PARENT_KEY",
                "Родитель должен быть key, номером существующего узла или null.",
                node=str(record.get("key")),
                field="parent",
            )
        if parent is not None and parent not in keys:
            _resolve_existing_node(
                parent,
                numbers,
                node=str(record["key"]),
                field="parent",
                unknown_code="UNKNOWN_PARENT_KEY",
            )

    _validate_error_precedence(raw_nodes, raw_links, raw_progress, raw_fields, keys)

    children_in_pack = {
        str(record.get("parent"))
        for record in raw_nodes
        if isinstance(record.get("parent"), str) and record.get("parent") in keys
    }
    nodes: list[ValidatedNode] = []
    for index, record in enumerate(raw_nodes):
        node = _normalize_node(record, index, keys, numbers, children_in_pack)
        if node.parent is not None and node.parent not in keys:
            parent_record = _resolve_existing_node(
                node.parent,
                numbers,
                node=node.key,
                field="parent",
                unknown_code="UNKNOWN_PARENT_KEY",
            )
            parent_id = str(parent_record["id"])
            parent_children = conn.execute(
                "SELECT 1 FROM nodes WHERE parent_id = ? LIMIT 1", (parent_id,)
            ).fetchone()
            if (
                parent_record["node_type"] == "stage"
                and parent_children is None
                and parent_record["start_date"] is not None
                and parent_record["end_date"] is not None
            ):
                raise _error(
                    "PARENT_IS_LEAF_STAGE",
                    "Сначала преобразуйте существующий этап в группу.",
                    node=node.key,
                    field="parent",
                )
            if (
                parent_record["node_type"] == "stage"
                and parent_children is not None
                and any(
                    parent_record[field] is not None
                    for field in ("start_date", "end_date", "baseline_start", "baseline_end")
                )
            ):
                raise _error(
                    "GROUP_HAS_DATES",
                    "Existing group stage has own dates or baseline.",
                    node=node.key,
                    field="parent",
                )
        nodes.append(node)
    nodes_tuple = tuple(nodes)
    nodes_by_key = {node.key: node for node in nodes_tuple}

    link_items: list[ValidatedLink] = []
    pairs: set[tuple[str, str]] = set()
    for record in raw_links:
        from_key = _required_string(record, "from")
        to_key = _required_string(record, "to")
        for ref_field, key in (("from", from_key), ("to", to_key)):
            if key not in keys:
                raise _error(
                    "UNKNOWN_NODE_KEY",
                    f"Узел {key!r} отсутствует в пакете.",
                    node=key,
                    field=ref_field,
                )
        if from_key == to_key:
            raise _error("SELF_LINK", "Узел не может зависеть от самого себя.", node=from_key)
        pair = (from_key, to_key)
        if pair in pairs:
            raise _error(
                "INVALID_NODE_REFERENCE",
                "Связь между этими узлами повторяется.",
                node=from_key,
                field="links",
            )
        pairs.add(pair)
        lag = record.get("lag", 0)
        if type(lag) is not int:
            raise _error(
                "MISSING_REQUIRED_FIELD",
                "Поле 'lag' должно быть целым числом.",
                node=from_key,
                field="lag",
            )
        created_at = record.get("created_at")
        if created_at is not None and not isinstance(created_at, str):
            raise _error(
                "MISSING_REQUIRED_FIELD",
                "Поле 'created_at' должно быть строкой.",
                node=from_key,
                field="created_at",
            )
        from_node = nodes_by_key[from_key]
        to_node = nodes_by_key[to_key]
        if from_node.node_type != "stage" or to_node.node_type != "stage":
            raise _error(
                "INVALID_NODE_REFERENCE",
                "Связь может соединять только этапы и группы.",
                node=from_key,
                field="from" if from_node.node_type != "stage" else "to",
            )
        link_items.append(ValidatedLink(from_key, to_key, lag, created_at or utc_now()))
    links_tuple = tuple(link_items)
    _validate_graph(nodes_tuple, links_tuple)

    node_refs: dict[str, str | None] = {node.key: None for node in nodes_tuple}

    def resolve_pack_or_number(ref: str, field: str, owner: str) -> str | None:
        if ref in node_refs:
            return None
        item = _resolve_existing_node(
            ref,
            numbers,
            node=owner,
            field=field,
            unknown_code="UNKNOWN_NODE_KEY",
        )
        return str(item["id"])

    progress: list[ValidatedProgress] = []
    for record in raw_progress:
        node_ref = _required_string(record, "node")
        node_ref_id = resolve_pack_or_number(node_ref, "node", node_ref)
        text = _required_string(record, "text", node=node_ref)
        created_at = record.get("created_at")
        if created_at is not None and not isinstance(created_at, str):
            raise _error(
                "MISSING_REQUIRED_FIELD",
                "Поле 'created_at' должно быть строкой.",
                node=node_ref,
                field="created_at",
            )
        progress.append(ValidatedProgress(node_ref, node_ref_id, created_at or utc_now(), text))

    custom_fields: list[ValidatedField] = []
    field_pairs: set[tuple[str, str]] = set()
    for record in raw_fields:
        node_ref = _required_string(record, "node")
        node_ref_id = resolve_pack_or_number(node_ref, "node", node_ref)
        field_name = _required_string(record, "field_name", node=node_ref)
        field_type = record.get("field_type", "text")
        if not isinstance(field_type, str) or field_type not in FIELD_TYPES:
            raise _error(
                "INVALID_FIELD_TYPE",
                f"Тип пользовательского поля {field_type!r} не поддерживается.",
                node=node_ref,
                field="field_type",
            )
        value = _required_string(record, "value", node=node_ref)
        pair = (node_ref, field_name)
        if pair in field_pairs:
            raise _error(
                "INVALID_NODE_REFERENCE",
                "Пользовательское поле повторяется в пакете.",
                node=node_ref,
                field="field_name",
            )
        field_pairs.add(pair)
        custom_fields.append(ValidatedField(node_ref, node_ref_id, field_name, field_type, value))

    return ValidatedPack(
        nodes=nodes_tuple,
        links=links_tuple,
        progress_log=tuple(progress),
        custom_fields=tuple(custom_fields),
    )
