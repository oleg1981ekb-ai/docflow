"""Проверка изоляции расчётного ядра от внешних слоёв."""

import ast
import sys
from pathlib import Path


def _resolve_import(module: str | None, level: int) -> str:
    if level == 0:
        return module or ""
    package = ("docflow", "core")
    base = package[: len(package) - level + 1]
    suffix = tuple(module.split(".")) if module else ()
    return ".".join((*base, *suffix))


def test_core_imports_only_standard_library_and_core() -> None:
    core_dir = Path(__file__).resolve().parents[2] / "src" / "docflow" / "core"
    for path in sorted(core_dir.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_modules: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported_modules.append(_resolve_import(node.module, node.level))

        for module in imported_modules:
            top_level = module.partition(".")[0]
            allowed = (
                top_level in sys.stdlib_module_names
                or module == "docflow.core"
                or module.startswith("docflow.core.")
            )
            assert allowed, f"{path.name}: запрещён импорт {module}"
