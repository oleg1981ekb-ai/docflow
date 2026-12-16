"""Общие типы результатов и ошибок операций."""

from dataclasses import dataclass


class OperationError(Exception):
    """Ошибка операции с машиночитаемым кодом."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class OperationResult:
    """Идентификаторы изменённой сущности и записи аудита."""

    entity_id: str | None
    audit_id: int


@dataclass(frozen=True)
class GroupPreview:
    """План преобразования этапа в группу без изменений базы."""

    parent_id: str
    will_clear: dict[str, str | int | None]
    incoming_links: list[dict[str, str | int]]
    outgoing_links: list[dict[str, str | int]]
    transfer_incoming: str
