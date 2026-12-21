#!/usr/bin/env python3
"""Генератор docs/STATE.md — вычисляемые факты о репозитории."""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import sys

ROOT: str = str(pathlib.Path(__file__).resolve().parents[1])


def _sha256_8(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def _line_count(path: pathlib.Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def _read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def _extract_main_sha(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- main:"):
            parts = stripped.split(None, 2)
            if len(parts) >= 3:
                return parts[2]
            return ""
    return ""


def _extract_next_items(text: str) -> list[str]:
    items: list[str] = []
    in_next = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped == "## Next":
            in_next = True
            continue
        if in_next:
            if stripped.startswith("## "):
                break
            if stripped.startswith("- "):
                items.append(stripped[2:].strip())
    return items


def _build_adr_table_rows(text: str) -> list[str]:
    rows: list[str] = []
    in_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and "№" in stripped:
            in_table = True
            continue
        if in_table:
            if stripped.startswith("|---"):
                continue
            if stripped.startswith("|"):
                rows.append(stripped)
            else:
                break
    return rows


def _count_adr_files(adr_dir: pathlib.Path) -> int:
    return len([p for p in adr_dir.glob("????.md")])


def _build_instructions(inst_dir: pathlib.Path) -> list[str]:
    lines: list[str] = []
    for f in sorted(inst_dir.glob("*.md")):
        text = _read_text(f)
        updated = "нет"
        fm_match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
        if fm_match:
            for fm_line in fm_match.group(1).splitlines():
                if fm_line.strip().startswith("updated:"):
                    updated = fm_line.split(":", 1)[1].strip()
                    break
        lines.append(f"- {f.name}: updated {updated}")
    return lines


def _build_skills(kilo_skills: pathlib.Path, claude_skills: pathlib.Path) -> list[str]:
    lines: list[str] = []
    for skill_dir in sorted([p for p in kilo_skills.iterdir() if p.is_dir()]):
        claude_dir = claude_skills / skill_dir.name
        if not claude_dir.exists():
            lines.append(f"- {skill_dir.name}: копии идентичны: нет копии")
            continue
        kilo_files = sorted(skill_dir.iterdir())
        claude_files = sorted(claude_dir.iterdir())
        identical = len(kilo_files) == len(claude_files) and all(
            kf.read_bytes() == cf.read_bytes()
            for kf, cf in zip(kilo_files, claude_files, strict=True)
        )
        status = "да" if identical else "нет"
        lines.append(f"- {skill_dir.name}: копии идентичны: {status}")
    return lines


def _build_ci(ci_text: str) -> list[str]:
    lines: list[str] = []
    for line in ci_text.splitlines():
        stripped = line.strip()
        m = re.search(r"run:\s+(.+)$", stripped)
        if m:
            cmd = m.group(1).strip()
            if cmd != "|" and not cmd.startswith("|-") and not cmd.startswith("|+"):
                lines.append(f"- {cmd}")
    return lines


def _build_protected(agents_text: str) -> str:
    for line in agents_text.splitlines():
        if "Без согласия владельца не менять:" in line:
            m = re.search(r"не менять:\s*(.+)", line)
            if m:
                return m.group(1).rstrip(".").strip()
    return ""


def build_state(root: pathlib.Path) -> str:
    lines: list[str] = []
    lines.append("# STATE (сгенерировано)")
    lines.append("Файл собирает scripts/gen_state.py из файлов репозитория. Руками не править.")
    lines.append(
        "Обновить: python scripts/gen_state.py. Проверка: python scripts/gen_state.py --check."
    )
    lines.append("")

    spec_path = root / "docs/SPEC.md"
    lines.append("## SPEC")
    lines.append("- файл: docs/SPEC.md")
    lines.append(f"- sha256 (8): {_sha256_8(spec_path)}")
    lines.append(f"- строк: {_line_count(spec_path)}")
    lines.append("")

    handoff_path = root / "docs/HANDOFF.md"
    handoff_text = _read_text(handoff_path)
    lines.append("## HANDOFF")
    main_sha = _extract_main_sha(handoff_text)
    lines.append(f"- main (точка сверки): {main_sha}")
    next_items = _extract_next_items(handoff_text)
    lines.append("- Next:")
    for item in next_items:
        lines.append(f"  - {item}")
    lines.append("")

    adr_readme_path = root / "docs/adr/README.md"
    adr_text = _read_text(adr_readme_path)
    lines.append("## ADR")
    lines.append("| № | Название | Статус | Дата |")
    for row in _build_adr_table_rows(adr_text):
        lines.append(row)
    adr_dir = root / "docs/adr"
    lines.append(f"- файлов ADR: {_count_adr_files(adr_dir)}")
    lines.append("")

    lines.append("## Инструкции (docs/instructions)")
    inst_dir = root / "docs/instructions"
    for line in _build_instructions(inst_dir):
        lines.append(line)
    lines.append("")

    lines.append("## Скиллы (.kilo/skills и .claude/skills)")
    kilo_skills = root / ".kilo/skills"
    claude_skills = root / ".claude/skills"
    for line in _build_skills(kilo_skills, claude_skills):
        lines.append(line)
    lines.append("")

    lines.append("## Проверки CI")
    ci_yml_path = root / ".github/workflows/ci.yml"
    ci_text = _read_text(ci_yml_path)
    for line in _build_ci(ci_text):
        lines.append(line)
    lines.append("")

    lines.append("## Защищённые файлы")
    agents_path = root / "AGENTS.md"
    agents_text = _read_text(agents_path)
    protected = _build_protected(agents_text)
    lines.append(f"- {protected}")

    return "\n".join(lines) + "\n"


def _write_state(root: pathlib.Path) -> None:
    state_path = root / "docs/STATE.md"
    content = build_state(root)
    state_path.write_text(content, encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Генератор docs/STATE.md")
    parser.add_argument(
        "--check", action="store_true", help="проверить свежесть STATE.md без записи"
    )
    args = parser.parse_args()

    root = pathlib.Path(ROOT)
    state_path = root / "docs/STATE.md"

    try:
        content = build_state(root)
    except FileNotFoundError as exc:
        fname = exc.filename if exc.filename else str(exc)
        print(f"Входной файл не найден: {fname}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Ошибка чтения входного файла: {exc}", file=sys.stderr)
        return 2

    if args.check:
        if not state_path.exists():
            print("STATE.md устарел: выполните python scripts/gen_state.py", file=sys.stderr)
            return 1
        existing = state_path.read_text(encoding="utf-8")
        if existing != content:
            print("STATE.md устарел: выполните python scripts/gen_state.py", file=sys.stderr)
            return 1
        return 0

    _write_state(root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
