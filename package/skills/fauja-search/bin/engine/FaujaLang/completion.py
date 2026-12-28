# SPDX-License-Identifier: MPL-2.0
"""Complétion contextuelle des scripts et commandes FAUJA."""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import replace
from functools import cached_property, lru_cache
from math import dist, sqrt
from threading import RLock
from types import MappingProxyType, SimpleNamespace

from .catalog import AttributeDef, Catalog, VerbDef, key
from .command_words import boolean_options, is_extension_constant, lex_words
from .euclidean_writing import KeyboardGeometry, resolve_layout, supports_keyboard_word
from .script_forms import SCRIPT_FORMS
from .types import COMMON_FILE_EXTENSIONS, is_assignable, normalize_type
from .voice_catalog import voice_options
from .value_expressions import (criterion_type, compatible_child, continuations,
                                NUMERIC_OPS, TEXT_OPS, selector_kind, scalar_kind)


_CONTEXT_CACHE = OrderedDict()
_REFERENCE_CACHE = OrderedDict()
_CONTEXT_LOCK = RLock()


def _schema_cached(cache, prior, root, catalog, compute):
    """Cache borné de données statiques ; aucune option dynamique n'y entre."""
    identity = catalog.schema_identity
    cache_key = (identity, prior, root)
    if len(prior) > 1_000_000:
        return compute()
    with _CONTEXT_LOCK:
        if cache_key in cache:
            cache.move_to_end(cache_key)
            return cache[cache_key]
    result = compute()
    if catalog.schema_identity is identity:
        with _CONTEXT_LOCK:
            cache[cache_key] = result
            cache.move_to_end(cache_key)
            while len(cache) > 8 or sum(len(entry[1]) for entry in cache) > 2_000_000:
                cache.popitem(last=False)
    return result


class _CompletionIndex:
    """One vector per eligible spelling. No persistent IDs or mutable query state."""

    def __init__(self, names, layout):
        self.keyboard = KeyboardGeometry.from_layout(layout)
        self.names = names

    @cached_property
    def vectors(self):
        import numpy as np
        return np.asarray([self.keyboard.embed(name) for name in self.names], dtype="float32")

    @cached_property
    def _rows(self):
        return tuple(tuple(self.keyboard.embed(name)) for name in self.names)

    def menu_distances(self, typed):
        # Menus need all distances, then apply their own language/alias ordering.
        # Avoid a redundant sort and loading BLAS for a handful of spellings.
        if len(self.names) > 512:
            return {hit["word"]: hit["distance"] for hit in self.suggest(typed, limit=len(self.names))}
        end = 3 * len(typed)
        query = tuple(self.keyboard.embed(typed)[:end])
        return {name: dist(query, row[:end]) for name, row in zip(self.names, self._rows)}

    def suggest(self, typed, *, limit):
        import faiss
        import numpy as np

        query = np.asarray([self.keyboard.embed(typed)], dtype="float32")
        # Every key is closer to every other key than to zero (radius 20).
        # A shorter prefix pays for missing keys, a longer one for extra keys.
        # The best prefix thus ends at min(len(typed), len(word)).
        prefixes = self.vectors.copy()
        prefixes[:, 3 * len(typed):] = 0
        distances, indices = faiss.knn(query, prefixes, min(limit, len(self.names)))
        return [{"word": self.names[i], "distance": sqrt(float(d))}
                for d, i in zip(distances[0], indices[0])]


@lru_cache(maxsize=32)
def _completion_index(names: tuple[str, ...], layout: str) -> _CompletionIndex:
    return _CompletionIndex(names, layout)


def _reply(kind: str, start: int, end: int, suggestions: list[dict],
           context: dict | None = None, diagnostics: list[dict] | None = None) -> dict:
    return {"kind": kind, "replace": {"start": start, "end": end},
            "context": context or {}, "suggestions": suggestions,
            "diagnostics": diagnostics or []}


