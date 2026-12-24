"""Проверки целостности документов: ADR-реестр, пути в документах, копии скиллов, длины."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[2]
AGENTS_PATH: Final = ROOT / "AGENTS.md"
CLAUDE_PATH: Final = ROOT / "CLAUDE.md"
HANDOFF_PATH: Final = ROOT / "docs" / "HANDOFF.md"
ADR_DIR: Final = ROOT / "docs" / "adr"
ADR_README: Final = ADR_DIR / "README.md"
KILO_SKILLS: Final = ROOT / ".kilo" / "skills"
CLAUDE_SKILLS: Final = ROOT / ".claude" / "skills"

RESERVED: Final = {"0007"}  # зарезервирован за TASK 6 (правило реестра ADR)

# Префиксы путей, упоминаемых в документах
PATH_PREFIXES: Final = ("docs/", "src/", "tests/", "scripts/", ".kilo/", ".claude/", ".github/")
PATH_EXTENSIONS: Final = (".md", ".py", ".yml", ".toml", ".sql")

_TOKEN_RE: Final = re.compile(
    r"\b(?:docs|src|tests|scripts|\.kilo|\.claude|\.github)/[A-Za-z0-9_./-]+"
)
_RESERVED_NUM_RE: Final = re.compile(r"^\d{4}$")


def _extract_path_tokens(text: str) -> list[str]:
    """Извлечь токены путей по префиксам, игнорируя шаблоны < > * { } и NNNN."""
    tokens: list[str] = []
    for match in _TOKEN_RE.finditer(text):
        tok = match.group(0)
        # Пропускаем токены с символами < > * { } или шаблоном NNNN
        if any(ch in tok for ch in "<>*{}"):
            continue
        stripped = tok.rstrip(".,;:!?)")
        if _RESERVED_NUM_RE.match(stripped.split("/")[-1]):
            continue
        if not (stripped.endswith(PATH_EXTENSIONS) or stripped.endswith("/")):
            continue
        tokens.append(stripped)
    return tokens


def _doc_files() -> list[Path]:
    files = [AGENTS_PATH, CLAUDE_PATH, HANDOFF_PATH]
    files.extend(sorted((ROOT / "docs" / "instructions").glob("*.md")))
    return [f for f in files if f.is_file()]


def test_adrs_in_registry() -> None:
    """Каждый файл docs/adr/NNNN-*.md есть в таблице docs/adr/README.md."""
    files = sorted(p for p in ADR_DIR.glob("*.md") if re.match(r"^\d{4}-", p.name))
    assert files, "Не найдены ADR-файлы"
    readme_text = ADR_README.read_text(encoding="utf-8")
    for path in files:
        number = path.stem.split("-")[0]
        assert number in RESERVED or _number_in_table(readme_text, number), (
            f"ADR {path.name} отсутствует в таблице {ADR_README}"
        )


def _number_in_table(readme_text: str, number: str) -> bool:
    for line in readme_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if cells and cells[0] == number:
                return True
    return False


def _table_numbers(readme_text: str) -> set[str]:
    numbers: set[str] = set()
    for line in readme_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if cells and re.match(r"^\d{4}$", cells[0]):
                numbers.add(cells[0])
    return numbers


def test_registry_rows_have_files() -> None:
    """Каждая строка таблицы имеет файл, кроме номеров из RESERVED."""
    readme_text = ADR_README.read_text(encoding="utf-8")
    numbers = _table_numbers(readme_text)
    for number in numbers:
        if number in RESERVED:
            continue
        assert (ADR_DIR / f"{number}-x.md").exists() or any(
            p.name.startswith(f"{number}-") for p in ADR_DIR.glob("*.md")
        ), f"Нет файла для строки {number}"


ALLOWLIST_PATH_TOKENS: Final = {"docs/provenance/"}
# Директория архива, не_source требований; проверять только локально.


def test_paths_in_docs_exist() -> None:
    """Для упомянутых путей проверить существование."""
    for f in _doc_files():
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8")
        for tok in _extract_path_tokens(text):
            if tok in ALLOWLIST_PATH_TOKENS:
                continue
            target = ROOT / tok
            assert target.exists(), f"{f}: несуществующий путь {tok}"


def test_skill_copies_identical() -> None:
    """Для каждого каталога в .kilo/skills такой же набор файлов в .claude/skills
    и байты совпадают."""
    assert KILO_SKILLS.is_dir(), ".kilo/skills отсутствует"
    for kilo_dir in sorted(KILO_SKILLS.iterdir()):
        if not kilo_dir.is_dir():
            continue
        claude_dir = CLAUDE_SKILLS / kilo_dir.name
        assert claude_dir.is_dir(), f"Отсутствует каталог {claude_dir}"
        kilo_files = sorted(p.relative_to(kilo_dir) for p in kilo_dir.rglob("*") if p.is_file())
        claude_files = sorted(
            p.relative_to(claude_dir) for p in claude_dir.rglob("*") if p.is_file()
        )
        assert kilo_files == claude_files, (
            f"Несовпадение файлов в {kilo_dir.name}: {kilo_files} vs {claude_files}"
        )
        for rel in kilo_files:
            assert (kilo_dir / rel).read_bytes() == (claude_dir / rel).read_bytes(), (
                f"Файлы {rel} различаются между .kilo/skills/{kilo_dir.name} и "
                f".claude/skills/{kilo_dir.name}"
            )


def test_line_counts() -> None:
    """AGENTS.md не более 45 строк, CLAUDE.md не более 10 строк."""
    agen_lines = len(AGENTS_PATH.read_text(encoding="utf-8").splitlines())
    claude_lines = len(CLAUDE_PATH.read_text(encoding="utf-8").splitlines())
    assert agen_lines <= 45, "AGENTS.md больше 45 строк"
    assert claude_lines <= 10, "CLAUDE.md больше 10 строк"


# Порог покрытия из ci.yml; порог можно только повышать (2026-12-22, TEST-GUARDS-2)
MIN_COVERAGE: Final = 78


def parse_cov_threshold(ci_text: str) -> int | None:
    """Извлечь значение N из --cov-fail-under=N, либо None."""
    match = re.search(r"--cov-fail-under=(\d+)", ci_text)
    if match is None:
        return None
    return int(match.group(1))


def test_ci_workflow_has_cov_threshold() -> None:
    """Порог в .github/workflows/ci.yml найден и не меньше MIN_COVERAGE."""
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    ci_text = ci_path.read_text(encoding="utf-8")
    threshold = parse_cov_threshold(ci_text)
    assert threshold is not None, f"В {ci_path} не найдено --cov-fail-under=N"
    assert threshold >= MIN_COVERAGE, f"Порог {threshold} меньше MIN_COVERAGE {MIN_COVERAGE}"


def test_parse_cov_threshold_missing_returns_none() -> None:
    """Текст без --cov-fail-under даёт None."""
    assert parse_cov_threshold("python -m pytest -q") is None


def test_parse_cov_threshold_parses_70() -> None:
    """Текст с --cov-fail-under=70 даёт 70."""
    assert parse_cov_threshold("run: python -m pytest --cov-fail-under=70") == 70
