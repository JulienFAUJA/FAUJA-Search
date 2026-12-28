# SPDX-License-Identifier: MPL-2.0
"""Modifications ciblées de source FAUJA pour le créateur visuel, sans Qt."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .catalog import AttributeDef, Catalog, VerbDef
from .core import Attribute, Instruction, parse
from .imports import END, PUBLIC, START, TREE, import_block
from .types import DimensionsValue


@dataclass(frozen=True)
class ImportedField:
    line: int
    name: str
    value: str


@dataclass(frozen=True)
class ImportedBlock:
    line: int
    reference: str
    fields: tuple[ImportedField, ...]


def _line_depth(line: str) -> int:
    return len(line[:len(line) - len(line.lstrip(" \t"))].expandtabs(4)) // 4


def _format_value(value: str, quoted: bool) -> str:
    return json.dumps(value, ensure_ascii=False) if quoted else value


class ScriptDraft:
    """Garde la source intacte hors des lignes explicitement éditées."""

    def __init__(self, source: str, catalog: Catalog | None = None, *, language=None):
        self.source = source
        self.catalog = catalog or Catalog()
        self.language = language

    def name(self, definition):
        from .languages import display_spelling
        if self.language:
            return display_spelling(definition, self.language) or definition.canonical
        return definition.canonical

    def actions(self) -> tuple[Instruction, ...]:
        return parse(self.source)

    def _newline(self) -> str:
        return "\r\n" if "\r\n" in self.source else "\n"

    def imports(self) -> tuple[ImportedBlock, ...]:
        blocks: list[ImportedBlock] = []
        current: list[ImportedField] | None = None
        start = 0
        reference = ""
        for number, line in enumerate(self.source.splitlines(), 1):
            if line.startswith(START):
                start = number
                reference = json.loads(line[len(START):])
                current = []
            elif line == END and current is not None:
                blocks.append(ImportedBlock(start, reference, tuple(current)))
                current = None
            elif current is not None and line.startswith((PUBLIC, TREE)):
                content = line[len(PUBLIC):]
                name, _, value = content.lstrip().partition(":")
                current.append(ImportedField(number, name.removeprefix("."), value.strip()))
        return tuple(blocks)

    def _verb(self, action: int) -> tuple[Instruction, VerbDef]:
        instruction = self.actions()[action]
        verb = self.catalog.resolve_verb(instruction.verb)
        if verb is None:
            raise ValueError(f"verbe inconnu : {instruction.verb}")
        return instruction, verb

    @staticmethod
    def _attribute(instruction: Instruction, path: tuple[int, ...]) -> Attribute:
        items = instruction.attributes
        for index in path:
            if not 0 <= index < len(items):
                raise ValueError(f"Attribut parent absent au chemin {path}")
            item = items[index]
            items = item.children
        return item

    def _definition(self, instruction: Instruction, verb: VerbDef,
                    path: tuple[int, ...]) -> tuple[AttributeDef, tuple[str, ...]]:
        names: list[str] = []
        for depth in range(1, len(path) + 1):
            item = self._attribute(instruction, path[:depth])
            definition = next((option for option in self._context_options(instruction, verb, tuple(names))
                               if item.name in option.names), None)
            if definition is None:
                raise ValueError(f"attribut incompatible : {item.name}")
            names.append(definition.canonical)
        return definition, tuple(names)

    def _context_options(self, instruction: Instruction, verb: VerbDef,
                         names: tuple[str, ...]) -> tuple[AttributeDef, ...]:
        if verb.canonical == "SET" and names[:1] == ("HIDDEN",):
            base = next((item.value for item in instruction.attributes
                         if self.catalog.resolve_attribute(verb, (), item.name) is not None
                         and self.catalog.resolve_attribute(verb, (), item.name).canonical == "BASED_ON"), None)
            base_verb = self.catalog.resolve_verb(base or "")
            return self.catalog.attributes(base_verb, names[1:]) if base_verb else ()
        return self.catalog.attributes(verb, names)

    def available_attributes(self, action: int, parent: tuple[int, ...] = ()) -> tuple[AttributeDef, ...]:
        instruction, verb = self._verb(action)
        if parent:
            parent_node = self._attribute(instruction, parent)
            if parent_node.value is not None:
                return ()
            _, names = self._definition(instruction, verb, parent)
            options = self._context_options(instruction, verb, names)
            existing = parent_node.children
        else:
            options = self._context_options(instruction, verb, ())
            existing = instruction.attributes
        used = {item.name for item in existing}
        if verb.canonical == "IF" and not parent and any(
                field.canonical in {"TEST", "ALL", "ANY", "NOT"} for name in used
                if (field := self.catalog.resolve_attribute(verb, (), name)) is not None):
            options = tuple(option for option in options if option.canonical not in
                            {"TEST", "ALL", "ANY", "NOT"})
        return tuple(option for option in options if option.repeatable or
                     not any(name in used for name in option.names))

    def add_action(self, name: str) -> None:
        verb = self.catalog.resolve_verb(name)
        if verb is None or not verb.executable:
            raise ValueError(f"action non exécutable : {name}")
        newline = self._newline()
        required = [f"    .{self.name(item)}:{newline}" for item in self.catalog.attributes(verb)
                    if item.required]
        if verb.canonical == "IF":
            test = self.catalog.resolve_attribute(verb, (), "TEST")
            value = self.catalog.resolve_attribute(verb, ("TEST",), "VALUE")
            equals = self.catalog.resolve_attribute(verb, ("TEST",), "EQUALS")
            required = [f"    .{self.name(test)}:{newline}", f"        .{self.name(value)}:{newline}",
                        f"        .{self.name(equals)}:{newline}", *required]
        prefix = "" if not self.source else ("" if self.source.endswith("\n") else newline) + newline
        self.source += prefix + self.name(verb) + ":" + newline + "".join(required)

    def add_import(self, path: Path, base_dir: Path | None) -> None:
        newline = self._newline()
        prefix = "" if not self.source else ("" if self.source.endswith("\n") else newline) + newline
        self.source += prefix + import_block(path, base_dir).replace("\n", newline)

    def _item_spans(self) -> list[tuple[str, int, int]]:
        markers = [("action", item.line - 1) for item in self.actions()]
        markers += [("import", item.line - 1) for item in self.imports()]
        markers.sort(key=lambda entry: entry[1])
        size = len(self.source.splitlines(keepends=True))
        return [(kind, start, markers[index + 1][1] if index + 1 < len(markers) else size)
                for index, (kind, start) in enumerate(markers)]

    def remove_action(self, action: int) -> None:
        _, start, end = [span for span in self._item_spans() if span[0] == "action"][action]
        lines = self.source.splitlines(keepends=True)
        self.source = "".join(lines[:start] + lines[end:])

    def remove_import(self, index: int) -> None:
        _, start, end = [span for span in self._item_spans() if span[0] == "import"][index]
        lines = self.source.splitlines(keepends=True)
        self.source = "".join(lines[:start] + lines[end:])

    def move_action(self, action: int, direction: int) -> None:
        actions = [span for span in self._item_spans() if span[0] == "action"]
        target = action + direction
        if target < 0 or target >= len(actions) or abs(direction) != 1:
            raise ValueError("déplacement impossible")
        first, second = sorted((actions[action], actions[target]), key=lambda item: item[1])
        lines = self.source.splitlines(keepends=True)
        left = lines[first[1]:first[2]]
        middle = lines[first[2]:second[1]]
        right = lines[second[1]:second[2]]
        self.source = "".join(lines[:first[1]] + right + middle + left + lines[second[2]:])

    def add_attribute(self, action: int, parent: tuple[int, ...], name: str) -> None:
        instruction, _ = self._verb(action)
        option = next((item for item in self.available_attributes(action, parent)
                       if name in item.names), None)
        if option is None:
            raise ValueError(f"attribut indisponible : {name}")
        lines = self.source.splitlines(keepends=True)
        if parent:
            root = self._attribute(instruction, parent)
            depth = _line_depth(lines[root.line - 1]) + 1
            insert_at = root.line
        else:
            depth = 1
            insert_at = instruction.line
        while insert_at < len(lines):
            candidate = lines[insert_at]
            if candidate.startswith(START):
                break
            if candidate.strip() and not candidate.lstrip().startswith("#") and \
                    _line_depth(candidate) < depth:
                break
            insert_at += 1
        if insert_at and not lines[insert_at - 1].endswith(("\n", "\r")):
            lines[insert_at - 1] += self._newline()
        lines.insert(insert_at, "    " * depth + f".{self.name(option)}:" + self._newline())
        self.source = "".join(lines)

    def set_value(self, action: int, path: tuple[int, ...], value: str,
                  *, quoted: bool = True) -> None:
        instruction, _ = self._verb(action)
        attribute = self._attribute(instruction, path)
        if value and attribute.children:
            raise ValueError("un champ avec des sous-champs ne peut pas avoir de valeur")
        lines = self.source.splitlines(keepends=True)
        old = lines[attribute.line - 1]
        head, separator, _ = old.rstrip("\r\n").partition(":")
        if not separator:
            raise ValueError("ligne d'attribut introuvable")
        ending = "\r\n" if old.endswith("\r\n") else "\n" if old.endswith("\n") else ""
        lines[attribute.line - 1] = head + ":" + (" " + _format_value(value, quoted) if value else "") + ending
        self.source = "".join(lines)

    def set_dimensions(self, action: int, path: tuple[int, ...],
                       dimensions: DimensionsValue) -> None:
        """Fill WIDTH/HEIGHT equalities under an existing DIMENSIONS field.

        Other dimensions predicates and siblings remain untouched. Edits are
        staged so an incompatible target does not partially change the draft.
        """
        if not isinstance(dimensions, DimensionsValue):
            raise TypeError("dimensions attendues")
        if not path:
            raise ValueError("un chemin d'attribut DIMENSIONS est attendu")
        staged = ScriptDraft(self.source, self.catalog)
        instruction, verb = staged._verb(action)
        target = staged._attribute(instruction, path)
        definition, _ = staged._definition(instruction, verb, path)
        if definition.canonical != "DIMENSIONS" or target.value is not None:
            raise ValueError("un champ DIMENSIONS sans valeur est attendu")
        for component, value in dimensions.script_components().items():
            staged._set_dimension_component(action, path, component, value)
        self.source = staged.source

    def _set_dimension_component(self, action: int, parent: tuple[int, ...],
                                 component: str, value: str) -> None:
        instruction, verb = self._verb(action)
        root = self._attribute(instruction, parent)
        _, names = self._definition(instruction, verb, parent)
        index = next((index for index, child in enumerate(root.children)
                      if (definition := self.catalog.resolve_attribute(verb, names, child.name))
                      is not None and definition.canonical == component), None)
        if index is None:
            self.add_attribute(action, parent, component)
            instruction, verb = self._verb(action)
            root = self._attribute(instruction, parent)
            index = next(index for index, child in enumerate(root.children)
                         if child.name == component)
        path = (*parent, index)
        node = self._attribute(instruction, path)
        if node.value is not None:
            self.set_value(action, path, "")
            node = self._attribute(self.actions()[action], path)
        if len(node.children) > 1:
            raise ValueError(f"{component} possède plusieurs conditions")
        if node.children:
            operator = node.children[0]
            if operator.children:
                raise ValueError(f"{component} possède une condition imbriquée")
            if operator.name != "EQUALS":
                lines = self.source.splitlines(keepends=True)
                original = lines[operator.line - 1]
                indent = original[:len(original) - len(original.lstrip(" \t"))]
                ending = "\r\n" if original.endswith("\r\n") else "\n" if original.endswith("\n") else ""
                lines[operator.line - 1] = indent + ".EQUALS:" + ending
                self.source = "".join(lines)
        if not self._attribute(self.actions()[action], path).children:
            self.add_attribute(action, path, "EQUALS")
        self.set_value(action, (*path, 0), value, quoted=False)

    def remove_attribute(self, action: int, path: tuple[int, ...]) -> None:
        instruction, _ = self._verb(action)
        attribute = self._attribute(instruction, path)
        lines = self.source.splitlines(keepends=True)
        start = attribute.line - 1
        depth = _line_depth(lines[start])
        end = start + 1
        while end < len(lines):
            line = lines[end]
            if line.startswith(START):
                break
            if line.strip() and not line.lstrip().startswith("#") and _line_depth(line) <= depth:
                break
            end += 1
        self.source = "".join(lines[:start] + lines[end:])

    def set_import_value(self, block: int, field: int, value: str,
                         *, quoted: bool = True) -> None:
        selected = self.imports()[block].fields[field]
        lines = self.source.splitlines(keepends=True)
        old = lines[selected.line - 1]
        prefix = PUBLIC if old.startswith(PUBLIC) else TREE
        head, separator, _ = old[len(prefix):].rstrip("\r\n").partition(":")
        if not separator:
            raise ValueError("champ importé introuvable")
        ending = "\r\n" if old.endswith("\r\n") else "\n" if old.endswith("\n") else ""
        lines[selected.line - 1] = prefix + head + ":" + \
            (" " + _format_value(value, quoted) if value else "") + ending
        self.source = "".join(lines)