def _class_reply(prefix, cursor, context, language, diagnostics=None, *, attributes=None):
    from .nudenet_classes import CLASSES, class_suggestions, localized_class

    opening = prefix.rfind("[")
    if opening > prefix.rfind("]"):
        start = cursor - len(prefix) + opening
        terms = lex_words(prefix[opening:], partial=True)
        choices = [localized_class(name, language) for name in CLASSES]
        if (language in {"FR", "EN"} and len(terms) > 1 and terms[-1].kind == "word"
                and not any(name.startswith(terms[-1].value.upper()) for name in choices)):
            choices.extend(localized_class(name, "EN" if language == "FR" else "FR") for name in CLASSES)
        used = {localized_class(t.value.upper(), "EN") for t in terms[:-1] if t.kind in {"word", "string"}}
        reply = _constant_list_reply(terms, cursor, context, offset=start, diagnostics=diagnostics,
                                     choices=[c for c in choices if localized_class(c, "EN") not in used])
        return reply or _reply("none", cursor, cursor, [], context, diagnostics)
    if prefix.endswith((")", "]")):
        return _reply("none", cursor, cursor, [], context, diagnostics)
    fragment, options, complete = class_suggestions(prefix, language)
    start = cursor - len(fragment)
    suggestions = [{"canonical": name, "kind": "value", "insert_text": name,
                    "display_name": name, "summary": "", "origin": "contract"} for name in options]
    if complete and attributes and (not fragment or not suggestions or prefix.startswith(('"', "'"))):
        reply = attributes(fragment, start)
        if fragment and suggestions and reply["suggestions"]:
            return reply
        reply["suggestions"][:0] = suggestions
        return reply
    return _reply("value", start, cursor, suggestions, {**context, "nudenet_expression": True}, diagnostics)


def _criterion_reply(prefix, cursor, context, kind, name, language, matching, layout,
                     diagnostics=None, attributes=None):
    start = cursor - len(prefix)
    if kind == "EXT" and prefix.rfind("[") > prefix.rfind("]"):
        opening = prefix.rfind("[")
        return _constant_list_reply(lex_words(prefix[opening:], partial=True), cursor, context,
                                    matching=matching, layout=layout, offset=start + opening,
                                    diagnostics=diagnostics)
    result = continuations(prefix, kind, language, ordered=name not in NUMERIC_OPS | TEXT_OPS | {"NOT_EQUALS"})
    if result is None:
        return None
    fragment, options, operand, complete = result
    start = cursor - len(fragment)
    items = [{"canonical": op, "kind": "value", "insert_text": op, "display_name": op,
              "summary": "", "origin": "builtin"} for op in options]
    if kind == "EXT" and operand and (not fragment or fragment == "." or is_extension_constant(fragment)):
        constants = _extension_items(fragment, matching="prefix" if items else matching, layout=layout)
        items = constants + items
    if complete and attributes and (not fragment or not items):
        reply = attributes(fragment, start)
        reply["suggestions"][:0] = items
        return reply
    if not items and len(prefix) == len(fragment):
        return None
    return _reply("value", start, cursor, items, {**context, "value_expression": True}, diagnostics)


def _extension_items(prefix, *, matching, layout, used=()):
    dot = "." if prefix.startswith(".") else ""
    query = prefix.removeprefix(".")
    available = tuple(extension for extension in COMMON_FILE_EXTENSIONS if extension not in used)
    matches = [extension for extension in available if extension.startswith(query.upper())]
    correction = ""
    if not matches and matching == "euclidean" and query:
        definitions = [SimpleNamespace(canonical=name, names=(name,), summary="", languages=())
                       for name in available]
        matches = [item["insert_text"] for item in _items(definitions, query, "value", matching=matching, layout=layout)]
        correction = " · Correction clavier"
    return [{"canonical": dot + name, "kind": "value", "insert_text": dot + name,
             "display_name": dot + name + correction, "summary": "", "origin": "builtin"} for name in matches]


def _constant_list_reply(tokens, cursor, context, *, matching="prefix", layout="azerty", offset=0,
                         diagnostics=None, choices=()):
    """Complete the current constant in an unfinished list, omitting earlier selections."""
    items = tokens[1:]
    used = set()
    start, prefix = cursor, ""
    for index, token in enumerate(items):
        if index % 2:
            if token.kind != ",":
                return None
        elif token.kind == "word" and index == len(items) - 1 and token.end + offset == cursor:
            start, prefix = token.start + offset, token.value
        elif (token.kind == "word" and is_extension_constant(token.value)
              or token.kind == "string" and token.closed):
            used.add(token.value.lstrip(".").upper())
        else:
            return None
    if len(items) % 2 and start == cursor:
        return None
    if choices:
        suggestions = [{"canonical": name, "kind": "value", "insert_text": name, "display_name": name,
                        "summary": "", "origin": "contract"} for name in choices
                       if name not in used and name.startswith(prefix.upper())]
    else:
        suggestions = _extension_items(prefix, matching=matching, layout=layout, used=used)
    return _reply("value", start, cursor, suggestions,
                  {**context, "enum_list" if choices else "extension_list": True}, diagnostics)


