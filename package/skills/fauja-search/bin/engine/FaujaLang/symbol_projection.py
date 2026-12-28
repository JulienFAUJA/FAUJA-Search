# SPDX-License-Identifier: MPL-2.0
"""Source-accurate Python projections. No import, execution, or symbol resolution."""
from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from functools import cached_property
from itertools import chain
from pathlib import Path
import tokenize

from .code_search import matching_nodes
from .search_contract import collect, relative_name, scalar


@dataclass
class Source:
    relative: str
    text: str

    @cached_property
    def lines(self):
        # Only LF after universal-newline decoding. str.splitlines would split
        # inside a string containing U+2028 and shift every following position.
        return self.text.split("\n")

    def segment(self, node):
        if isinstance(node, ast.Module):
            return self.text
        lines = self.lines[node.lineno - 1:node.end_lineno]
        # CPython AST columns are offsets in UTF-8 bytes even for PEP 263 files.
        lines[-1] = lines[-1].encode()[:node.end_col_offset].decode()
        lines[0] = lines[0].encode()[node.col_offset:].decode()
        return "\n".join(lines)

    def signature(self, node):
        if isinstance(node, ast.Module):
            return ""
        # Stop at the header delimiter, outside brackets and after any return
        # annotation. A colon in a string, parameter, slice or lambda is data.
        start = node.lineno - 1
        lines = self.lines
        first = lines[start].encode()[node.col_offset:].decode()
        stream = chain((first + "\n",), (lines[i] + "\n" for i in range(start + 1, len(lines))))
        depth = 0
        annotation = getattr(node, "returns", None)
        for token in tokenize.generate_tokens(lambda: next(stream, "")):
            if token.type != tokenize.OP:
                continue
            if token.string in ("(", "[", "{"):
                depth += 1
            elif token.string in (")", "]", "}"):
                depth -= 1
            elif token.string == ":" and not depth:
                row, col = token.start
                index = start + row - 1
                current = first if row == 1 else lines[index]
                byte_col = len(current[:col].encode()) + (node.col_offset if row == 1 else 0)
                if annotation and (index + 1, byte_col) < (annotation.end_lineno, annotation.end_col_offset):
                    continue
                if row == 1:
                    return first[:col + 1]
                return "\n".join([first, *lines[start + 1:index], current[:col + 1]])
        raise ValueError("Déclaration Python sans délimiteur")


def _arguments(node):
    if not hasattr(node, "args"):
        return
    args = node.args
    yield from args.posonlyargs
    yield from args.args
    if args.vararg:
        yield args.vararg
    yield from args.kwonlyargs
    if args.kwarg:
        yield args.kwarg


@dataclass
class Symbol:
    source: Source
    node: ast.AST
    qualified: str
    parent: ast.AST | None
    check: object

    @property
    def start(self):
        return getattr(self.node, "lineno", 1)

    @property
    def end(self):
        if isinstance(self.node, ast.Module):
            return len(self.source.lines) - int(self.source.text.endswith("\n") or not self.source.text)
        return self.node.end_lineno

    @property
    def kind(self):
        if isinstance(self.node, ast.Module):
            return "MODULE"
        if isinstance(self.node, ast.ClassDef):
            return "CLASSE"
        kind = "METHODE" if isinstance(self.parent, ast.ClassDef) else "FONCTION"
        return kind + ("_ASYNC" if isinstance(self.node, ast.AsyncFunctionDef) else "")

    def get(self, field):
        node = self.node
        if field == "SOURCE":
            return self.source.relative
        if field in ("LIGNE", "LIGNE_DEBUT"):
            return self.start
        if field == "COLONNE":
            return getattr(node, "col_offset", 0) + 1
        if field == "LIGNE_FIN":
            return self.end
        if field == "NB_LIGNES":
            return self.end - self.start + 1
        if field in ("NOM", "VALEUR"):
            return getattr(node, "name", self.qualified)
        if field == "NOM_QUALIFIE":
            return self.qualified
        if field == "TYPE":
            return self.kind
        if field == "CLASSE_PARENTE":
            return self.parent.name if isinstance(self.parent, ast.ClassDef) else None
        if field == "SIGNATURE":
            return self.source.signature(node)
        if field == "CORPS":
            return self.source.segment(node)
        if field == "DOCSTRING":
            return ast.get_docstring(node, clean=False)
        if field == "DECORATEURS":
            return ["@" + self.source.segment(dec) for dec in getattr(node, "decorator_list", ())]
        if field == "PARAMETRES":
            return [arg.arg for arg in _arguments(node)]
        if field == "ARGUMENTS":
            return [{"nom": arg.arg, "type": self.source.segment(arg.annotation) if arg.annotation else None}
                    for arg in _arguments(node)]
        if field == "RETURN_TYPE":
            returns = getattr(node, "returns", None)
            return self.source.segment(returns) if returns else None
        if field == "IMPORTS":
            return [self.source.segment(item) for item in node.body
                    if isinstance(item, (ast.Import, ast.ImportFrom))]
        if field == "REFERENCES":
            reads = []
            for item in ast.walk(node):
                self.check()
                if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load):
                    reads.append(item)
            return [{"nom": item.id, "ligne": item.lineno}
                    for item in sorted(reads, key=lambda n: (n.lineno, n.col_offset))]
        raise ValueError(f"Champ de symbole inconnu : {field}")

    def row(self, fields, multiple):
        result = {}
        if multiple:
            result = {"source": self.source.relative, "nom_qualifie": self.qualified}
            if "LIGNE" not in fields:
                result["ligne_debut"] = self.start
        for field in fields:
            result[field.lower()] = self.get(field)
        return result


