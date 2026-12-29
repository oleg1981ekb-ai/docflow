#!/usr/bin/env python3
"""Карточка PR-AUDIT: коммиты, файлы, Allowed, защищённые пути, размер, новые определения."""

from __future__ import annotations

import argparse
import ast
import pathlib
import re
import subprocess
import sys
from typing import Final

SIZE_THRESHOLD: Final = 600
MAX_LIST: Final = 30
MAX_COMMITS: Final = 10
MAX_CARD_LINES: Final = 60


def _git(args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(["git"] + args, capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def _commits(base: str, head: str) -> list[str]:
    rc, out, err = _git(["log", "--format=%h %s", f"{base}..{head}"])
    if rc != 0:
        return []
    return [x for x in out.splitlines() if x.strip()]


def _numstat(base: str, head: str) -> dict[str, tuple[int, int]]:
    rc, out, err = _git(["diff", "--numstat", "--no-renames", f"{base}..{head}"])
    result: dict[str, tuple[int, int]] = {}
    if rc != 0:
        return result
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) >= 3:
            try:
                a = int(parts[0]) if parts[0] != "-" else 0
                d = int(parts[1]) if parts[1] != "-" else 0
            except ValueError:
                continue
            result[parts[2]] = (a, d)
    return result


def _name_status(base: str, head: str) -> dict[str, str]:
    rc, out, err = _git(["diff", "--name-status", "--no-renames", f"{base}..{head}"])
    result: dict[str, str] = {}
    if rc != 0:
        return result
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 1)
        if len(parts) == 2:
            result[parts[1]] = parts[0]
    return result


def _parse_allowed(allowed_str: str | None, pr_body_file: pathlib.Path | None) -> list[str] | None:
    if allowed_str is not None:
        return [p.strip() for p in allowed_str.split(",") if p.strip()]
    if pr_body_file is not None and pr_body_file.exists():
        for line in pr_body_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("ALLOWED:"):
                after = line[len("ALLOWED:") :].strip()
                return [p.strip() for p in after.split(",") if p.strip()]
    return None


def _match(path: str, allowed: list[str]) -> bool:
    for item in allowed:
        if item.endswith("/"):
            if path.startswith(item[:-1]) or path.startswith(item):
                return True
        elif path == item:
            return True
    return False


def _top_level(path: str) -> str:
    part = path.split("/")[0]
    if part in ("src", "tests", "docs", "scripts"):
        return part
    if part == ".github":
        return ".github"
    return "прочее"


def _protected_paths(head: str) -> list[str] | None:
    rc, out, err = _git(["show", f"{head}:AGENTS.md"])
    if rc != 0:
        return None
    for line in out.splitlines():
        if "Без согласия владельца не менять:" in line:
            m = re.search(r"не менять:\s*(.+)", line)
            if m:
                return [p for p in (i.strip().rstrip(".") for i in m.group(1).split(",")) if p]
            return []
    return None


def _ast_names(content: str) -> set[str] | None:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return None
    names: set[str] = set()

    def walk(node: ast.AST, class_path: list[str]) -> None:
        if isinstance(node, ast.ClassDef):
            new_path = class_path + [node.name]
            names.add(".".join(new_path))
            names.add(node.name)
            for item in node.body:
                walk(item, new_path)
        elif isinstance(node, ast.FunctionDef):
            full = (".".join(class_path) + "." + node.name) if class_path else node.name
            names.add(full)
            names.add(node.name)
        for child in ast.iter_child_nodes(node):
            walk(child, class_path)

    walk(tree, [])
    return names


def _short_ref(ref: str) -> str:
    rc, out, err = _git(["rev-parse", "--short=7", ref])
    if rc != 0:
        return ref[:7]
    return out.strip()


