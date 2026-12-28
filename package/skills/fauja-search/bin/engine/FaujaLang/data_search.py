# SPDX-License-Identifier: MPL-2.0
"""Public entry points for projected FAUJA searches. No UI, SDK or DLL dependency."""
from __future__ import annotations

import os
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
import re
import sys

from .search_contract import (
    NATIVE_BITS, PROVIDERS, VERSION, SearchResult, SearchReturn, collect, relative_name, scalar,
)

__all__ = ["SearchResult", "SearchReturn", "capabilities", "search_regex", "search_code",
           "project_records"]


def search_code(request, destination, base_dir, *, selection, check_cancelled=None, on_skipped=None,
                result_root=None):
    from .symbol_projection import search
    return search(request, destination, base_dir, selection, check_cancelled or (lambda: None),
                  on_skipped, result_root=result_root)


def capabilities(catalog=None, *, signatures=(), provider=None):
    """Snapshot the actual catalog, including user and provider-defined result types."""
    aliases = {"EMPLACEMENT": ["SOURCE", "LIGNE"]}
    if provider is not None:
        if not isinstance(provider, str) or provider not in PROVIDERS:
            raise ValueError("Fournisseur de recherche inconnu")
        available = dict(PROVIDERS[provider])
        return {"version": VERSION, "providers": {provider: available},
                "aliases": {k: v for k, v in aliases.items() if available.keys() >= set(v)}}
    from .catalog import Catalog
    from .operations import WIRE_TYPES
    from .local_schemas import result_field
    from .local_network_results import ROWS, result_schema
    from .return_values import ACTIVE_RESULT_FIELD_TYPES
    from .types import TYPE_PARENTS

    verbs = {}
    types = {name: list(parents) for name, parents in TYPE_PARENTS.items()}
    catalog = catalog or Catalog()
    for verb in catalog.verbs():
        operation = verb.based_on or verb.canonical
        info = {"type": verb.result_type, "origin": verb.origin}
        types.setdefault(verb.result_type, [])
        if verb.app == "fauja" and operation in WIRE_TYPES:
            info["wire"] = WIRE_TYPES[operation]
        verbs[f"{verb.app}.{verb.canonical}"] = info
    variants = {}
    for owner, operation, variant in getattr(catalog.extensions, "routes", {}).values():
        if variant:
            variants[f"{owner}.{variant}"] = {"operation": operation, "type": "ANY"}
    commands = {}
    for signature in signatures:
        commands[signature.command] = {"fields": dict(signature.outputs), "schema": signature.output_schema}
        for value in signature.outputs.values():
            types.setdefault(value, [])
    for fields in PROVIDERS.values():
        for value in fields.values():
            types.setdefault(value, [])
    wire = {key: result_schema(key) if key in ROWS else result_field(key, value)
            for key, value in WIRE_TYPES.items()}
    return {"version": VERSION, "types": types, "verbs": verbs,
            "commands": commands, "variants": variants, "wire_schemas": deepcopy(wire),
            "active_selection": dict(ACTIVE_RESULT_FIELD_TYPES),
            "providers": {name: dict(fields) for name, fields in PROVIDERS.items()},
            "aliases": aliases,
            "native_regex_bits": dict(NATIVE_BITS)}


def _record_keys(names):
    keys = {}
    for name in names:
        if not isinstance(name, str) or name.upper() in keys:
            raise ValueError("Noms de colonnes ambigus")
        keys[name.upper()] = name
    return keys


def project_records(records, selection, *, fields=None, check_cancelled=lambda: None):
    """Project an already authorised provider iterator without invoking the provider.

    The producer owns its schema, filtering and order. Only explicitly named keys
    are read; arbitrary provider values are not coerced or inferred from strings.
    """
    check_cancelled()
    if selection.aggregate or "VALEUR" in selection.fields:
        selection.require("records")
    keys = _record_keys(fields) if fields is not None else None
    if keys is not None and not selection.aggregate and selection.fields != ("VALEUR",):
        if not set(selection.fields) <= keys.keys():
            raise ValueError("Champ absent du contrat fournisseur")

    def project(item):
        if selection.fields == ("VALEUR",):
            return item
        if not isinstance(item, Mapping):
            raise ValueError("Enregistrement nommé attendu")
        names = _record_keys(item) if keys is None else keys
        try:
            return {names[key]: item[names[key]] for key in selection.fields}
        except KeyError as exc:
            raise ValueError(f"Colonne absente : {exc}") from exc

    def rows():
        for item in records:
            check_cancelled()
            yield 1 if selection.aggregate else item
    return reduce_rows(rows(), selection, render=project)


def ordered_files(root, recursive, check, *, python=False):
    """Stable relative order. Fail on traversal errors instead of claiming absence."""
    with os.scandir(root) as entries:
        children = []
        for entry in entries:
            check()
            if entry.is_dir(follow_symlinks=False):
                if recursive and not (hasattr(entry, "is_junction") and entry.is_junction()):
                    children.append((entry.name + "/", True, entry.path))
            elif (not python or entry.name.casefold().endswith(".py")) and entry.is_file(follow_symlinks=False):
                children.append((entry.name, False, entry.path))
    for _, directory, path in sorted(children):
        check()
        if directory:
            yield from ordered_files(path, True, check, python=python)
        else:
            yield Path(path)


def reduce_rows(rows, selection, backend="python", *, render=None):
    operation = selection.aggregate
    if operation == "EXISTE":
        return scalar(next(iter(rows), None) is not None, selection, backend)
    if operation and operation.startswith("NB_"):
        return scalar(sum(rows), selection, backend)
    return collect(rows, selection, backend, render=render)