def _one_insertion_or_swap(first: str, second: str) -> bool:
    shorter, longer = (first, second) if len(first) <= len(second) else (second, first)
    if len(longer) - len(shorter) > 1:
        return False
    mismatch = next((index for index, (left, right) in enumerate(zip(shorter, longer)) if left != right),
                    len(shorter))
    if len(shorter) != len(longer):
        return shorter[mismatch:] == longer[mismatch + 1:]
    return (mismatch + 1 < len(shorter)
            and shorter[mismatch:mismatch + 2] == longer[mismatch:mismatch + 2][::-1]
            and shorter[mismatch + 2:] == longer[mismatch + 2:])


def _items(definitions, prefix: str, kind: str, *, origin: str = "builtin",
           preference: str = "FR", matching: str = "prefix",
           layout: str = "azerty",
           stability: str | None = None, qualified_verbs: bool = False) -> list[dict]:
    query = key(prefix)
    found = []
    for definition in definitions:
        localized = dict(getattr(definition, "localized_summaries", ()))
        spellings = ((definition.canonical,) if qualified_verbs and kind == "verb"
                     and getattr(definition, "origin", None) == "software"
                     else definition.names)
        for index, spelling in enumerate(spellings):
            if matching == "prefix" and not key(spelling).startswith(query):
                continue
            language = definition.languages[index] if index < len(definition.languages) else "und"
            if (preference, spelling) in getattr(definition, "translated_names", ()):
                language = preference
            if language not in (preference, "FR", "EN", "und"):
                continue
            if (preference not in {"FR", "EN"} and language != preference
                    and any(code == preference for code, _ in getattr(definition, "translated_names", ()))):
                continue
            summary = localized.get(preference if language == "und" else language) or definition.summary
            found.append({"canonical": definition.canonical, "kind": kind,
                          "insert_text": spelling, "display_name": spelling,
                          "summary": summary, "origin": getattr(definition, "origin", origin),
                          "group": getattr(definition, "group", ""),
                          "required": getattr(definition, "required", False),
                          "stability": getattr(definition, "stability", stability),
                          "executable": getattr(definition, "executable", None),
                          "language": language})

    def preferences(item):
        spelling = key(item["insert_text"])
        alias_prefix = kind == "verb" and query and item["origin"] == "user" and spelling.startswith(query)
        return (not alias_prefix, item["language"] != preference.upper(),
                item["origin"] != "builtin", spelling)

    if matching == "euclidean" and prefix:
        namespace, separator, fragment = prefix.rpartition(".")
        if separator:
            candidates = [item for item in found
                          if item["insert_text"].casefold().startswith(namespace.casefold() + ".")]
            search = fragment
            indexed_names = tuple(dict.fromkeys(item["insert_text"].rsplit(".", 1)[1]
                                               for item in candidates))
        else:
            candidates = found
            search = prefix
            # Distances depend on each word, never on unrelated catalog entries.
            # Index only candidates that can actually be offered in this context.
            indexed_names = tuple(dict.fromkeys(item["insert_text"] for item in candidates
                                               if "." not in item["insert_text"]))
        names = tuple(name for name in indexed_names if supports_keyboard_word(name))
        if names and supports_keyboard_word(search):
            try:
                distances = _completion_index(names, resolve_layout(layout)).menu_distances(search)
            except ValueError:
                distances = {}
            single_edits = set()
            if distances and len(search) >= 4:
                folded = search.casefold()
                width = len(search)
                single_edits = {word for word in names
                                if any(_one_insertion_or_swap(folded, word[:size].casefold())
                                       for size in (width - 1, width, width + 1))}
            threshold = 2.0 * sqrt(len(search))
            ranked = []
            for item in candidates:
                spelling = item["insert_text"]
                normalized = key(spelling)
                word = spelling.rsplit(".", 1)[-1] if separator else spelling
                matches_prefix = normalized.startswith(query)
                single_edit = word in single_edits
                distance = distances.get(word, float("inf"))
                if matches_prefix or single_edit or distance <= threshold:
                    order = (not matches_prefix, normalized != query, not single_edit, distance, *preferences(item))
                    ranked.append((order, item))
            ranked.sort(key=lambda entry: entry[0])
            return [item for _, item in ranked[:8]]
        found = [item for item in found if key(item["insert_text"]).startswith(query)]
    found.sort(key=lambda item: (key(item["insert_text"]) != query, *preferences(item)))
    return found