def _main(
    base: str,
    head: str,
    allowed_list: list[str] | None,
    out_path: pathlib.Path | None,
    exit_zero: bool,
) -> int:
    lines: list[str] = []
    violations = 0
    warnings = 0

    lines.append("<!-- pr-audit -->")
    lines.append(f"PR-AUDIT: {_short_ref(base)}..{_short_ref(head)}")

    commits = _commits(base, head)
    commit_count = len(commits)
    if commit_count > MAX_COMMITS:
        lines.append(f"{commit_count} коммитов (первые {MAX_COMMITS}):")
        for c in commits[:MAX_COMMITS]:
            lines.append(f"  - {c}")
        lines.append(f"… ещё {commit_count - MAX_COMMITS}")
    else:
        lines.append(f"{commit_count} коммит(ов):")
        for c in commits:
            lines.append(f"  - {c}")

    numstat = _numstat(base, head)
    name_status = _name_status(base, head)
    all_files = sorted(set(numstat) | set(name_status))

    lines.append("статус | путь | +добавлено | −удалено")
    for f in all_files[:MAX_LIST]:
        s = name_status.get(f, "?")
        a, d = numstat.get(f, (0, 0))
        lines.append(f"{s} | {f} | +{a} | −{d}")
    if len(all_files) > MAX_LIST:
        lines.append(f"… ещё {len(all_files) - MAX_LIST}")

    ta = sum(v[0] for v in numstat.values())
    td = sum(v[1] for v in numstat.values())
    lines.append(f"Всего: {len(all_files)} файлов, +{ta}, −{td}")

    dir_counts: dict[str, list[int]] = {}
    for f in all_files:
        tl = _top_level(f)
        if tl not in dir_counts:
            dir_counts[tl] = [0, 0, 0]
        a, d = numstat.get(f, (0, 0))
        dir_counts[tl][0] += 1
        dir_counts[tl][1] += a
        dir_counts[tl][2] += d
    for dir_name in ("src", "tests", "docs", "scripts", ".github", "прочее"):
        if dir_name in dir_counts:
            cnt = dir_counts[dir_name]
            lines.append(f"{dir_name}: {cnt[0]} файлов, +{cnt[1]}, −{cnt[2]}")

    protected = _protected_paths(head)
    if protected is None:
        print("Ошибка: нет строки защищённых путей в AGENTS.md на head", file=sys.stderr)
        return 2

    if allowed_list is None:
        warnings += 1
        lines.append("WARNING: ALLOWED не указан")

    for f in all_files:
        is_prot = any(_match(f, [p]) for p in protected)
        in_allowed = allowed_list is not None and _match(f, allowed_list)
        if is_prot:
            if in_allowed:
                lines.append(f"Защищённый путь, затронут (разрешён): {f}")
            else:
                violations += 1
                lines.append(f"Защищённый путь вне Allowed: {f}")
        elif allowed_list is not None and not in_allowed:
            violations += 1
            lines.append(f"Вне Allowed: {f}")

    src_total = sum(
        numstat[f][0] + numstat[f][1]
        for f in all_files
        if f.split("/")[0] in ("src", "tests", "scripts")
    )
    if src_total > SIZE_THRESHOLD:
        warnings += 1
        lines.append("WARNING: РАЗМЕР: делить задание")

    if commit_count > 1:
        warnings += 1
        lines.append(f"WARNING: несколько коммитов ({commit_count})")

    py_files = sorted(
        f for f in all_files if f.endswith(".py") and name_status.get(f) in ("A", "M")
    )
    test_added: list[str] = []
    test_removed: list[str] = []
    py_def_lines: list[str] = []
    for pf in py_files:
        rc_h, ch, _ = _git(["show", f"{head}:{pf}"])
        if rc_h != 0:
            continue
        nh = _ast_names(ch)
        if nh is None:
            warnings += 1
            lines.append(f"WARNING: не удалось разобрать ast: {pf}")
            continue
        rc_b, cb, _ = _git(["show", f"{base}:{pf}"])
        nb = _ast_names(cb) if rc_b == 0 else set()
        if nb is None:
            nb = set()
        if pf.startswith("tests/"):
            test_added.extend(sorted(n for n in nh - nb if n.startswith("test_")))
            test_removed.extend(sorted(n for n in nb - nh if n.startswith("test_")))
        else:
            for n in sorted(nh - nb):
                py_def_lines.append(f"+{n}")
            for n in sorted(nb - nh):
                py_def_lines.append(f"-{n}")

    if test_added:
        names10 = ", ".join(test_added[:10])
        py_def_lines.insert(0, f"Новых тестов: {len(test_added)}; первые 10: {names10}")
    if test_removed:
        warnings += 1
        py_def_lines.append(f"WARNING: удалённые тесты: {', '.join(test_removed[:10])}")

    lines.extend(py_def_lines)

    final_line = f"ИТОГ: нарушений {violations}, предупреждений {warnings}"
    if len(lines) + 1 > MAX_CARD_LINES:
        keep = MAX_CARD_LINES - 2
        lines = lines[:keep]
        lines.append("… карточка обрезана")
    lines.append(final_line)

    output = "\n".join(lines)
    print(output)
    if out_path is not None:
        out_path.write_text(output + "\n", encoding="utf-8", newline="\n")
    if violations > 0 and not exit_zero:
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="PR-AUDIT карточка")
    parser.add_argument("--base", required=True, help="базовый коммит или ref")
    parser.add_argument("--head", required=True, help="головной коммит или ref")
    parser.add_argument("--allowed", default=None, help="пути через запятую")
    parser.add_argument("--pr-body-file", default=None, help="файл описания PR")
    parser.add_argument("--out", default=None, help="файл для записи карточки")
    parser.add_argument("--exit-zero", action="store_true", help="всегда 0")
    args = parser.parse_args()

    base = args.base
    head = args.head
    out_path = pathlib.Path(args.out) if args.out else None
    pr_body_file = pathlib.Path(args.pr_body_file) if args.pr_body_file else None
    allowed_list = _parse_allowed(args.allowed, pr_body_file)

    rc_base, _, _ = _git(["rev-parse", "--verify", base])
    rc_head, _, _ = _git(["rev-parse", "--verify", head])
    if rc_base != 0 or rc_head != 0:
        print("Ошибка: неверный ref (base или head)", file=sys.stderr)
        return 2

    return _main(base, head, allowed_list, out_path, args.exit_zero)


if __name__ == "__main__":
    sys.exit(main())
