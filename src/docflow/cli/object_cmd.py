"""CLI commands for object management."""

import sqlite3

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
    resolve_node,
)
from docflow.import_export.errors import PackError
from docflow.operations.audit import utc_now
from docflow.operations.errors import OperationError
from docflow.operations.node import node_create

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


def _normalize_db_date(date_str: str) -> str:
    """Normalize a DD.MM.YYYY date string to YYYY-MM-DD."""
    from datetime import datetime

    dt = datetime.strptime(date_str, "%d.%m.%Y")
    return dt.strftime("%Y-%m-%d")


def _find_object_root(
    conn: sqlite3.Connection,
    root_number: str,
) -> dict[str, str | None] | None:
    """Find the root node of an object given its root number."""
    rows = conn.execute(
        "SELECT id, number, name, node_type, parent_id, executor, start_date, end_date "
        "FROM nodes WHERE number = ? OR number LIKE ? OR number LIKE ?",
        (root_number, root_number + ".%", root_number + "#%"),
    ).fetchall()
    if not rows:
        return None
    root_data: dict[str, str | None] = {}
    for row in rows:
        root_data = {
            "id": str(row[0]),
            "number": row[1],
            "name": row[2],
            "node_type": row[3],
            "parent_id": row[4],
            "executor": row[5],
            "start_date": row[6],
            "end_date": row[7],
        }
        if root_data["parent_id"] is None:
            break
    return root_data


def _get_all_nodes_for_object(
    conn: sqlite3.Connection,
    root_number: str,
) -> list[dict[str, str | None]]:
    """Get all nodes belonging to the object with the given root number."""
    rows = conn.execute(
        "SELECT id, number, name, node_type, parent_id, executor, start_date, end_date "
        "FROM nodes WHERE number = ? OR number LIKE ? OR number LIKE ?",
        (root_number, root_number + ".%", root_number + "#%"),
    ).fetchall()
    nodes = []
    for row in rows:
        nodes.append(
            {
                "id": str(row[0]),
                "number": row[1],
                "name": row[2],
                "node_type": row[3],
                "parent_id": row[4],
                "executor": row[5],
                "start_date": row[6],
                "end_date": row[7],
            }
        )
    return nodes