def _allowed(catalog: Catalog, verb: VerbDef, path: tuple[str, ...],
             based_on: str | None = None, field_kind: str = "file") -> tuple[AttributeDef, ...]:
    if verb.canonical == "SET" and path and path[0] == "HIDDEN":
        base = catalog.resolve_verb(based_on or "")
        return catalog.attributes(base, path[1:]) if base else ()
    if (verb.based_on or verb.canonical) == "SELECT" and "FIELDS" in path and field_kind in {"image", "video"}:
        specialized = catalog.resolve_verb(field_kind.upper())
        if specialized is not None:
            return catalog.attributes(specialized, path)
    return catalog.attributes(verb, path)


def _prior_instructions(before: str):
    """Analyse les instructions complètes placées avant celle du curseur."""
    from .core import FaujaError, parse

    lines = before.splitlines(keepends=True)
    roots = [index for index, line in enumerate(lines)
             if line.strip() and not line.lstrip().startswith("#") and not line[0].isspace()]
    if not roots:
        return ()
    previous = "".join(lines[:roots[-1]])
    try:
        return parse(previous)
    except FaujaError:
        return ()


def _prior_return_types(before: str, catalog: Catalog) -> dict[str, str]:
    """Déduit les types des variables et résultats de verbes déjà connus."""
    from .core import FaujaError
    from .return_values import ACTIVE_RESULT_MODE, return_options

    verb_types: dict[str, str] = {}
    variable_types: dict[str, str] = {}
    for instruction in _prior_instructions(before):
        verb = catalog.resolve_verb(instruction.verb)
        if verb is None:
            continue
        operation = verb.based_on or verb.canonical
        if operation not in {"SEARCH", "IMAGE", "VIDEO", "DOCUMENT", "SELECT"}:
            continue
        subject = {"IMAGE": "image", "VIDEO": "video"}.get(operation, "file")
        if operation == "SEARCH" and any(attr.name == "NUDENET" for attr in instruction.attributes):
            subject = "image"
        if operation == "SELECT":
            source = next((attr.value for attr in instruction.attributes
                           if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                           and definition.canonical == "SOURCE"), None)
            if isinstance(source, str):
                reference = source.removeprefix("%").upper()
                subject = variable_types.get(reference, verb_types.get(reference, "file"))
        for spelling in (*verb.names, verb.canonical, operation, instruction.verb):
            verb_types[spelling.upper()] = subject
        returned = next((attr for attr in instruction.attributes
                         if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                         and definition.canonical == "RETURN"), None)
        try:
            mode, name = return_options(returned, catalog, verb, instruction.line)
        except FaujaError:
            continue
        if mode == ACTIVE_RESULT_MODE:
            for spelling in (*verb.names, verb.canonical, operation, instruction.verb):
                verb_types.pop(spelling.upper(), None)
            if name:
                variable_types.pop(name.upper(), None)
        if name and mode in {"STORE", "RETURN_STORE"}:
            variable_types[name.upper()] = subject
    return {**verb_types, **variable_types}


def _prior_references(before: str, catalog: Catalog, instructions=None) -> tuple[set[str], set[str]]:
    """Recense les noms disponibles pour la complétion après %."""
    from .core import FaujaError
    from .return_values import ACTIVE_RESULT_MODE, active_return_options, return_options

    variables: set[str] = set()
    verbs: set[str] = set()
    for instruction in _prior_instructions(before) if instructions is None else instructions:
        verb = catalog.resolve_verb(instruction.verb)
        if verb is None or not verb.executable:
            continue
        verbs.add(instruction.verb.upper())
        if (verb.based_on or verb.canonical) == "RETURN":
            try:
                _, name = active_return_options(instruction.attributes, catalog, verb, instruction.line)
            except FaujaError:
                continue
            if name:
                variables.add(name.upper())
            continue
        returned = next((attr for attr in instruction.attributes
                         if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                         and definition.canonical == "RETURN"), None)
        try:
            mode, name = return_options(returned, catalog, verb, instruction.line)
        except FaujaError:
            continue
        if name and mode in {"STORE", "RETURN_STORE", ACTIVE_RESULT_MODE}:
            variables.add(name.upper())
    return variables, verbs