def _contexts(text, hits, origin, radius):
    from bisect import bisect_left
    breaks = [m.start() for m in re.finditer("\n", text)]
    last = len(breaks) + 1

    def snippet(begin, end):
        left = breaks[begin - 2] + 1 if begin > 1 else 0
        right = breaks[end - 1] if end <= len(breaks) else len(text)
        return {"source": origin, "ligne_debut": begin, "ligne_fin": end, "contexte": text[left:right]}

    begin = end = 0
    for hit, group, _ in hits:
        a, b = hit.span(group)
        first = bisect_left(breaks, a) + 1
        final = bisect_left(breaks, max(a, b - 1)) + 1
        left = max(1, first - radius)
        right = min(max(final, last - int(text.endswith("\n"))), final + radius)
        if begin and left > end:
            yield snippet(begin, end)
            begin = 0
        begin = begin or left
        end = max(end, right)
    if begin:
        yield snippet(begin, end)


def _text_rows(spec, text, origin, selection, check):
    from .regex_search import _text_hits

    fields = selection.fields
    mode = selection.aggregate
    hits = _text_hits(spec, text, need_value="VALEUR" in fields, check_cancelled=check)
    if "CONTEXTE" in fields:
        yield from _contexts(text, hits, origin, selection.context)
        return
    if mode in ("EXISTE", "FICHIERS", "NB_FICHIERS"):
        if next(hits, None) is not None:
            yield origin if mode == "FICHIERS" else 1
        return
    if mode == "NB_OCCURRENCES":
        yield sum(1 for _ in hits)
        return
    line = 1
    cursor = last = line_start = 0
    lines = "LIGNE" in fields or mode == "NB_LIGNES_CORRESPONDANTES"
    columns = "COLONNE" in fields
    for hit, group, value in hits:
        start = hit.start(group)
        if columns:
            newline = text.rfind("\n", cursor, start)
            if newline >= 0:
                line_start = newline + 1
        if lines:
            line += text.count("\n", cursor, start)
        cursor = start
        if mode == "NB_LIGNES_CORRESPONDANTES":
            if last != line:
                last = line
                yield 1
            continue
        row = {}
        for key in fields:
            if key == "SOURCE":
                row["source"] = origin
            elif key == "LIGNE":
                row["ligne"] = line
            elif key == "COLONNE":
                row["colonne"] = 1 + start - line_start
            elif key == "POSITION":
                row["position"] = start
            elif key == "VALEUR":
                row["valeur"] = value
            elif key == "GROUPES":
                row["groupes"] = ({str(g): hit[g] for g in selection.groups}
                                  if selection.groups else hit.groupdict())
            else:
                raise ValueError(f"Retour texte indisponible : {key}")
        yield row


def search_regex(prepared, base_dir, check_cancelled, selection: SearchReturn, *, result_root=None) -> SearchResult:
    """A rejected or failed accelerator discards its complete attempt before Python runs."""
    from .file_ops import _path
    from .regex_search import _resolve, _sources, _PATTERNS

    raw, name, source = prepared
    if name is not None or not source or source[0] not in ("FILE", "FOLDER", "SITE"):
        raise ValueError("Source de recherche attendue")
    check_cancelled()
    spec = _resolve(raw)
    python = spec[0] == "FONCTION_PYTHON"
    selection.require("python_pattern" if python else "regex")
    if not python:
        compiled = re.compile(spec[1] if spec[0] == "CUSTOM" else _PATTERNS[spec[0]],
                              0 if spec[0] == "CUSTOM" else re.IGNORECASE)
        for group in selection.groups:
            if (group > compiled.groups if type(group) is int else group not in compiled.groupindex):
                raise ValueError(f"Capture inconnue : {group}")
    kind, value, recursive = source
    path = None if kind == "SITE" else _path(value, base_dir, kind).absolute()
    # Keep the traversal within the selected source. An explicitly supplied
    # output root only changes the path representation, before applying budgets.
    root = result_root if result_root is not None else (path.parent if kind == "FILE" else path)

    def files():
        if kind == "FILE":
            yield path
        elif kind == "FOLDER":
            yield from ordered_files(path, recursive, check_cancelled, python=python)

    if (not python and kind != "SITE" and sys.platform == "win32"
            and os.environ.get("FAUJA_DISABLE_NATIVE") != "1"
            and all(f in NATIVE_BITS for f in selection.fields)):
        from . import regex_projection
        result = regex_projection.try_project(spec, files, root, kind, selection, check_cancelled)
        if result is not None:
            return result

    sources = _sources(source, base_dir, python, check_cancelled, files=files())
    if python:
        import ast
        from .regex_search import _accepts
        from .symbol_projection import Source, project_symbols

        def symbols():
            for origin, text in sources:
                check_cancelled()
                path = Path(origin)
                yield path, Source(relative_name(path, root), text), ast.parse(text, filename=origin)

        return project_symbols(symbols(), ("FONCTION", {}), selection, check_cancelled, accepts=_accepts(spec))

    needs_origin = bool(set(selection.fields).intersection(("FICHIERS", "SOURCE", "CONTEXTE")))
    def rows():
        for origin, text in sources:
            check_cancelled()
            relative = (origin if kind == "SITE" else relative_name(origin, root)) if needs_origin else None
            yield from _text_rows(spec, text, relative, selection, check_cancelled)

    return reduce_rows(rows(), selection)
