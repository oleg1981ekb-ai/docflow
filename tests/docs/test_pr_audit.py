"""Тесты scripts/pr_audit.py: карточка PR по одному Git."""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parents[2]
SCRIPT_PATH: pathlib.Path = REPO_ROOT / "scripts" / "pr_audit.py"
AGENTS_LINE: str = (
    "Без согласия владельца не менять: AGENTS.md, CLAUDE.md, docs/SPEC.md, README.md, "
    "pyproject.toml, .gitignore.\n"
)


def _make_git_repo(root: pathlib.Path) -> pathlib.Path:
    subprocess.run(["git", "init"], cwd=root, capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.name", "Test"], cwd=root, capture_output=True, check=True
    )
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=root,
        capture_output=True,
        check=True,
    )
    (root / "AGENTS.md").write_text(AGENTS_LINE)
    return root


def _commit(root: pathlib.Path, message: str) -> str:
    subprocess.run(["git", "add", "-A"], cwd=root, capture_output=True, check=True)
    subprocess.run(["git", "commit", "-m", message], cwd=root, capture_output=True, check=True)
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    )
    return proc.stdout.strip()


def _run(root: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        cwd=root,
        capture_output=True,
        text=True,
    )


class TestAllowedViolations:
    def test_file_outside_allowed_violation(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        (root / "a.py").write_text("x = 1\n")
        base = _commit(root, "base")
        (root / "b.py").write_text("y = 2\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "a.py")
        assert proc.returncode == 1
        assert "Вне Allowed: b.py" in proc.stdout
        assert "ИТОГ: нарушений 1" in proc.stdout

    def test_all_in_allowed_no_violation(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        (root / "a.py").write_text("x = 1\n")
        base = _commit(root, "base")
        (root / "b.py").write_text("y = 2\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "b.py")
        assert proc.returncode == 0
        assert "Вне Allowed" not in proc.stdout

    def test_directory_prefix_allowed(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        (root / "src").mkdir()
        (root / "src" / "mod.py").write_text("x = 1\n")
        base = _commit(root, "base")
        (root / "src" / "new.py").write_text("y = 2\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "src/")
        assert proc.returncode == 0
        assert "Вне Allowed" not in proc.stdout


class TestAllowedSource:
    def test_allowed_not_specified_warning(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        (root / "a.py").write_text("x = 1\n")
        base = _commit(root, "base")
        (root / "b.py").write_text("y = 2\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD")
        assert proc.returncode == 0
        assert "WARNING: ALLOWED не указан" in proc.stdout

    def test_allowed_flag_priority_over_body(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        body = root / "body.md"
        body.write_text("ALLOWED: b.py\n")
        (root / "b.py").write_text("y = 2\n")
        head = _commit(root, "head")
        proc = _run(
            root, "--base", base, "--head", head, "--allowed", "a.py", "--pr-body-file", str(body)
        )
        assert proc.returncode == 1
        assert "Вне Allowed: b.py" in proc.stdout

    def test_allowed_from_body_file(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        body = root / "body.md"
        body.write_text("ALLOWED: b.py, body.md\n")
        (root / "b.py").write_text("y = 2\n")
        head = _commit(root, "head")
        proc = _run(root, "--base", base, "--head", head, "--pr-body-file", str(body))
        assert proc.returncode == 0


class TestProtectedPaths:
    def test_protected_without_allowed_violation(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "AGENTS.md").write_text(AGENTS_LINE + "extra\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD")
        assert proc.returncode == 1
        assert "Защищённый путь вне Allowed: AGENTS.md" in proc.stdout

    def test_protected_with_allowed_marked(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "AGENTS.md").write_text(AGENTS_LINE + "extra\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "AGENTS.md")
        assert proc.returncode == 0
        assert "Защищённый путь, затронут (разрешён): AGENTS.md" in proc.stdout

    def test_protected_gitignore_trailing_dot(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / ".gitignore").write_text("*.pyc\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "docs/")
        assert proc.returncode == 1
        assert "Защищённый путь вне Allowed: .gitignore" in proc.stdout


class TestWarnings:
    def test_two_commits_warning(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "x.txt").write_text("1\n")
        _commit(root, "second")
        (root / "x.txt").write_text("2\n")
        head = _commit(root, "third")
        proc = _run(root, "--base", base, "--head", head, "--allowed", "x.txt")
        assert proc.returncode == 0
        assert "WARNING: несколько коммитов (2)" in proc.stdout
        assert "ИТОГ: нарушений 0, предупреждений 1" in proc.stdout

    def test_size_warning(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "src").mkdir()
        (root / "src" / "big.py").write_text("z = 0\n" + "x = 1\n" * 700)
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "src/big.py")
        assert proc.returncode == 0
        assert "WARNING: РАЗМЕР: делить задание" in proc.stdout


class TestPythonDefs:
    def test_new_def_and_class(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "mod.py").write_text(
            "def new_func(): pass\nclass NewClass:\n    def method(self): pass\n"
        )
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "mod.py")
        assert proc.returncode == 0
        assert "+new_func" in proc.stdout
        assert "+NewClass" in proc.stdout
        assert "+NewClass.method" in proc.stdout

    def test_removed_test_warning(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        (root / "tests").mkdir()
        (root / "tests" / "t.py").write_text("def test_a(): pass\ndef test_b(): pass\n")
        base = _commit(root, "base")
        (root / "tests" / "t.py").write_text("def test_a(): pass\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "tests/t.py")
        assert proc.returncode == 0
        assert "WARNING: удалённые тесты" in proc.stdout

    def test_new_tests_count(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "tests").mkdir()
        (root / "tests" / "t.py").write_text("def test_one(): pass\ndef test_two(): pass\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "tests/t.py")
        assert proc.returncode == 0
        assert "Новых тестов: 2" in proc.stdout


class TestExitCodes:
    def test_exit_zero_on_violation(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "b.py").write_text("y = 2\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "a.py", "--exit-zero")
        assert proc.returncode == 0

    def test_invalid_ref_code_2(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        _commit(root, "base")
        proc = _run(root, "--base", "nonexistent", "--head", "HEAD")
        assert proc.returncode == 2

    def test_card_starts_with_marker(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "a.py").write_text("x = 1\n")
        head = _commit(root, "head")
        proc = _run(root, "--base", base, "--head", head, "--allowed", "a.py")
        assert proc.stdout.startswith("<!-- pr-audit -->")

    def test_card_not_over_60_lines(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "a.py").write_text("x = 1\n")
        head = _commit(root, "head")
        proc = _run(root, "--base", base, "--head", head, "--allowed", "a.py")
        assert len(proc.stdout.splitlines()) <= 60

    def test_determinism(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "a.py").write_text("x = 1\n")
        head = _commit(root, "head")
        p1 = _run(root, "--base", base, "--head", head, "--allowed", "a.py")
        p2 = _run(root, "--base", base, "--head", head, "--allowed", "a.py")
        assert p1.stdout == p2.stdout


class TestCommitLimit:
    def test_twelve_commits_with_rest(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        for i in range(12):
            (root / f"f{i}.txt").write_text(f"{i}\n")
            _commit(root, f"c{i}")
        proc = _run(root, "--base", base, "--head", "HEAD")
        assert proc.returncode == 0
        assert "12 коммитов (первые 10):" in proc.stdout
        assert "… ещё 2" in proc.stdout

    def test_card_limit_many_files(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        (root / "d").mkdir()
        for i in range(45):
            (root / "d" / f"f{i}.txt").write_text("x\n")
        _commit(root, "head")
        proc = _run(root, "--base", base, "--head", "HEAD", "--allowed", "d/")
        assert proc.returncode == 0
        assert len(proc.stdout.splitlines()) <= 60
        assert "… ещё" in proc.stdout


class TestCardHeader:
    def test_header_short_sha_for_branch_ref(self, tmp_path: pathlib.Path) -> None:
        root = _make_git_repo(tmp_path)
        base = _commit(root, "base")
        subprocess.run(["git", "branch", "-m", "work"], cwd=root, capture_output=True, check=True)
        subprocess.run(["git", "branch", "main", base], cwd=root, capture_output=True, check=True)
        (root / "a.py").write_text("x = 1\n")
        head = _commit(root, "head")
        proc = _run(root, "--base", "main", "--head", head, "--allowed", "a.py")
        lines = proc.stdout.splitlines()
        header = lines[1]
        assert re.fullmatch(r"PR-AUDIT: [0-9a-f]{7}\.\.[0-9a-f]{7}", header)
        assert "main.." not in header
        assert "/.." not in header