@app.command()
def copy(
    ctx: typer.Context,
    from_number: str = typer.Argument(..., help="Number of the source object's root node"),
    new_number: str = typer.Argument(..., help="Number for the new object's root node"),
    name: str = typer.Argument(..., help="Name for the new object"),
    start: str = typer.Option(..., "--start", help="Start date DD.MM.YYYY (required)"),
    end: str = typer.Option(..., "--end", help="End date DD.MM.YYYY (required)"),
    source_dates: bool = typer.Option(
        False, "--source-dates", help="Copy source dates to children instead of root dates"
    ),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Copy the structure of one object to a new object.

    Copies nodes, executors and links. Root dates come from --start/--end.
    Leaf children get root dates as placeholder (default) or source dates (--source-dates).
    Done marks, confirmation and manual_override are not copied.
    Progress log and custom fields are not copied.
    """
    conn = _open_db(ctx)
    try:
        # Find source object root
        source_root = _find_object_root(conn, from_number)
        if source_root is None:
            handle_error(
                PackError(
                    "OBJECT_NOT_FOUND",
                    f"Объект с номером {from_number} не найден.",
                    exit_code=3,
                )
            )

        # Extract source root fields into local variables
        root_data: dict[str, str | None] = source_root  # type: ignore[assignment]
        source_id = str(root_data["id"])
        source_executor = root_data["executor"]
        # Source dates for --source-dates option

        # Find all nodes in the source object
        all_nodes = _get_all_nodes_for_object(conn, from_number)
        if not all_nodes:
            handle_error(
                PackError(
                    "OBJECT_NOT_FOUND",
                    f"Объект с номером {from_number} не найден.",
                    exit_code=3,
                )
            )

        # Check if new number already exists
        existing = conn.execute(
            "SELECT id FROM nodes WHERE number = ?",
            (new_number,),
        ).fetchone()
        if existing:
            handle_error(
                PackError(
                    "INVALID_DATA",
                    f"Номер {new_number} уже существует.",
                    exit_code=3,
                )
            )

        # Create root node of new object
        # Root dates: mandatory from --start/--end (per ADR-0005 / SPEC §8.1)
        root_result = node_create(
            conn,
            name=name,
            node_type="stage",
            number=new_number,
            start_date=start,
            end_date=end,
            executor=source_executor,
            actor="user",
        )

        # Map old node IDs to new node IDs
        id_map: dict[str, str] = {}
        id_map[str(source_id)] = str(root_result.entity_id)

        # Determine child date source: root dates as placeholder (default),
        # or per-node source dates if --source-dates passed
        child_start, child_end = start, end  # root dates as placeholder

        # Process nodes in topological order (parents before children)
        # Iteratively: create nodes whose parent is already mapped
        pending = all_nodes
        while pending:
            progress = False
            remaining = []
            for node_data in pending:
                old_id = node_data["id"]
                if old_id in id_map:
                    continue
                old_parent_id = node_data["parent_id"]
                if old_parent_id is not None and old_parent_id not in id_map:
                    remaining.append(node_data)
                    continue
                new_parent_id = id_map.get(old_parent_id) if old_parent_id is not None else None
                # Extract fields from node_data with proper types
                node_name: str = node_data["name"] if node_data["name"] else ""
                node_type: str = node_data["node_type"] if node_data["node_type"] else "stage"
                node_executor = node_data["executor"]
                # Create the new node
                # Dates: children get root dates as placeholder (default),
                # or their original source dates with --source-dates
                if source_dates:
                    node_start: str | None = node_data["start_date"]
                    node_end: str | None = node_data["end_date"]
                else:
                    node_start, node_end = child_start, child_end
                result = node_create(
                    conn,
                    name=node_name,
                    node_type=node_type,
                    parent_id=new_parent_id,
                    executor=node_executor,
                    start_date=node_start,
                    end_date=node_end,
                    actor="user",
                    confirm_group=True,
                )
                id_map[old_id] = result.entity_id  # type: ignore[index,assignment]
                progress = True
            if not progress and remaining:
                raise PackError(
                    "INTERNAL_ERROR",
                    "Не удалось упорядочить узлы (циклическая или незамкнутая цепочка parent_id).",
                    exit_code=3,
                )
            pending = remaining

        # Copy links (dependencies) with mapped IDs
        dep_rows = conn.execute("SELECT pred_id, succ_id, lag_days FROM dependencies").fetchall()
        # But we need only links within the source object
        # Actually, let's get all links and filter those where both endpoints are in id_map
        links_copied = 0
        for row in dep_rows:
            pred_id, succ_id, lag_days = row
            if pred_id in id_map and succ_id in id_map:
                conn.execute(
                    "INSERT INTO dependencies (pred_id, succ_id, lag_days, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (id_map[pred_id], id_map[succ_id], lag_days, utc_now()),
                )
                links_copied += 1

        # Root dates were reset when children were added (root becomes a group per SPEC §5.1).
        # Restore them from --start/--end.
        # Normalize DD.MM.YYYY -> YYYY-MM-DD as node_create does.
        root_start = _normalize_db_date(start)
        root_end = _normalize_db_date(end)
        conn.execute(
            "UPDATE nodes SET start_date = ?, end_date = ? WHERE id = ?",
            (root_start, root_end, root_result.entity_id),
        )
        conn.commit()

        # Emit success
        if json_mode:
            emit(
                {
                    "object_copied": True,
                    "from": from_number,
                    "to": new_number,
                    "name": name,
                    "nodes_copied": len(id_map),
                    "links_copied": links_copied,
                },
                json_mode=True,
            )
        else:
            emit(
                {
                    "object_copied": True,
                    "from": from_number,
                    "to": new_number,
                    "name": name,
                    "nodes_copied": len(id_map),
                    "links_copied": links_copied,
                    "message": f"Объект скопирован: {name} (номер {new_number}).",
                }
            )

    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def add(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number, e.g. 5.23.2"),
    name: str = typer.Argument(..., help="Node name"),
    executor: str | None = typer.Option(None, "--executor", help="Executor name"),
    start: str | None = typer.Option(None, "--start", help="Start date DD.MM.YYYY"),
    end: str | None = typer.Option(None, "--end", help="End date DD.MM.YYYY"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Add a new node under the current object."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number, id_flag=False)
        existing = conn.execute("SELECT id FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if existing:
            handle_error(
                PackError(
                    "INVALID_DATA",
                    f"Узел {number} уже существует.",
                    exit_code=3,
                )
            )

        result = node_create(
            conn,
            name=name,
            node_type="stage",
            number=number,
            start_date=start,
            end_date=end,
            executor=executor,
            actor="user",
        )

        if json_mode:
            emit(
                {"node_id": result.entity_id, "number": number, "name": name},
                json_mode=True,
            )
        else:
            emit({"number": number, "name": name, "id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command("list")
def list_objects(
    ctx: typer.Context,
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """List all nodes in the current object."""
    conn = _open_db(ctx)
    try:
        rows = conn.execute(
            "SELECT id, number, name, node_type, start_date, end_date FROM nodes"
        ).fetchall()
        nodes = []
        for row in rows:
            nodes.append(
                {
                    "id": row[0],
                    "number": row[1],
                    "name": row[2],
                    "node_type": row[3],
                    "start_date": row[4],
                    "end_date": row[5],
                }
            )
        if json_mode:
            emit(nodes, json_mode=True)
        else:
            for n in nodes:
                emit(n)
    except PackError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def show(
    ctx: typer.Context,
    id: str | None = typer.Option(None, "--id", help="Node ID (advanced)"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Show a node card (top-level)."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, id or "", id_flag=True)
        row = conn.execute(
            "SELECT id, number, name, node_type, start_date, end_date, parent_id, executor "
            "FROM nodes WHERE id = ?",
            (node_id,),
        ).fetchone()
        if row is None:
            handle_error(
                PackError(
                    "INVALID_DATA",
                    f"Узел с id {id} не найден.",
                    exit_code=3,
                )
            )
        node = {
            "id": row[0],
            "number": row[1],
            "name": row[2],
            "node_type": row[3],
            "start_date": row[4],
            "end_date": row[5],
            "parent_id": row[6],
            "executor": row[7],
        }
        if json_mode:
            emit(node, json_mode=True)
        else:
            emit(node)
    except PackError as e:
        handle_error(e)
    finally:
        conn.close()
