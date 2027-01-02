"""Канонический порядок узлов: SPEC §7.2.

Номер сравнивается по числовым компонентам («5.9» раньше «5.10»);
без номера — по порядку создания внутри родителя (sort_order, created_at, id).
"""

import re

_SPLIT = re.compile(r"[.#]")


def number_sort_key(number: str | None) -> tuple[int, tuple[int, ...]] | None:
    """Ключ числовых компонентов номера; None, если номера нет или он не числовой."""
    if number is None:
        return None
    text = str(number).strip()
    if not text:
        return None
    components = _SPLIT.split(text)
    if not all(part.isdigit() for part in components):
        return None
    return (0, tuple(int(part) for part in components))


def sibling_sort_key(
    number: str | None,
    sort_order: int,
    created_at: str,
    node_id: str,
) -> tuple[int, tuple[int, ...] | tuple[int, str, str]]:
    """Канонический ключ порядка: номер по компонентам, иначе порядок создания."""
    key = number_sort_key(number)
    if key is not None:
        return key
    return (1, (int(sort_order), str(created_at), str(node_id)))