def _render(symbols, selection, exact, skipped):
    first = next(symbols, None)
    if first is None:
        return collect((), selection, "ast")
    if selection.first or selection.limit == 0:
        return collect((first,), selection, "ast", render=lambda s: s.row(selection.fields, False))
    second = next(symbols, None)
    if (exact and second is None and not skipped and len(selection.fields) == 1
            and selection.limit is None and not selection.first):
        return scalar(first.get(selection.fields[0]), selection, "ast")
    multiple = second is not None
    sequence = chain((first, second), symbols) if multiple else (first,)
    return collect(sequence, selection, "ast", render=lambda s: s.row(selection.fields, multiple))


def project_symbols(sources, request, selection, check, *, exact=False, skipped=None, accepts=None):
    """Sources yield (path, Source, parsed AST); failed files are recorded by the reader."""
    from .data_search import reduce_rows
    skipped = [] if skipped is None else skipped
    kind, criteria = request
    mode = selection.aggregate

    def stream():
        for path, source, tree in sources:
            last = 0
            for node, name, parent in matching_nodes(tree, path, kind, criteria, check):
                check()
                if accepts and not accepts(node.name):
                    continue
                if mode in ("EXISTE", "NB_FICHIERS", "FICHIERS"):
                    yield source.relative if mode == "FICHIERS" else 1
                    break
                if mode == "NB_OCCURRENCES":
                    yield 1
                elif mode == "NB_LIGNES_CORRESPONDANTES":
                    start = getattr(node, "lineno", 1)
                    if start != last:
                        last = start
                        yield 1
                else:
                    yield Symbol(source, node, name, parent, check)

    result = (reduce_rows(stream(), selection, "ast") if mode
              else _render(stream(), selection, exact, skipped))
    if not skipped:
        return result
    if mode and mode != "FICHIERS" and not (mode == "EXISTE" and result.value):
        raise ValueError(f"Recherche Python incomplète ({len(skipped)} fichier(s) ignoré(s))")
    return replace(result, truncated=True, total=None, skipped=tuple(skipped))


def search(request, destination, base_dir, selection, check, on_skipped, *, result_root=None):
    from .data_search import ordered_files
    selection.require("code")
    kind, criteria = request
    if kind not in {"MODULE", "CLASSE", "FONCTION"}:
        raise ValueError("Type de déclaration inconnu")
    if destination is not None and not isinstance(destination, str):
        raise ValueError(".DESTINATION exige un chemin")
    check()
    target = ((base_dir or Path.cwd()) / Path(destination or ".").expanduser()).resolve()
    single = target.is_file()
    if (single and target.suffix.casefold() != ".py") or (not single and not target.is_dir()):
        raise ValueError(".DESTINATION exige un fichier Python ou un dossier existant")
    root = result_root if result_root is not None else (target.parent if single else target)
    skipped = []

    def sources():
        paths = (target,) if single else ordered_files(target, True, check, python=True)
        for path in paths:
            check()
            relative = relative_name(path, root)
            try:
                with tokenize.open(path) as file:
                    text = file.read()
                tree = ast.parse(text, filename=str(path))
            except (OSError, UnicodeError, SyntaxError, RecursionError, LookupError) as error:
                if on_skipped:
                    on_skipped(path, error)
                skipped.append(relative)
                continue
            check()
            yield path, Source(relative, text), tree

    exact = single and isinstance(criteria.get("NAME"), str)
    return project_symbols(sources(), request, selection, check, exact=exact, skipped=skipped)
