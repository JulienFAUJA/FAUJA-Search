# SPDX-License-Identifier: MPL-2.0
"""Exposition de valeurs et imports de scripts FAUJA, sans dépendance Qt."""

from __future__ import annotations

import json
from pathlib import Path


EXPOSE = "# @EXPOSE"
START = "# >>> IMPORT "
END = "# <<< IMPORT"
PRIVATE = "# │ "
PUBLIC = "# ◆ "
TREE_ROOT = "# ◇ "
TREE = "# ◈ "


class ImportError(ValueError):
    def __init__(self, message: str, line: int = 1):
        self.line = line
        super().__init__(message)


def _attribute_line(line: str) -> bool:
    return line.lstrip().startswith(".") and ":" in line


def _indent(line: str) -> int:
    return len(line[:len(line) - len(line.lstrip(" \t"))].expandtabs(4))


def toggle_exposure(source: str, line_number: int) -> str:
    """Ajoute ou enlève le marqueur associé au champ cliqué."""
    lines = source.splitlines(keepends=True)
    index = line_number - 1
    if not 0 <= index < len(lines) or not _attribute_line(lines[index]):
        raise ImportError("sélectionnez une ligne d'attribut", line_number)
    marker = lines[index][:len(lines[index]) - len(lines[index].lstrip())] + EXPOSE
    if index and lines[index - 1].strip() == EXPOSE:
        del lines[index - 1]
    else:
        lines.insert(index, marker + "\n")
    return "".join(lines)


def _preview_rows(source: str):
    expose_next = False
    tree_depth: int | None = None
    lines = source.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == EXPOSE:
            if tree_depth is not None and _indent(line) <= tree_depth:
                tree_depth = None
            if tree_depth is None:
                expose_next = True
            continue
        if expose_next and not _attribute_line(line):
            raise ImportError("marqueur d'exposition sans attribut")
        if tree_depth is not None and line.strip() and _indent(line) <= tree_depth:
            tree_depth = None
        if expose_next:
            next_line = next((candidate for candidate in lines[index + 1:]
                              if candidate.strip() and candidate.strip() != EXPOSE), None)
            if next_line is not None and _indent(next_line) > _indent(line):
                tree_depth = _indent(line)
                yield index + 1, TREE_ROOT + line
            else:
                yield index + 1, PUBLIC + line
        else:
            yield index + 1, (TREE if tree_depth is not None else PRIVATE) + line
        expose_next = False
    if expose_next:
        raise ImportError("marqueur d'exposition sans attribut")


def _preview_lines(source: str) -> list[str]:
    return [line for _, line in _preview_rows(source)]


def exposed_lines(source: str) -> frozenset[int]:
    """Repère les valeurs modifiables selon les mêmes règles qu'un import IDE."""
    return frozenset(number for number, line in _preview_rows(source)
                     if line.startswith((PUBLIC, TREE)))


def import_block(path: Path, base_dir: Path | None) -> str:
    """Crée le bloc visible à partir du fichier importé."""
    path = path.resolve()
    try:
        source = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise ImportError(f"script importé introuvable : {path}") from error
    reference = str(path)
    if base_dir is not None:
        try:
            reference = str(path.relative_to(base_dir.resolve()))
        except ValueError:
            pass
    lines = [START + json.dumps(reference, ensure_ascii=False), *_preview_lines(source), END]
    return "\n".join(lines) + "\n"