def _reference_types(before: str, catalog: Catalog, instructions=None) -> dict[str, str]:
    """Types déclarés des résultats antérieurs, sans appeler un fournisseur.

    Les variables masquent les résultats de verbes comme à l'exécution. Un
    contrat inconnu reste ANY : il ne prouve ni compatibilité ni incompatibilité.
    """
    from .core import FaujaError
    from .return_values import (
        ACTIVE_RESULT_FIELD_TYPES, ACTIVE_RESULT_MODE, active_file_field,
        active_return_options, return_options,
    )

    variables = {}
    verbs = {}
    for instruction in _prior_instructions(before) if instructions is None else instructions:
        verb = catalog.resolve_verb(instruction.verb)
        if verb is None or not verb.executable:
            continue
        if (verb.based_on or verb.canonical) == "RETURN":
            try:
                field, name = active_return_options(instruction.attributes, catalog, verb, instruction.line)
            except FaujaError:
                continue
            result_type = ACTIVE_RESULT_FIELD_TYPES.get(field, "ANY")
            verbs[instruction.verb.upper()] = result_type
            if name:
                variables[name.upper()] = result_type
            continue
        result_type = normalize_type(verb.result_type)
        verbs[instruction.verb.upper()] = result_type
        returned = next((attr for attr in instruction.attributes
                         if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                         and definition.canonical == "RETURN"), None)
        try:
            mode, name = return_options(returned, catalog, verb, instruction.line)
        except FaujaError:
            continue
        if mode == ACTIVE_RESULT_MODE:
            field = active_file_field(returned, catalog, verb, instruction.line)
            result_type = ACTIVE_RESULT_FIELD_TYPES.get(field, "ANY")
            verbs[instruction.verb.upper()] = result_type
        if name and mode in {"STORE", "RETURN_STORE", ACTIVE_RESULT_MODE}:
            variables[name.upper()] = result_type
    return {**verbs, **variables}


def _script_verb(catalog: Catalog, name: str) -> VerbDef | None:
    verb = catalog.resolve_verb(name)
    root = name.upper()
    from .map_commands import SHARED, canonical
    family = canonical(root)
    if verb and family in SHARED:
        geo = catalog.resolve_verb("GEO."+family)
        if geo:
            extra = tuple(a for a in geo.attributes if a.canonical in SHARED[family])
            verb = replace(verb, attributes=(*verb.attributes,*extra))
    forms = SCRIPT_FORMS.get(root)
    if not forms:
        return verb
    selectors = tuple(
        AttributeDef(selector, (selector,), target.summary, catalog.attributes(target),
                     languages=("FR",))
        for selector, canonical in forms.items()
        if (target := catalog.resolve_verb(canonical)) is not None
    )
    if verb is not None:
        return replace(verb, attributes=(*verb.attributes, *selectors))
    return VerbDef(root, (root,), "builtin", selectors[0].summary if selectors else "",
                   selectors, languages=("FR",))


def _scan_prior(lines: list[str], catalog: Catalog, return_types: dict[str, str]):
    verb = None
    stack: list[tuple[int, str, bool]] = []
    filled: dict[tuple[str, ...], set[str]] = {}
    based_on = None
    field_kind = "file"
    diagnostics = []
    for number, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        depth = len(raw[:len(raw) - len(raw.lstrip(" \t"))].expandtabs(4)) // 4
        name, sep, value = stripped.partition(":")
        if depth == 0:
            verb = _script_verb(catalog, name)
            stack.clear()
            filled.clear()
            based_on = None
            field_kind = "file"
            if verb is None:
                diagnostics.append({"line": number, "column": 1, "message": f"verbe inconnu : {name}"})
            continue
        while stack and stack[-1][0] >= depth:
            stack.pop()
        if verb is None or not sep or not name.startswith("."):
            continue
        parent = tuple(frame[1] for frame in stack)
        if stack and stack[-1][2]:
            diagnostics.append({"line": number, "column": 1, "message": "sous-attribut après valeur"})
            continue
        allowed = _allowed(catalog, verb, parent, based_on, field_kind)
        attr = next((candidate for candidate in allowed
                     if any(key(alias) == key(name[1:]) for alias in candidate.names)), None)
        if attr is None:
            diagnostics.append({"line": number, "column": 1, "message": f"attribut incompatible : {name}"})
            continue
        if attr.repeatable and parent[:1] == ("CODE",):
            block = (*parent, attr.canonical)
            for path in tuple(filled):
                if path[:len(block)] == block:
                    del filled[path]
        filled.setdefault(parent, set()).add(attr.canonical)
        stack.append((depth, attr.canonical, bool(value.strip())))
        if verb.canonical == "SET" and attr.canonical == "BASED_ON":
            based_on = value.strip().strip('"\'')
        if (verb.based_on or verb.canonical) == "SELECT" and attr.canonical == "SOURCE":
            field_kind = return_types.get(value.strip().removeprefix("%").upper(), "file")
    return verb, stack, filled, based_on, field_kind, diagnostics


