"""Тесты scripts/gen_state.py: свежесть, детерминизм, разбор входов, --check, stdlib."""

from __future__ import annotations

import ast
import importlib.util
import pathlib
import shutil
import subprocess
import sys
import types
from typing import Final

import pytest

REPO_ROOT: Final = pathlib.Path(__file__).resolve().parents[2]
SCRIPT_PATH: Final = REPO_ROOT / "scripts" / "gen_state.py"
STATE_PATH: Final = REPO_ROOT / "docs" / "STATE.md"


def _load_gen_state() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("gen_state", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError("cannot load gen_state module from " + str(SCRIPT_PATH))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen_state = _load_gen_state()


def _make_mini_repo(root: pathlib.Path) -> pathlib.Path:
    """Создать минимальное репо со всеми входами gen_state."""
    (root / "docs").mkdir()
    (root / "docs/SPEC.md").write_text("# SPEC\ncontent\n", encoding="utf-8")
    (root / "docs/HANDOFF.md").write_text(
        "# HANDOFF\n\n## State\n- main: abc123\n\n## Next\n- item one\n- item two\n",
        encoding="utf-8",
    )
    (root / "docs/adr").mkdir()
    (root / "docs/adr/README.md").write_text(
        "# ADR Registry\n\n"
        "| № | Title | Status | Date |\n"
        "|---|---|---|---|\n"
        "| 0001 | Test ADR | Accepted | 2026-01-01 |\n"
        "| 0002 | Second | Accepted | 2026-01-02 |\n"
        "\n## Правила\n",
        encoding="utf-8",
    )
    (root / "docs/adr/0001-test-one.md").write_text(
        "---\nstatus: Accepted\n---\n# ADR-1\n", encoding="utf-8"
    )
    (root / "docs/adr/0002-test-two.md").write_text(
        "---\nstatus: Accepted\n---\n# ADR-2\n", encoding="utf-8"
    )
    (root / "docs/instructions").mkdir()
    (root / "docs/instructions/00-report.md").write_text(
        "---\nowner: architect\nupdated: 2026-01-01\n---\n# 00-report\n",
        encoding="utf-8",
    )
    (root / ".kilo/skills/docflow-alpha").mkdir(parents=True)
    (root / ".kilo/skills/docflow-alpha/SKILL.md").write_text("alpha\n", encoding="utf-8")
    (root / ".claude/skills/docflow-alpha").mkdir(parents=True)
    (root / ".claude/skills/docflow-alpha/SKILL.md").write_text("alpha\n", encoding="utf-8")
    (root / ".kilo/skills/docflow-beta").mkdir(parents=True)
    (root / ".kilo/skills/docflow-beta/SKILL.md").write_text("beta-kilo\n", encoding="utf-8")
    (root / ".claude/skills/docflow-beta").mkdir(parents=True)
    (root / ".claude/skills/docflow-beta/SKILL.md").write_text("beta-claude\n", encoding="utf-8")
    (root / ".kilo/skills/docflow-gamma").mkdir(parents=True)
    (root / ".kilo/skills/docflow-gamma/SKILL.md").write_text("gamma\n", encoding="utf-8")
    (root / ".github/workflows").mkdir(parents=True)
    (root / ".github/workflows/ci.yml").write_text(
        "name: CI\n"
        "jobs:\n"
        "  ci:\n"
        "    steps:\n"
        "      - run: ruff check\n"
        "      - run: |\n"
        "          pip install\n"
        "      - run: pytest -q\n",
        encoding="utf-8",
    )
    (root / "AGENTS.md").write_text(
        "# AGENTS\n\n- Без согласия владельца не менять: AGENTS.md, README.md.\n",
        encoding="utf-8",
    )
    return root


@pytest.fixture()
def mini_repo(tmp_path: pathlib.Path) -> pathlib.Path:
    return _make_mini_repo(tmp_path)


@pytest.fixture()
def repo_with_script(tmp_path: pathlib.Path) -> pathlib.Path:
    root = _make_mini_repo(tmp_path)
    (root / "scripts").mkdir()
    shutil.copyfile(SCRIPT_PATH, root / "scripts" / "gen_state.py")
    return root


def _run_script(root: pathlib.Path, *args: str) -> int:
    script = root / "scripts" / "gen_state.py"
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode


def _run_script_output(root: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    script = root / "scripts" / "gen_state.py"
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestStateFresh:
    def test_state_is_fresh(self) -> None:
        expected = gen_state.build_state(REPO_ROOT)
        actual = STATE_PATH.read_text(encoding="utf-8")
        assert actual == expected, "STATE.md устарел: выполните python scripts/gen_state.py"


class TestDeterminism:
    def test_build_state_deterministic(self) -> None:
        first = gen_state.build_state(REPO_ROOT)
        second = gen_state.build_state(REPO_ROOT)
        assert first == second


class TestMiniRepoParsing:
    def test_adr_table_rows(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "| 0001 | Test ADR | Accepted | 2026-01-01 |" in state
        assert "| 0002 | Second | Accepted | 2026-01-02 |" in state
        assert "- файлов ADR: 2" in state

    def test_skill_copies_identical(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "- docflow-alpha: копии идентичны: да" in state

    def test_skill_copies_differ(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "- docflow-beta: копии идентичны: нет" in state

    def test_skill_no_copy(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "- docflow-gamma: копии идентичны: нет копии" in state

    def test_main_sha_parsing(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "- main (точка сверки): abc123" in state

    def test_main_sha_with_comment(self, mini_repo: pathlib.Path) -> None:
        handoff = mini_repo / "docs" / "HANDOFF.md"
        handoff.write_text(
            "# HANDOFF\n\n## State\n- main: abc123 любой комментарий после sha\n",
            encoding="utf-8",
        )
        state = gen_state.build_state(mini_repo)
        assert "- main (точка сверки): abc123" in state
        assert "любой комментарий" not in state

    def test_next_items_parsing(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "  - item one" in state
        assert "  - item two" in state

    def test_protected_files_parsing(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "- AGENTS.md, README.md" in state

    def test_ci_commands_parsing(self, mini_repo: pathlib.Path) -> None:
        state = gen_state.build_state(mini_repo)
        assert "- ruff check" in state
        assert "- pytest -q" in state
        assert "pip install" not in state

    def test_missing_input_exit_code_2(self, repo_with_script: pathlib.Path) -> None:
        (repo_with_script / "docs/SPEC.md").unlink()
        assert _run_script(repo_with_script) == 2

    def test_skill_copies_different_files(self, mini_repo: pathlib.Path) -> None:
        kilo_skill = mini_repo / ".kilo/skills" / "docflow-delta"
        claude_skill = mini_repo / ".claude/skills" / "docflow-delta"
        kilo_skill.mkdir(parents=True)
        claude_skill.mkdir(parents=True)
        (kilo_skill / "a.md").write_text("a\n", encoding="utf-8")
        (kilo_skill / "b.md").write_text("b\n", encoding="utf-8")
        (claude_skill / "a.md").write_text("a\n", encoding="utf-8")
        state = gen_state.build_state(mini_repo)
        assert "- docflow-delta: копии идентичны: нет" in state

    def test_skill_nested_directory(self, mini_repo: pathlib.Path) -> None:
        kilo_skill = mini_repo / ".kilo/skills" / "docflow-epsilon"
        claude_skill = mini_repo / ".claude/skills" / "docflow-epsilon"
        (kilo_skill / "nested").mkdir(parents=True)
        (claude_skill / "nested").mkdir(parents=True)
        (kilo_skill / "nested" / "file.md").write_text("nested\n", encoding="utf-8")
        (claude_skill / "nested" / "file.md").write_text("nested\n", encoding="utf-8")
        (kilo_skill / "nested.md").write_text("same\n", encoding="utf-8")
        (claude_skill / "nested.md").write_text("same\n", encoding="utf-8")
        state = gen_state.build_state(mini_repo)
        assert "- docflow-epsilon: копии идентичны: да" in state

        (claude_skill / "nested.md").write_text("different\n", encoding="utf-8")
        state = gen_state.build_state(mini_repo)
        assert "- docflow-epsilon: копии идентичны: нет" in state


class TestInputErrors:
    def test_missing_main_line(self, repo_with_script: pathlib.Path) -> None:
        handoff = repo_with_script / "docs" / "HANDOFF.md"
        handoff.write_text("# HANDOFF\n\n## Next\n- item one\n", encoding="utf-8")
        proc = _run_script_output(repo_with_script)
        assert proc.returncode == 2
        assert "Не разобран входной файл:" in proc.stderr
        assert str(handoff) in proc.stderr

    def test_main_no_token(self, repo_with_script: pathlib.Path) -> None:
        handoff = repo_with_script / "docs" / "HANDOFF.md"
        handoff.write_text(
            "# HANDOFF\n\n## State\n- main: \n\n## Next\n- item one\n", encoding="utf-8"
        )
        proc = _run_script_output(repo_with_script)
        assert proc.returncode == 2
        assert "Не разобран входной файл:" in proc.stderr
        assert str(handoff) in proc.stderr

    def test_adr_table_missing(self, repo_with_script: pathlib.Path) -> None:
        readme = repo_with_script / "docs" / "adr" / "README.md"
        readme.write_text(
            "# ADR Registry\n\n| № | Title | Status | Date |\n|---|---|---|---|\n\n## Правила\n",
            encoding="utf-8",
        )
        proc = _run_script_output(repo_with_script)
        assert proc.returncode == 2
        assert "Не разобран входной файл:" in proc.stderr
        assert str(readme) in proc.stderr

    def test_protected_missing(self, repo_with_script: pathlib.Path) -> None:
        agents = repo_with_script / "AGENTS.md"
        agents.write_text("# AGENTS\n\nпрочие настройки\n", encoding="utf-8")
        proc = _run_script_output(repo_with_script)
        assert proc.returncode == 2
        assert "Не разобран входной файл:" in proc.stderr
        assert str(agents) in proc.stderr

    def test_no_ci_run(self, repo_with_script: pathlib.Path) -> None:
        ci_yml = repo_with_script / ".github" / "workflows" / "ci.yml"
        ci_yml.write_text(
            "name: CI\njobs:\n  ci:\n    steps:\n      - name: build\n",
            encoding="utf-8",
        )
        proc = _run_script_output(repo_with_script)
        assert proc.returncode == 2
        assert "Не разобран входной файл:" in proc.stderr
        assert str(ci_yml) in proc.stderr


class TestCheckMode:
    def test_check_fresh(self, repo_with_script: pathlib.Path) -> None:
        assert _run_script(repo_with_script) == 0
        assert _run_script(repo_with_script, "--check") == 0

    def test_check_stale(self, repo_with_script: pathlib.Path) -> None:
        assert _run_script(repo_with_script) == 0
        state_path = repo_with_script / "docs" / "STATE.md"
        state_path.write_text("stale\n", encoding="utf-8")
        assert _run_script(repo_with_script, "--check") == 1

    def test_check_missing(self, repo_with_script: pathlib.Path) -> None:
        assert _run_script(repo_with_script, "--check") == 1


class TestStdlibOnly:
    def test_all_imports_stdlib(self) -> None:
        tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_module = alias.name.split(".")[0]
                    assert root_module in sys.stdlib_module_names
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                root_module = node.module.split(".")[0]
                assert root_module in sys.stdlib_module_names


class TestRealRepo:
    def test_real_repo_adr_count(self) -> None:
        state = gen_state.build_state(REPO_ROOT)
        adr_dir = REPO_ROOT / "docs" / "adr"
        expected = len(list(adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md")))
        assert f"- файлов ADR: {expected}" in state