def refresh_import_block(block: str, base_dir: Path) -> str:
    """Relit l'enfant en conservant les valeurs et sous-arbres exposés."""
    lines = block.splitlines()
    if len(lines) < 2 or not lines[0].startswith(START) or lines[-1] != END:
        raise ImportError("bloc d'import invalide")
    try:
        reference = json.loads(lines[0][len(START):])
        if not isinstance(reference, str) or not reference:
            raise ValueError("référence vide")
    except (json.JSONDecodeError, ValueError) as error:
        raise ImportError("référence d'import invalide") from error
    fresh = import_block(base_dir / reference, base_dir)
    old_values: dict[tuple[str, int], str] = {}
    old_trees: dict[tuple[str, int], list[str]] = {}
    counts: dict[str, int] = {}
    tree_counts: dict[str, int] = {}
    index = 1
    while index < len(lines) - 1:
        line = lines[index]
        if line.startswith(TREE_ROOT):
            root = line[len(TREE_ROOT):]
            tree_counts[root] = tree_counts.get(root, 0) + 1
            key = (root, tree_counts[root])
            index += 1
            children = []
            while index < len(lines) - 1 and lines[index].startswith(TREE):
                children.append(lines[index])
                index += 1
            old_trees[key] = children
            continue
        if not line.startswith(PUBLIC):
            index += 1
            continue
        key, colon, value = line[len(PUBLIC):].partition(":")
        if not colon:
            raise ImportError("champ exposé invalide")
        counts[key] = counts.get(key, 0) + 1
        old_values[(key, counts[key])] = value
        index += 1
    refreshed: list[str] = []
    counts.clear()
    tree_counts.clear()
    fresh_lines = fresh.splitlines()
    index = 0
    while index < len(fresh_lines):
        line = fresh_lines[index]
        if line.startswith(TREE_ROOT):
            root = line[len(TREE_ROOT):]
            tree_counts[root] = tree_counts.get(root, 0) + 1
            key = (root, tree_counts[root])
            if key not in old_trees:
                legacy_key = (root.partition(":")[0], tree_counts[root])
                if legacy_key not in old_values:
                    raise ImportError("un bloc exposé a changé dans le script source")
                old_values.pop(legacy_key)
                children = []
                next_index = index + 1
                while next_index < len(fresh_lines) and fresh_lines[next_index].startswith(TREE):
                    children.append(fresh_lines[next_index])
                    next_index += 1
            else:
                children = old_trees.pop(key)
            refreshed.extend((line, *children))
            index += 1
            while index < len(fresh_lines) and fresh_lines[index].startswith(TREE):
                index += 1
            continue
        if line.startswith(PUBLIC):
            key, _, value = line[len(PUBLIC):].partition(":")
            counts[key] = counts.get(key, 0) + 1
            value = old_values.pop((key, counts[key]), value)
            line = PUBLIC + key + ":" + value
        refreshed.append(line)
        index += 1
    if old_values or old_trees:
        raise ImportError("un champ exposé a disparu du script source")
    return "\n".join(refreshed) + "\n"


def _imported_source(preview: list[str], source: str, line: int) -> str:
    current = _preview_lines(source)
    output: list[str] = []
    shown_index = actual_index = 0
    while actual_index < len(current):
        actual = current[actual_index]
        shown = preview[shown_index] if shown_index < len(preview) else ""
        if shown.startswith(PRIVATE) and shown == actual:
            output.append(shown[len(PRIVATE):])
            shown_index += 1
            actual_index += 1
            continue
        if shown.startswith(PUBLIC) and actual.startswith(PUBLIC):
            edited = shown[len(PUBLIC):]
            original = actual[len(PUBLIC):]
            if edited.partition(":")[0] == original.partition(":")[0] and ":" in edited:
                output.append(edited)
                shown_index += 1
                actual_index += 1
                continue
        if shown == actual and actual.startswith(TREE_ROOT):
            output.append(actual[len(TREE_ROOT):])
            shown_index += 1
            actual_index += 1
            while shown_index < len(preview) and preview[shown_index].startswith(TREE):
                output.append(preview[shown_index][len(TREE):])
                shown_index += 1
            while actual_index < len(current) and current[actual_index].startswith(TREE):
                actual_index += 1
            continue
        raise ImportError("structure de l'import modifiée ou import obsolète", line)
    if shown_index != len(preview):
        raise ImportError("structure de l'import modifiée ou import obsolète", line)
    return "\n".join(output) + ("\n" if output else "")


def expand_imports(source: str, base_dir: Path, _stack: frozenset[Path] = frozenset()) -> str:
    """Remplace les blocs visibles par le code importé et ses valeurs publiques."""
    lines = source.splitlines(keepends=True)
    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index].rstrip("\r\n")
        if not line.startswith(START):
            output.append(lines[index])
            index += 1
            continue
        first_line = index + 1
        try:
            reference = json.loads(line[len(START):])
            if not isinstance(reference, str) or not reference:
                raise ValueError("référence vide")
        except (json.JSONDecodeError, ValueError) as error:
            raise ImportError("référence d'import invalide", first_line) from error
        path = (base_dir / reference).resolve()
        if path in _stack:
            raise ImportError(f"import cyclique : {path}", first_line)
        try:
            child = path.read_text(encoding="utf-8-sig")
        except OSError as error:
            raise ImportError(f"script importé introuvable : {path}", first_line) from error
        index += 1
        preview: list[str] = []
        while index < len(lines) and lines[index].rstrip("\r\n") != END:
            preview.append(lines[index].rstrip("\r\n"))
            index += 1
        if index == len(lines):
            raise ImportError("fin du bloc d'import absente", first_line)
        expanded = _imported_source(preview, child, first_line)
        output.append(expand_imports(expanded, path.parent, _stack | {path}))
        index += 1
    return "".join(output)
