"""Ошибки модели графа."""


class GraphError(Exception):
    """Базовая ошибка графа с машиночитаемым кодом."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


class DuplicateNodeError(GraphError):
    """Узел с таким идентификатором уже существует."""

    def __init__(self, node_id: int) -> None:
        super().__init__(f"Идентификатор узла {node_id} повторяется.", "duplicate_node")


class UnknownNodeError(GraphError):
    """Ссылка указывает на неизвестный узел."""

    def __init__(self, node_id: int, relation: str = "узел") -> None:
        super().__init__(f"Неизвестный {relation} с идентификатором {node_id}.", "unknown_node")


class ParentCycleError(GraphError):
    """Иерархия родителей содержит цикл."""

    def __init__(self, cycle: tuple[int, ...]) -> None:
        super().__init__(f"Цикл в иерархии родителей: {cycle}.", "parent_cycle")


class GroupSuccessorError(GraphError):
    """Группа не может быть последователем связи."""

    def __init__(self, node_id: int) -> None:
        super().__init__(
            f"Группа {node_id} не может быть последователем связи.",
            "group_successor",
        )


class DuplicateLinkError(GraphError):
    """Связь с такой парой предшественника и последователя уже существует."""

    def __init__(self, pred: int, succ: int) -> None:
        super().__init__(f"Связь {pred} → {succ} повторяется.", "duplicate_link")


class CycleError(GraphError):
    """Граф зависимостей содержит цикл."""

    def __init__(self, cycle: tuple[int, ...]) -> None:
        super().__init__(f"Цикл зависимостей: {cycle}.", "cycle")
        self.cycle = cycle