def _script_complete(source: str, cursor: int, catalog: Catalog, language: str,
                     matching: str, layout: str, local_paths: bool) -> dict:
    from .core import _valid_script_name

    before = source[:cursor]
    lines = before.split("\n")
    current = lines[-1]
    line_start = cursor - len(current)
    prior = "\n".join(lines[:-1])
    root = bool(current.strip()) and not current[0].isspace() and not current.startswith("#")
    # Seule la présence d'une racine sur la ligne courante influe sur les
    # instructions antérieures ; son fragment n'appartient pas à ce cache.
    analysis_source = prior + "\n" + ("CURSOR" if root else " ")

    def analyze_prior():
        return_types = _prior_return_types(analysis_source, catalog)
        verb, stack, filled, based_on, field_kind, diagnostics = _scan_prior(
            lines[:-1], catalog, return_types)
        return (verb, tuple(stack), MappingProxyType({path: frozenset(names) for path, names in filled.items()}),
                based_on, field_kind, tuple(tuple(item.items()) for item in diagnostics))

    verb, cached_stack, filled, based_on, field_kind, cached_diagnostics = _schema_cached(
        _CONTEXT_CACHE, prior, root, catalog, analyze_prior)
    stack = list(cached_stack)
    diagnostics = [dict(item) for item in cached_diagnostics]
    leading = current[:len(current) - len(current.lstrip(" \t"))]
    depth = len(leading.expandtabs(4)) // 4
    fragment = current[len(leading):]
    if fragment.startswith("#"):
        return _reply("none", cursor, cursor, [], diagnostics=diagnostics)
    if depth == 0:
        after_colon = fragment.endswith(":") and fragment.count(":") == 1
        prefix = fragment[:-1] if after_colon else fragment
        if (prefix and not _valid_script_name(prefix + "_" if prefix.endswith(".") else prefix)
                or (after_colon and _script_verb(catalog, prefix) is not None)):
            return _reply("none", cursor, cursor, [], diagnostics=diagnostics)
        start = line_start + len(leading)
        end = cursor - 1 if after_colon else cursor
        verbs = [verb for verb in catalog.verbs() if verb.origin != "software"]
        # Legacy short forms have French spellings only. All other languages
        # use the corresponding translated qualified verbs from the catalog.
        if language == "FR":
            verbs.extend(_script_verb(catalog, name) for name in SCRIPT_FORMS
                         if catalog.resolve_verb(name) is None)
        return _reply("verb", start, end, _items(verbs, prefix, "verb", preference=language,
                                                  matching=matching, layout=layout,
                                                  qualified_verbs=True),
                      diagnostics=diagnostics)
    while stack and stack[-1][0] >= depth:
        stack.pop()
    parent = tuple(frame[1] for frame in stack)
    context = {"verb": verb.canonical if verb else None, "parent": parent}
    if verb is None or (stack and stack[-1][2]):
        return _reply("none", cursor, cursor, [], context, diagnostics)
    allowed = _allowed(catalog, verb, parent, based_on, field_kind)
    selector = None
    if parent[-1:] == ("TEST",):
        for line in reversed(lines[:-1]):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if len(line) - len(line.lstrip()) < len(leading):
                break
            name, _, raw = line.strip().partition(":")
            selected = catalog.resolve_attribute(verb, parent, name.lstrip("."))
            if selected and selected.canonical in {"FIELD", "VALUE"}:
                selector = selector_kind(selected.canonical, raw.strip())
                break
    kind = selector or criterion_type(verb, parent)
    if kind:
        allowed = tuple(candidate for candidate in allowed if compatible_child(kind, candidate.canonical))
    if fragment.startswith(".") and ":" not in fragment:
        prefix = fragment[1:]
        if prefix and not _valid_script_name(prefix + "_" if prefix.endswith(".") else prefix):
            return _reply("none", cursor, cursor, [], context, diagnostics)
        used = filled.get(parent, set())
        options = [attr for attr in allowed if attr.repeatable or attr.canonical not in used]
        return _reply("attribute", line_start + len(leading) + 1, cursor,
                      _items(options, prefix, "attribute", preference=language,
                             matching=matching, layout=layout,
                             stability=verb.stability),
                      context, diagnostics)
    if fragment.startswith(".") and ":" in fragment:
        name, _, value = fragment.partition(":")
        attr = next((candidate for candidate in allowed
                     if any(key(alias) == key(name[1:]) for alias in candidate.names)), None)
        if attr is None:
            if matching == "euclidean" and not value.strip() and name[1:].isidentifier():
                options = [candidate for candidate in allowed
                           if candidate.repeatable or candidate.canonical not in filled.get(parent, set())]
                return _reply("attribute", line_start + len(leading) + 1, cursor - 1,
                              _items(options, name[1:], "attribute", preference=language,
                                     matching=matching, layout=layout,
                                     stability=verb.stability),
                              context, diagnostics)
            diagnostics.append({"line": len(lines), "column": len(leading) + 1,
                                "message": f"attribut incompatible : {name}"})
            return _reply("none", cursor, cursor, [], context, diagnostics)
        prefix = value.lstrip()
        kind = normalize_type(attr.value_type)
        criterion = criterion_type(verb, (*parent, attr.canonical), selector)
        if ((verb.canonical == "IF" and attr.canonical == "TEST" and prefix.startswith("%"))
                or (verb.canonical == "REGLE" and attr.canonical == "SI" and prefix.startswith("."))):
            parts = prefix.split(None, 1)
            if len(parts) == 2:
                return (_criterion_reply(parts[1], cursor, context, scalar_kind(parts[1]), "EQUALS",
                                         language, matching, layout, diagnostics)
                        or _reply("none", cursor, cursor, [], context, diagnostics))
        if criterion and not prefix.startswith("%"):
            result = _criterion_reply(prefix, cursor, context, criterion, attr.canonical,
                                      language, matching, layout, diagnostics)
            if result is not None:
                return result
        if kind == "NUDENET_CLASS" and not prefix.startswith(("%", '"', "'")) and ("[" in prefix or "," not in prefix):
            return _class_reply(prefix, cursor, context, language, diagnostics)
        if kind == "EXT" and attr.literal_schema is None:
            if prefix.startswith("["):
                result = _constant_list_reply(lex_words(prefix, partial=True), cursor, context, matching=matching,
                                              layout=layout, offset=cursor - len(prefix), diagnostics=diagnostics)
                if result is not None:
                    return result
            elif not attr.choices and not attr.value_provider and (
                prefix in {"", "."} or is_extension_constant(prefix)
            ):
                return _reply("value", cursor - len(prefix), cursor,
                              _extension_items(prefix, matching=matching, layout=layout), context, diagnostics)
        if local_paths and prefix.startswith("[") and attr.literal_schema is not None:
            from .commands import published_list_path
            from .directory_completion import script_list_path_start

            path_list = published_list_path(attr)
            if path_list and not path_list[2]:
                start = script_list_path_start(prefix)
                if start is not None:
                    context["path_value_start"] = cursor - len(prefix) + start
                    context["path_list_files"] = path_list[0] == "FILEPATH"
                    return _reply("value", cursor, cursor, [], context, diagnostics)
        if (prefix.startswith("%") and (not attr.choices or kind == "NUDENET_CLASS") and attr.canonical not in {"THEN", "ELSE"}
                and parent[:1] != ("RETURN",) and verb.canonical != "SET"):
            def reference_context():
                instructions = _prior_instructions(analysis_source)
                variables, verbs = _prior_references(analysis_source, catalog, instructions)
                types = _reference_types(analysis_source, catalog, instructions)
                return frozenset(variables), frozenset(verbs), MappingProxyType(types)
            variables, verbs, types = _schema_cached(
                _REFERENCE_CACHE, prior, root, catalog, reference_context)
            expected = normalize_type(attr.value_type)
            # DISPLAY restitue aussi des nombres/listes : son texte est polymorphe.
            if (verb.based_on or verb.canonical) == "DISPLAY" and attr.canonical == "TEXT":
                expected = "ANY"
            suggestions = []
            for kind, candidates in (("Variable stockée", variables),
                                     ("Résultat de verbe", verbs - variables)):
                for reference in sorted(candidates):
                    if not key(reference).startswith(key(prefix[1:])):
                        continue
                    actual = types.get(reference, "ANY")
                    compatible = is_assignable(actual, expected)
                    # Some existing inputs parse textual values at runtime. A
                    # STRING could be a valid path, numeric duration or list
                    # literal; its content cannot be rejected from its type.
                    operation = verb.based_on or verb.canonical
                    textual_conversion = actual == "STRING" and (
                        expected in {"PATH", "FILEPATH", "FOLDERPATH"}
                        or (operation == "WAIT" and attr.canonical == "DURATION")
                        or (operation in {"SUM", "AVG", "MIN", "MAX"}
                            and attr.canonical == "LIST"))
                    if actual != "ANY" and not compatible and not textual_conversion:
                        continue
                    suggestions.append({"canonical": reference, "kind": "value",
                                        "insert_text": "%" + reference,
                                        "display_name": "%" + reference,
                                        "summary": kind, "origin": "script",
                                        "value_type": actual, "expected_type": expected,
                                        "compatibility": "compatible" if compatible else "unknown"})
            suggestions.sort(key=lambda item: item["compatibility"] != "compatible")
            return _reply("value", cursor - len(prefix), cursor,
                          suggestions, context, diagnostics)
        if (local_paths and prefix
                and normalize_type(attr.value_type) in {"PATH", "FILEPATH", "FOLDERPATH"}):
            context["path_value_start"] = cursor - len(prefix)
        if verb.canonical == "SET" and attr.canonical == "BASED_ON" and not any(char in prefix for char in "\"'"):
            return _reply("value", cursor - len(prefix), cursor,
                          _items([candidate for candidate in catalog.verbs()
                                  if candidate.canonical != "SET"], prefix, "value", preference=language),
                          context, diagnostics)
        if verb.canonical == "SET" and attr.canonical == "FILLABLE" and based_on:
            base = catalog.resolve_verb(based_on)
            if base:
                segment = prefix.rsplit(",", 1)[-1].strip()
                return _reply("value", cursor - len(segment), cursor,
                              _items(catalog.attributes(base), segment, "value", preference=language),
                              context, diagnostics)
        voice_field = attr.value_provider is voice_options
        if voice_field and verb.canonical == "CONVERTIR_VOIX":
            context["conversion_voice"] = True
        microphone_field = verb.canonical == "CONVERTIR_VOIX" and attr.canonical == "SOURCE"
        quoted_value = (voice_field or microphone_field) and prefix.startswith(('"', "'"))
        quote = prefix[0] if quoted_value else '"'
        query = prefix[1:].removesuffix(quote) if quoted_value else prefix
        start = cursor - len(prefix)
        end = cursor
        if quoted_value:
            escaped_quote = re.escape(quote)
            literal = re.match(rf"{escaped_quote}(?:\\.|[^{escaped_quote}\\\r\n])*{escaped_quote}", source[start:])
            if literal:
                end = max(cursor, start + literal.end())
        if microphone_field and "micro".startswith(query.casefold()):
            context.pop("path_value_start", None)
            return _reply("value", start, end,
                          [{"canonical": "MICRO", "kind": "value", "insert_text": quote + "MICRO" + quote,
                            "display_name": "MICRO", "summary": "Entrée microphone", "origin": "script"}],
                          context, diagnostics)
        blur = attr.canonical == "BLUR_MATCHES" and not quoted_value
        if (attr.choices or attr.value_provider or blur) and (quoted_value or not any(char in prefix for char in "\"'")):
            try:
                options = boolean_options(language, query) if blur else catalog.suggested_values(verb, attr, query, context, language)
            except Exception as error:
                diagnostics.append({"line": len(lines), "column": len(leading) + 1,
                                    "message": f"suggestions de valeurs indisponibles : {error}"})
                options = ()
            return _reply("value", start, end,
                      [{"canonical": choice, "kind": "value",
                        "insert_text": (quote + choice.replace("\\", "\\\\").replace(quote, "\\" + quote) + quote
                                        if voice_field else choice),
                        "display_name": choice, "summary": catalog.option_summary(verb, attr, choice, language),
                        "origin": "contract"} for choice in options], context, diagnostics)
    return _reply("none", cursor, cursor, [], context, diagnostics)


def complete(source: str, cursor: int, catalogue: Catalog | None = None,
             mode: str = "script", language: str = "FR", *,
             matching: str = "prefix", layout: str = "azerty", local_paths: bool = False,
             word_contexts: bool = False) -> dict:
    """Retourne des suggestions sûres au curseur, sans exécuter le texte."""
    if not 0 <= cursor <= len(source):
        raise ValueError("position de curseur hors du texte")
    if matching not in {"prefix", "euclidean"}:
        raise ValueError(f"méthode de complétion inconnue : {matching}")
    catalog = catalogue or Catalog()
    if mode == "script":
        result = _script_complete(source, cursor, catalog, language, matching, layout, local_paths)
    elif mode == "command":
        from .commands import complete_command
        result = complete_command(source, cursor, catalog, language, contexts=word_contexts,
                                  matching=matching, layout=layout)
    else:
        raise ValueError(f"mode inconnu : {mode}")
    result["cursor"] = cursor
    if result["kind"] in {"verb", "attribute", "app", "value"} and result["replace"]["end"] == cursor:
        end = cursor
        while end < len(source) and (source[end].isalnum() or source[end] == "_"):
            end += 1
        result["replace"]["end"] = end
    return result
