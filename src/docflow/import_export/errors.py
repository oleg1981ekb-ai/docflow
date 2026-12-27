"""Machine-readable errors for pack import and JSON serializers."""

from dataclasses import dataclass
from typing import Any

ERROR_EXIT_CODES: dict[str, int] = {
    "OPERATION_ERROR": 1,
    "UNEXPECTED": 1,
    "PACK_VERSION_REQUIRED": 2,
    "UNSUPPORTED_PACK_VERSION": 2,
    "INVALID_DATE_FORMAT": 2,
    "INVALID_DATE_RANGE": 2,
    "INCOMPLETE_DONE": 2,
    "MISSING_REQUIRED_FIELD": 2,
    "INVALID_FIELD_TYPE": 2,
    "DUPLICATE_KEY": 2,
    "UNKNOWN_PARENT_KEY": 2,
    "UNKNOWN_NODE_KEY": 2,
    "INVALID_NODE_REFERENCE": 2,
    "INVALID_NODE_TYPE": 2,
    "GROUP_HAS_DATES": 2,
    "PARENT_IS_LEAF_STAGE": 2,
    "CYCLE_DETECTED": 3,
    "SELF_LINK": 3,
    "TRANSACTION_ACTIVE": 3,
    "ALREADY_DONE": 3,
    "NODE_NOT_FOUND": 3,
    "LINK_NOT_FOUND": 3,
    "PROGRESS_NOT_FOUND": 3,
    "CUSTOM_FIELD_NOT_FOUND": 3,
    "PACK_EMPTY": 0,
    "INVALID_ARGUMENT": 2,
}


@dataclass(frozen=True)
class PackError(Exception):
    """Error that can be emitted directly as a flat JSON object."""

    code: str
    message: str
    exit_code: int
    node: str | None = None
    field: str | None = None

    def __post_init__(self) -> None:
        Exception.__init__(self, self.message)

    def __str__(self) -> str:
        return self.message

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.node is not None:
            result["node"] = self.node
        if self.field is not None:
            result["field"] = self.field
        result["exit_code"] = self.exit_code
        return result


def pack_error(
    code: str,
    message: str,
    *,
    node: str | None = None,
    field: str | None = None,
) -> PackError:
    try:
        exit_code = ERROR_EXIT_CODES[code]
    except KeyError as exc:
        raise ValueError(f"Unknown pack error code: {code}") from exc
    return PackError(code, message, exit_code, node=node, field=field)
