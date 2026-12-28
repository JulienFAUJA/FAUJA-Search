# SPDX-License-Identifier: MPL-2.0
"""Saisie courte des commandes, commune à la palette et à la future console."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from types import SimpleNamespace

from .catalog import Catalog, key
from .choice_locales import canonical_choice, translate_choice
from .completion import _class_reply, _constant_list_reply, _criterion_reply, _extension_items, _items, _reply
from .command_words import (
    CommandSyntaxError, MissingCommandField, RULE_OPERATORS, RuleComparison, Token, WordCommand,
    boolean_options, command_tokens, is_rule_condition, is_word_form, lex_words, name_path, parse_words, read_rule_comparison, read_value,
)
from .types import normalize_type
from .value_expressions import (ExpressionSource, compile_value, criterion_type, NUMERIC_OPS,
                                compatible_child, expression_end, selector_kind, scalar_kind)
from . import winclean_vocabulary


_BARE_EXTENSION = re.compile(r"\.?[A-Za-z0-9][A-Za-z0-9_-]*")


def _segments(source: str) -> list[tuple[int, str, int]]:
    """Sépare les flèches hors chaînes : profondeur = nombre de flèches - 1."""
    segments: list[tuple[int, str, int]] = []
    quote = None
    escaped = False
    start = 0
    depth = -1
    index = 0
    while index < len(source):
        char = source[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in "\"'":
            quote = char
            index += 1
            continue
        if source.startswith("->", index):
            segments.append((depth, source[start:index].strip(), start))
            arrows = 0
            while source.startswith("->", index):
                arrows += 1
                index += 2
            depth = arrows - 1
            start = index
            continue
        index += 1
    segments.append((depth, source[start:].strip(), start))
    return segments


def _split_assignment(text: str) -> tuple[str, str | None]:
    quote = None
    for index, char in enumerate(text):
        if char in "\"'":
            quote = None if quote == char else char if quote is None else quote
        elif char == "=" and quote is None:
            value = text[index + 1:].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return text[:index].strip(), value
    return text.strip(), None


def parse_command(source: str, catalog: Catalog | None = None) -> dict:
    """Analyse mots ou prototype à points/flèches ; aucun lancement implicite."""
    catalog = catalog or Catalog()
    from .map_commands import compile_geo, matches
    if matches(source):
        stages=compile_geo(source)
        verb,args=stages[0]
        return dict(app="fauja",verb=verb,attributes=[dict(path=(k,),value=v) for k,v in args.items()],stages=stages)
    if is_word_form(source) and "[" in source:
        from .structured import flatten
        if flatten(source) != source:
            source = expand_word_contexts(source, catalog)
    if is_word_form(source):
        return _resolve_word_command(source, catalog, parse_words(source))
    segments = _segments(source)
    header, header_value = _split_assignment(segments[0][1])
    parts = header.split(".")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise ValueError("logiciel.verbe attendu")
    app = parts[0]
    verb = catalog.resolve_verb(parts[1], app)
    if verb is None:
        raise ValueError(f"verbe inconnu : {parts[1]}")
    fields = []
    if len(parts) > 2:
        fields.append((tuple(parts[2:]), header_value))
    parents: dict[int, tuple[str, ...]] = {}
    for depth, text, _ in segments[1:]:
        name, value = _split_assignment(text)
        if not name:
            raise ValueError("attribut attendu après flèche")
        if depth > 0 and depth - 1 not in parents:
            raise ValueError("niveau de flèche sans parent")
        parent = parents.get(depth - 1, ()) if depth else ()
        fields.append((parent + tuple(name.split(".")), value))
        parents[depth] = parent + tuple(name.split("."))
        for deeper in tuple(parents):
            if deeper > depth:
                del parents[deeper]
    resolved = []
    seen: set[tuple[str, ...]] = set()
    for raw_path, value in fields:
        parent: tuple[str, ...] = ()
        for part in raw_path:
            attr = catalog.resolve_attribute(verb, parent, part)
            if attr is None:
                raise ValueError(f"attribut incompatible : {'.'.join(raw_path)}")
            parent += (attr.canonical,)
        if value is None:
            if any(tuple(map(key, other[:len(parent)])) == tuple(map(key, raw_path))
                   and len(other) > len(parent)
                   for other, _ in fields):
                continue
            raise ValueError(f"valeur manquante : {'.'.join(raw_path)}")
        if parent in seen and not attr.repeatable:
            raise ValueError(f"attribut répété : {'.'.join(raw_path)}")
        seen.add(parent)
        if verb.origin == "builtin" and attr.choices:
            value = canonical_choice(attr, value)
        if attr.value_type == "NUDENET_CLASS":
            from .nudenet_search import class_filter

            class_filter(value)
        elif attr.choices and value not in attr.choices:
            raise ValueError(f"valeur incompatible : {value}")
        resolved.append({"path": parent, "value": value})
    return {"app": verb.app, "verb": verb.canonical, "attributes": resolved}


def _word_value_matches(value, declared: str) -> bool:
    expected = normalize_type(declared)
    if expected.startswith(("ARRAY[", "LIST[")) and expected.endswith("]"):
        return isinstance(value, list) and all(
            _word_value_matches(item, expected[expected.index("[") + 1:-1]) for item in value)
    if expected == "NUDENET_CLASS":
        return isinstance(value, str) or isinstance(value, list) and all(isinstance(item, str) for item in value)
    if expected == "ANY":
        return True
    if expected == "BOOLEAN":
        return isinstance(value, bool)
    if expected == "INTEGER":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected in {"NUMBER", "TAILLE"}:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "ARRAY":
        return isinstance(value, list)
    if expected == "OBJECT":
        return isinstance(value, dict)
    # Nominal strings retain their meaning; no file lookup or conversion here.
    if expected in {"STRING", "PATH", "FILEPATH", "FOLDERPATH", "EXT", "FILEKIND"}:
        return isinstance(value, str)
    # A nominal resource cannot be invented from a literal.
    return False


def validate_word_literal(value, attribute):
    """Validate schema-backed list literals before they become plan bindings."""
    if attribute.literal_schema is not None:
        from softhub_sdk.published_schema import validate

        validate(value, json.loads(attribute.literal_schema), path=attribute.canonical)
    elif attribute.value_type == "NUDENET_CLASS":
        from .nudenet_search import class_filter

        class_filter(value)
    elif attribute.value_type == "NUDENET_INTERVAL":
        from .nudenet_search import interval_seconds

        interval_seconds(value)
    elif not _word_value_matches(value, attribute.value_type):
        raise ValueError(f"type incompatible : {attribute.value_type} attendu")


def published_list_path(attribute):
    """Return the path type, capacity and item shape of a typed list."""
    if attribute.literal_schema is None:
        return None
    from softhub_sdk.published_schema import base_schema

    schema = base_schema(json.loads(attribute.literal_schema))
    item = schema.get("items")
    if not isinstance(item, dict):
        return None
    maximum = schema.get("maxItems")
    maximum = maximum if type(maximum) is int else None
    semantic = item.get("x-softhub-type")
    if item.get("type") == "string" and semantic in {"path", "folder"}:
        return "FOLDERPATH" if semantic == "folder" else "FILEPATH", maximum, False
    if item.get("required") != ["path"]:
        return None
    properties = item.get("properties")
    path = properties.get("path") if isinstance(properties, dict) else None
    if not isinstance(path, dict) or path.get("type") != "string":
        return None
    return "FOLDERPATH" if semantic == "folder" else "FILEPATH", maximum, True


def _resolve_word_command(source: str, catalog: Catalog, command: WordCommand) -> dict:
    verb = catalog.resolve_verb(command.verb, command.app)
    if verb is None or key(verb.app) != key(command.app):
        tokens = lex_words(source)
        raise CommandSyntaxError(f"verbe inconnu : {command.verb}", source,
                                 tokens[1].start, tokens[1].end)
    resolved, seen = [], set()
    inline_objects = set()
    selectors = {}
    for argument in command.arguments:
        if any(key(argument.path[0]) == key(name) for name in verb.locked_parameters):
            raise CommandSyntaxError(f"paramètre verrouillé : {argument.path[0]}",
                                     source, argument.start, argument.end)
        parent = ()
        if verb.app == "fauja" and verb.canonical in {"REGLE", "DEDUIRE", "EXPLIQUER"}:
            from .rule_catalog import modux_rule_path

            if isinstance(argument.value, RuleComparison):
                if ("SI",) in seen:
                    raise CommandSyntaxError("attribut répété : SI", source, argument.start, argument.end)
                seen.add(("SI",))
                expr = argument.value
                resolved.append({"path": ("SI", expr.field, expr.operator), "value": expr.value})
                continue
            try:
                rule_path = modux_rule_path(verb.canonical, argument.path, argument.value)
            except ValueError as error:
                raise CommandSyntaxError(str(error), source, argument.start, argument.end) from error
            if rule_path is not None:
                if rule_path in seen:
                    raise CommandSyntaxError("attribut répété : " + ".".join(argument.path),
                                             source, argument.start, argument.end)
                seen.add(rule_path)
                resolved.append({"path": rule_path, "value": argument.value})
                continue
        for part in argument.path:
            attr = catalog.resolve_attribute(verb, parent, part)
            if attr is None:
                raise CommandSyntaxError(f"attribut incompatible : {'.'.join(argument.path)}",
                                         source, argument.start, argument.end)
            parent += (attr.canonical,)
        if parent in seen and not attr.repeatable:
            raise CommandSyntaxError(f"attribut répété : {'.'.join(argument.path)}",
                                     source, argument.start, argument.end)
        if (any(parent[:len(path)] == path and len(parent) > len(path) for path in inline_objects)
                or isinstance(argument.value, dict) and any(
                    path[:len(parent)] == parent and len(path) > len(parent) for path in seen)):
            raise CommandSyntaxError("objet en ligne et sous-paramètres incompatibles",
                                     source, argument.start, argument.end)
        if attr.required and argument.value == "" and normalize_type(attr.value_type) in {
            "PATH", "FILEPATH", "FOLDERPATH", "OUTPUTPATH",
        }:
            raise MissingCommandField(".".join(argument.path), source, argument.start, argument.end)
        value = argument.value
        if verb.origin == "builtin" and attr.choices:
            value = canonical_choice(attr, value)
        try:
            if verb.app == winclean_vocabulary.APP and attr.literal_schema is not None:
                value = winclean_vocabulary.provider_value(attr.canonical, value, json.loads(attr.literal_schema))
            operation = verb.based_on or verb.canonical
            search_extension = verb.app == "fauja" and attr.literal_schema is None and (
                (operation in {"SEARCH", "IMAGE", "VIDEO", "DOCUMENT"} and parent == ("FILE", "EXT"))
                or (operation in {"IMAGE", "VIDEO", "DOCUMENT"} and parent == ("EXT",))
            )
            if parent[-2:-1] == ("TEST",) and parent[-1] in {"FIELD", "VALUE"}:
                selectors[parent[:-1]] = selector_kind(parent[-1], value, quoted=type(value) is str)
            kind = criterion_type(verb, parent, selectors.get(parent[:-1]))
            if isinstance(value, ExpressionSource):
                if not kind:
                    raise ValueError("cet attribut n’accepte pas de condition")
                compile_value(value, kind, ordered=parent[-1] not in NUMERIC_OPS)
            elif kind == "DATE":
                compile_value(value, kind, quoted=isinstance(value, str))
            elif search_extension and isinstance(argument.value, list):
                if not all(isinstance(item, str) for item in argument.value):
                    raise ValueError("EXT attend une liste de chaînes")
            else:
                validate_word_literal(value, attr)
        except ValueError as error:
            raise CommandSyntaxError(str(error), source, argument.start, argument.end) from error
        choice_value = (str(value).lower() if isinstance(value, bool) else str(value))
        if attr.choices and attr.value_type != "NUDENET_CLASS" and choice_value not in attr.choices:
            raise CommandSyntaxError(f"valeur incompatible : {choice_value}",
                                     source, argument.start, argument.end)
        seen.add(parent)
        if isinstance(argument.value, dict):
            inline_objects.add(parent)
        resolved.append({"path": parent, "value": value})

    def require(attributes, parent=()):
        for attr in attributes:
            path = parent + (attr.canonical,)
            present = any(item[:len(path)] == path for item in seen)
            if attr.required and not present:
                raise MissingCommandField(".".join(path), source, len(source), len(source))
            if present and path not in inline_objects:
                require(attr.children, path)
    require(catalog.attributes(verb))
    if (verb.app == "fauja" and verb.canonical == "VIDEO" and not seen):
        raise MissingCommandField("DESTINATION", source, len(source), len(source))
    if (verb.app == "fauja" and (verb.based_on or verb.canonical) == "SEARCH"
            and not any(path[0] in {"CODE", "FILE", "NUDENET", "WHERE", "TYPE"} for path in seen)
            and catalog.resolve_attribute(verb, (), "FILE") is not None
            and not any(path[0] == "FILE" for path, _ in verb.presets)):
        raise MissingCommandField("FILE", source, len(source), len(source))
    return {"app": verb.app, "verb": verb.canonical, "attributes": resolved}


def _quoted_word(value: str, quote: str = '"') -> str:
    return quote + value.replace(quote, quote + quote) + quote


def word_path_item(path: str, *, object_item: bool = True) -> str:
    literal = _quoted_word(path)
    return '{"path":' + literal + '}' if object_item else literal


def _is_bare_extension(attr, token):
    return (token.kind == "word" and normalize_type(attr.value_type) == "EXT"
            and _BARE_EXTENSION.fullmatch(token.value) is not None)


class _WordContext:
    """Resolve unindented parameters against the closest active context."""

    def __init__(self, catalog, verb, source):
        self.catalog, self.verb, self.source = catalog, verb, source
        self.search = verb.app == "fauja" and (verb.based_on or verb.canonical) in {"SEARCH", "VIDEO"}
        self.nudenet_open = False
        self.active = ()
        self.canonical = ()
        self.pending = None

    def parents(self, explicit=False):
        if explicit:
            yield ()
        for depth in range(len(self.active), -1, -1):
            if depth or not explicit:
                yield self.active[:depth]
        # File filters can be interleaved with options of an already opened NudeNet search.
        if self.nudenet_open and self.canonical != ("NUDENET",) and not explicit:
            yield ("NUDENET",)

    def resolve(self, names, parent):
        canonical = ()
        attr = None
        for name in parent + names:
            attr = self.catalog.resolve_attribute(self.verb, canonical, name)
            if attr is None:
                return None, ()
            canonical += (attr.canonical,)
        return attr, canonical

    def parameter(self, names, start, end):
        for parent in self.parents(explicit=len(names) > 1):
            attr, canonical = self.resolve(names, parent)
            full_name = parent + names
            if attr is not None:
                if self.pending and not (len(canonical) > len(self.canonical)
                                         and canonical[:len(self.canonical)] == self.canonical):
                    continue
                return parent, full_name, attr, canonical
        if self.pending:
            name = ".".join(self.active)
            raise CommandSyntaxError(f"sous-paramètre de {name} attendu", self.source, start, end)
        raise CommandSyntaxError(f"attribut incompatible : {'.'.join(names)}", self.source, start, end)

    def open(self, names, canonical, start, end):
        if not self.catalog.attributes(self.verb, canonical):
            raise MissingCommandField(".".join(names), self.source, start, end,
                                      message="= attendu après le paramètre")
        self.active, self.canonical = names, canonical
        if self.search and canonical == ("NUDENET",):
            self.nudenet_open = True
        optional = self.search and canonical in {("NUDENET",), ("FILE",)}
        self.pending = None if optional else (start, end)

    def set_value(self, canonical):
        # The folder belongs to CHERCHER, even when entered between its filter options.
        if self.search and self.canonical in {("NUDENET",), ("FILE",)} and canonical == ("DESTINATION",):
            return
        while self.canonical and self.canonical != canonical[:-1][:len(self.canonical)]:
            self.active, self.canonical = self.active[:-1], self.canonical[:-1]
        self.pending = None


def expand_word_contexts(source: str, catalog: Catalog) -> str:
    """Translate Modux contexts and typed literals to qualified word syntax."""
    from .structured import flatten
    source = flatten(source)
    command = parse_words(source, allow_contexts=True, retain_word_values=True)
    if all(field.value is not None and not isinstance(field.value, Token) for field in command.arguments):
        return source
    verb = catalog.resolve_verb(command.verb, command.app)
    if verb is None:
        tokens = lex_words(source)
        raise CommandSyntaxError(f"verbe inconnu : {command.verb}", source, tokens[1].start, tokens[1].end)
    scope = _WordContext(catalog, verb, source)
    edits = []
    code = {}
    code_blocks = {}
    code_edit = None
    search = scope.search
    nudenet_edit = None
    has_nudenet_options = False
    nudenet = search and any(key(arg.path[0]) == "nudenet" for arg in command.arguments)
    for field in command.arguments:
        path = field.path
        if nudenet and scope.canonical in {(), ("NUDENET",)} and len(path) == 1 and key(path[0]) == "chemin_fichier":
            # Accept a pasted folder from the old UI without publishing another folder field.
            edits.append((field.start, field.start + len(path[0]), "DESTINATION"))
            path = ("DESTINATION",)
        parent, names, attr, canonical = scope.parameter(path, field.start, field.end)
        if search and canonical[0] == "NUDENET":
            if len(canonical) > 1:
                has_nudenet_options = True
            elif field.value is None:
                if nudenet_edit is not None:
                    raise CommandSyntaxError("attribut répété : NUDENET", source, field.start, field.end)
                nudenet_edit = len(edits)
                scope.open(names, canonical, field.start, field.end)
                edits.append((field.start, field.end, " "))
                continue
        if search and canonical[0] == "CODE" and (len(canonical) > 1 or field.value is None):
            if canonical == ("CODE",):
                if code_edit is not None:
                    raise CommandSyntaxError("attribut répété : CODE", source, field.start, field.end)
                code_edit = len(edits)
                code_blocks[canonical] = code
                scope.open(names, canonical, field.start, field.end)
            else:
                target = code_blocks.get(canonical[:-1])
                if target is None:
                    raise CommandSyntaxError("ouvrez le bloc CODE et ses sous-blocs", source,
                                             field.start, field.end)
                key_name = canonical[-1].lower()
                if field.value is None and attr.repeatable:
                    scope.open(names, canonical, field.start, field.end)
                    block = {}
                    target.setdefault(key_name, []).append(block)
                    code_blocks[canonical] = block
                    for child in tuple(code_blocks):
                        if len(child) > len(canonical) and child[:len(canonical)] == canonical:
                            del code_blocks[child]
                elif field.value is not None and not attr.children and key_name not in target:
                    scope.set_value(canonical)
                    target[key_name] = _context_value(attr, field.value, source)
                else:
                    raise CommandSyntaxError(f"attribut répété ou bloc invalide : {field.path[-1]}",
                                             source, field.start, field.end)
            edits.append((field.start, field.end, " "))
            continue
        if field.value is None:
            scope.open(names, canonical, field.start, field.end)
            edits.append((field.start, field.end, " " * (field.end - field.start)))
        else:
            scope.set_value(canonical)
            if parent:
                edits.append((field.start, field.start, ".".join(parent) + "."))
            if isinstance(field.value, Token):
                value = field.value
                if verb.origin == "builtin" and translate_choice(attr, value.value, "EN"):
                    edits.append((value.start, value.end, _quoted_word(canonical_choice(attr, value.value))))
                elif search and canonical == ("TYPE",) and value.value.upper() in attr.choices:
                    edits.append((value.start, value.end, _quoted_word(value.value.upper())))
                elif (_is_bare_extension(attr, value) or
                        (verb.canonical == "RESEAU.FTP.CONNECTER" and attr.canonical in {"IP", "MODE"})):
                    edits.append((value.start, value.end, _quoted_word(value.value)))
                else:
                    read_value((value,), 0, source)
    if scope.pending:
        name = ".".join(scope.active)
        raise CommandSyntaxError(f"sous-paramètre de {name} attendu", source, *scope.pending)
    if nudenet_edit is not None and not has_nudenet_options:
        # Keep the empty block in qualified word syntax by spelling out its default.
        start, end, _ = edits[nudenet_edit]
        default = "INTERVAL=2" if (verb.based_on or verb.canonical) == "VIDEO" else "BLUR_MATCHES=false"
        edits[nudenet_edit] = start, end, "NUDENET." + default
    if code_edit is not None:
        start, end, _ = edits[code_edit]
        edits[code_edit] = start, end, "CODE=" + _code_word_object(code)
    parts, position = [], 0
    for start, end, text in edits:
        parts.extend((source[position:start], text))
        position = end
    return "".join(parts) + source[position:]


def _context_value(attr, value, source):
    if isinstance(value, Token):
        normalized = canonical_choice(attr, value.value)
        matching = next((choice for choice in attr.choices if choice.casefold() == normalized.casefold()), None)
        return matching if matching is not None else read_value((value,), 0, source)[0]
    return value


def _code_word_object(value):
    if isinstance(value, ExpressionSource):
        return _code_word_object({"expression": str(value)})
    if isinstance(value, dict):
        return "{" + ",".join(_quoted_word(key) + ":" + _code_word_object(item)
                              for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(_code_word_object, value)) + "]"
    return _quoted_word(value) if isinstance(value, str) else json.dumps(value)


def _word_items(definitions, prefix, kind, *, matching, layout, localized=False, **kwargs):
    if localized:
        language = kwargs.get("preference", "FR").upper()
        selected = []
        for definition in definitions:
            names = tuple(name for name, code in zip(definition.names, definition.languages)
                          if code == language)
            selected.append(replace(definition, names=names, languages=(language,) * len(names))
                            if names else definition)
        definitions = selected
    items = _items(definitions, prefix, kind, **kwargs)
    if items or matching != "euclidean" or not prefix:
        return items
    corrections = _items(definitions, prefix, kind, matching=matching, layout=layout, **kwargs)
    for item in corrections:
        item["display_name"] += " · Correction clavier"
    return corrections


def command_name_suggestions(names, prefix, *, layout="current"):
    """Complete names supplied by a command adapter with the shared keyboard ranking."""
    definitions = tuple(SimpleNamespace(canonical=name, names=(name,), summary="", languages=())
                        for name in names)
    return _word_items(definitions, prefix, "name", matching="euclidean", layout=layout)


def _list_path_reply(tokens, cursor, attribute, context):
    path = published_list_path(attribute)
    if path is None:
        return None
    path_type, maximum, object_item = path
    context = {**context, "path_type": path_type, "path_list": {
        "offset": tokens[0].start - cursor, "max_items": maximum, "object_item": object_item,
    }}
    value = tokens[-1] if tokens[-1].kind == "string" else None
    if not object_item:
        previous = tokens[1:-1] if value is not None else tokens[1:]
        if len(previous) % 2 == 0 and all(
                token.kind == ("," if index % 2 else "string")
                for index, token in enumerate(previous)):
            return _reply("value", value.start if value else cursor, cursor, [], context)
        return None
    if len(tokens) < 4:
        return None
    # Match the path member of the current list element. Earlier items or
    # unrelated nested object keys must not change the path being edited.
    member_index = len(tokens) - (3 if value is not None else 2)
    member, colon = tokens[member_index:member_index + 2]
    if (member.kind != "string" or member.value != "path" or colon.kind != ":"
            or tokens[member_index - 1].kind not in {"{", ","}):
        return None
    stack = []
    for token in tokens[:member_index]:
        if token.kind in {"{", "["}:
            stack.append(token.kind)
        elif token.kind in {"}", "]"}:
            if not stack or stack.pop() != ("{" if token.kind == "}" else "["):
                return None
    if stack == ["[", "{"]:
        return _reply("value", value.start if value else cursor, cursor, [], context)
    return None


def _near_prefix(typed, spelling):
    from .completion import _one_insertion_or_swap

    width = len(typed)
    return ((len(spelling) >= width and sum(a != b for a, b in zip(typed, spelling)) == 1)
            or any(_one_insertion_or_swap(typed, spelling[:size]) for size in (width - 1, width, width + 1)))


def _complete_words(source: str, cursor: int, catalog: Catalog, language: str, *, contexts=False,
                    matching="prefix", layout="azerty") -> dict:
    tokens = command_tokens(source, partial=True)
    app = tokens[0].value
    if len(tokens) == 1 or (len(tokens) == 2 and tokens[1].end == cursor):
        prefix = tokens[1].value if len(tokens) == 2 else ""
        return _reply("verb", cursor - len(prefix), cursor,
                      _word_items(catalog.verbs(app), prefix, "verb", preference=language,
                                  matching=matching, layout=layout, localized=key(app) == winclean_vocabulary.APP),
                      {"app": app})
    verb = catalog.resolve_verb(tokens[1].value, app)
    if verb is None or key(verb.app) != key(app):
        return _reply("none", cursor, cursor, [], diagnostics=[
            CommandSyntaxError(f"verbe inconnu : {tokens[1].value}", source,
                               tokens[1].start, tokens[1].end).diagnostic()])
    context = {"app": verb.app, "verb": verb.canonical}
    seen, index = set(), 2
    selectors = {}
    scope = _WordContext(catalog, verb, source)
    browser_cache = verb.canonical in {"WINCLEAN.CACHE_PLAN", "WINCLEAN.CACHE_CLEAN"}
    browser = None

    search = scope.search

    def attribute_reply(fragment, start):
        parts = fragment.split(".")
        used = {path[0] for path in seen}
        if scope.canonical:
            used.add(scope.canonical[0])
        if "NUDENET" in used and ("FILE", "FILEPATH") in seen:
            used.add("DESTINATION")
        groups = []
        for enclosing in scope.parents(explicit=len(parts) > 1):
            names = enclosing + tuple(parts[:-1])
            attr, parent = scope.resolve(tuple(parts[:-1]), enclosing)
            if names and attr is None:
                continue
            if scope.pending and parent[:len(scope.canonical)] != scope.canonical:
                continue
            kind = selectors.get(parent) or criterion_type(verb, parent)
            options = [candidate for candidate in catalog.attributes(verb, parent)
                       if (candidate.repeatable or parent + (candidate.canonical,) not in seen)
                       and (not kind or compatible_child(kind, candidate.canonical))]
            if search and not parent:
                excluded = used.copy()
                if "CODE" in used:
                    excluded.update({"NUDENET", "FILE", "WHERE"})
                if used & {"FILE", "WHERE", "NUDENET"}:
                    excluded.add("CODE")
                if "NUDENET" in used and not fragment:
                    excluded.add("WHERE")
                options = [opt for opt in options if opt.canonical not in excluded]
            if search and parent == ("FILE",) and ("DESTINATION" not in used or not fragment):
                options = [opt for opt in options if opt.canonical != "FILEPATH"]
            items = _word_items(options, parts[-1], "attribute", preference=language,
                                stability=verb.stability, matching="prefix" if search and len(parts[-1]) < 4 else matching,
                                layout=layout, localized=verb.app == winclean_vocabulary.APP)
            if contexts:
                for item in items:
                    child_path = (*parent, item["canonical"])
                    if catalog.attributes(verb, child_path) and not criterion_type(verb, child_path):
                        item["opens_context"] = True
            groups.append((parent, items))
            if items and len(parts) > 1:
                break
        if not groups:
            return _reply("none", cursor, cursor, [])
        parent = groups[0][0]
        suggestions = groups[0][1]
        if len(groups) > 1:
            visible = {}
            for _, items in groups:
                for item in items:
                    visible.setdefault(key(item["insert_text"]), item)
            suggestions = list(visible.values())
        # A literal prefix in an enclosing context wins over a nearby key in the inner one.
        direct = [item for item in suggestions if key(item["insert_text"]).startswith(key(parts[-1]))]
        if direct:
            suggestions = direct
        elif search:
            # Keyboard distance alone can suggest an unrelated field (e.g. ZZZ → DESTINATION).
            typed = key(parts[-1])
            suggestions = [item for item in suggestions if _near_prefix(typed, key(item["insert_text"]))]
        if search and contexts:
            # One spelling per field. Explicit English prefixes still work in French.
            preferred = {}
            for item in suggestions:
                if language.upper() == "FR" and item["insert_text"] == "EXTENSION":
                    preferred["EXT"] = item
                else:
                    preferred.setdefault(item["canonical"], item)
            suggestions = list(preferred.values())
            priority = (("DESTINATION", "EXT", "FILENAME", "NUDENET", "CLASS", "BLUR_MATCHES", "INTERVAL")
                        if scope.canonical == ("FILE",) else
                        ("DESTINATION", "CLASS", "BLUR_MATCHES", "INTERVAL", "NUDENET", "EXT", "FILENAME", "FILE"))
            if key(fragment) == "f" and "NUDENET" in used:
                suggestions.sort(key=lambda item: item["canonical"] != "FILE")
            if not fragment:
                suggestions.sort(key=lambda item: priority.index(item["canonical"])
                                 if item["canonical"] in priority else len(priority))
        return _reply("attribute", start + len(fragment) - len(parts[-1]), cursor,
                      suggestions, {**context, "parent": parent})

    def value_reply(attr, token=None):
        if token and token.kind not in {"string", "word"}:
            return _reply("none", cursor, cursor, [])
        prefix = token.value if token else ""
        value_type = normalize_type(attr.value_type)
        extension = contexts and value_type == "EXT" and not attr.choices and not attr.value_provider
        try:
            literal_regex = ((verb.based_on or verb.canonical) == "REGEX"
                             and attr.canonical in {"PATTERN", "TYPE"})
            if verb.app == winclean_vocabulary.APP and attr.choices:
                choices = winclean_vocabulary.choice_labels(attr.canonical, attr.choices, language,
                                                            boolean=value_type == "BOOLEAN")
                options = tuple(choice for choice in choices if key(choice).startswith(key(prefix)))
            else:
                options = () if literal_regex else catalog.suggested_values(verb, attr, prefix, context, language)
            if not attr.choices and not attr.value_provider and value_type == "BOOLEAN":
                options = boolean_options(language if verb.app == "fauja" else "EN", prefix)
        except Exception as error:
            return _reply("value", cursor, cursor, [], diagnostics=[
                {"line": 1, "column": cursor + 1, "message": f"suggestions de valeurs indisponibles : {error}"}])
        quote = source[token.start] if token and token.kind == "string" else '"'
        def literal(choice):
            if contexts and scope.canonical == ("CODE",) and attr.canonical == "TYPE":
                return choice
            if value_type in {"BOOLEAN", "INTEGER", "NUMBER"} or (value_type == "OBJECT" and choice == "{}"):
                return choice
            if value_type in {"NUDENET_CLASS", "NUDENET_INTERVAL"} and (token is None or token.kind == "word"):
                return choice
            if contexts and value_type == "EXT" and (token is None or token.kind == "word"):
                if _BARE_EXTENSION.fullmatch(choice):
                    return choice
            return _quoted_word(choice, quote)
        if value_type == "OBJECT" and token is None and not options:
            options = ("{}",)
        value_context = dict(context)
        if browser_cache and (attr.canonical == "CATEGORY" or (attr.canonical == "PROFILE" and browser)):
            value_context["winclean_cache_option"] = {
                "field": attr.canonical, "browser": browser, "prefix": prefix,
            }
        if verb.app == "fauja" and verb.canonical == "CONVERTIR_VOIX" and attr.canonical == "VOIX":
            value_context["conversion_voice"] = True
        if value_type in {"PATH", "FILEPATH", "FOLDERPATH"}:
            value_context["path_type"] = value_type
            if (search and scope.canonical == ("FILE",) and attr.canonical == "FILEPATH"
                    and ("DESTINATION",) not in seen and any(p[0] == "NUDENET" for p in seen)):
                value_context["path_type"] = "FOLDERPATH"
            if verb.canonical == "WINCLEAN.DISK_USAGE" and attr.canonical == "PATH":
                value_context["drive_roots_first"] = True
        if extension:
            suggestions = _extension_items(prefix, matching=matching, layout=layout)
            for item in suggestions:
                item["insert_text"] = literal(item["insert_text"])
            return _reply("value", token.start if token else cursor, cursor, suggestions, value_context)
        return _reply("value", token.start if token else cursor, cursor,
                      [{"canonical": choice, "kind": "value", "insert_text": literal(choice),
                        "display_name": choice, "summary": catalog.option_summary(verb, attr, choice, language),
                        "origin": "contract"} for choice in options],
                      value_context)

    while index < len(tokens):
        token = tokens[index]
        if index == len(tokens) - 1 and token.kind == "word" and token.end == cursor:
            return attribute_reply(token.value, token.start)
        try:
            path = name_path(token, source)
            if search and scope.canonical in {(), ("NUDENET",)} and key(token.value) == "chemin_fichier":
                path = ("DESTINATION",)
            _, names, attr, parent = scope.parameter(path, token.start, token.end)
            index += 1
            if index == len(tokens) or tokens[index].kind != "=":
                if contexts:
                    scope.open(names, parent, token.start, token.end)
                    if search and len(parent) == 1:
                        seen.add(parent)  # Keep empty blocks visible when a later filter becomes active.
                    if attr.repeatable and parent[0] == "CODE":
                        seen.difference_update(item for item in tuple(seen) if item[:len(parent)] == parent)
                    continue
                raise CommandSyntaxError("= attendu après le paramètre", source, token.end, token.end)
            scope.set_value(parent)
            index += 1
            if is_rule_condition(app, verb.canonical, parent):
                if index == len(tokens) or (index == len(tokens) - 1 and tokens[index].kind == "word"):
                    fragment = tokens[index].value if index < len(tokens) else ""
                    start = tokens[index].start if fragment else cursor
                    sample = "CORPS.ANGLE_GENOU_GAUCHE"
                    suggestions = [{"canonical": sample, "kind": "value", "insert_text": sample,
                                    "display_name": sample, "summary": "Observation du genou gauche", "origin": "catalogue"}]
                    if not sample.startswith(fragment.upper()):
                        suggestions = []
                    if fragment and source[-1:].isspace():
                        suggestions = [{"canonical": op, "kind": "value", "insert_text": op,
                                        "display_name": op, "summary": "Comparaison", "origin": "catalogue"}
                                       for op in RULE_OPERATORS if op != "==" and (
                                           fragment.upper() == sample or op == "!=")]
                        start = cursor
                    return _reply("value", start, cursor, suggestions, context)
                comparison, end = read_rule_comparison(tokens, index, source)
                if comparison is not None:
                    seen.add(parent)
                    if end == len(tokens) and source[-1:].isspace():
                        rhs = source[tokens[index + 1].start:]
                        return _criterion_reply(rhs, cursor, context, scalar_kind(rhs), "EQUALS",
                                                language, matching, layout, attributes=attribute_reply)
                    index = end
                    continue
            if parent[-2:-1] == ("TEST",) and attr.canonical in {"FIELD", "VALUE"} and index < len(tokens):
                selectors[parent[:-1]] = selector_kind(attr.canonical, tokens[index].value,
                                                       quoted=tokens[index].kind == "string")
            criterion = criterion_type(verb, parent, selectors.get(parent[:-1]))
            if (parent == ("FILE", "FILEPATH") and scope.nudenet_open
                    and ("DESTINATION",) not in seen):
                criterion = None  # The legacy NudeNet folder shortcut is a path input.
            if criterion:
                if parent in seen:
                    raise CommandSyntaxError(f"attribut répété : {'.'.join(path)}", source, token.start, token.end)
                seen.add(parent)
                end = expression_end(tokens, index)
                if end == len(tokens) or (end == len(tokens) - 1 and tokens[end].kind == "word"
                                          and tokens[end].end == cursor):
                    prefix = source[tokens[index].start:] if index < len(tokens) else ""
                    reply = _criterion_reply(prefix, cursor, context, criterion, attr.canonical,
                                             language, matching, layout, attributes=attribute_reply)
                    if reply is not None:
                        return reply
                    return value_reply(attr, tokens[-1] if prefix else None)
                if end == index:
                    return _reply("none", cursor, cursor, [])
                index = end
                continue
            if attr.value_type == "NUDENET_CLASS":
                from .nudenet_classes import read_class_value

                if index == len(tokens):
                    return _class_reply("", cursor, context, language)
                first = tokens[index]
                if first.kind == "string" and index == len(tokens) - 1 and first.end == cursor:
                    return value_reply(attr, first)
                value, end = read_class_value(tokens, index, source, partial=True)
                if parent in seen:
                    raise CommandSyntaxError(f"attribut répété : {'.'.join(path)}", source, token.start, token.end)
                seen.add(parent)
                if end == len(tokens) and (isinstance(value, list) or first.kind == "string" and end == index + 1):
                    return attribute_reply("", cursor) if source[-1].isspace() else _reply("none", cursor, cursor, [])
                if end == len(tokens) or (end == len(tokens) - 1 and tokens[end].kind == "word"
                                          and tokens[end].end == cursor):
                    return _class_reply(source[first.start:], cursor, context, language, attributes=attribute_reply)
                index = end
                continue
            if index == len(tokens):
                return value_reply(attr)
            if tokens[index].kind == "[":
                kind = normalize_type(attr.value_type)
                if verb.app == "fauja" and kind == "EXT" and attr.literal_schema is None:
                    reply = _constant_list_reply(tokens[index:], cursor, context, matching=matching, layout=layout)
                    if reply is not None:
                        return reply
                path_reply = _list_path_reply(tokens[index:], cursor, attr, context)
                if path_reply is not None:
                    return path_reply
            if index == len(tokens) - 1 and tokens[index].end == cursor:
                return value_reply(attr, tokens[index])
            if attr.value_type == "NUDENET_INTERVAL" and tokens[index].kind == "word":
                index += 1
            elif (contexts and verb.origin == "builtin" and tokens[index].kind == "word"
                    and translate_choice(attr, tokens[index].value, language)):
                index += 1
            elif contexts and (_is_bare_extension(attr, tokens[index]) or (
                    parent == ("CODE", "TYPE") and tokens[index].kind == "word"
                    and any(choice.casefold() == tokens[index].value.casefold() for choice in attr.choices))):
                index += 1
            else:
                value, index = read_value(tokens, index, source,
                                          extension_constants=(verb.app == "fauja" and normalize_type(attr.value_type) == "EXT"
                                                               and attr.literal_schema is None))
                if browser_cache and parent == ("BROWSER",) and isinstance(value, str):
                    browser = next((name for name in attr.choices if key(name) == key(value)), None)
            if parent in seen and not attr.repeatable:
                raise CommandSyntaxError(f"attribut répété : {'.'.join(path)}",
                                         source, token.start, token.end)
            seen.add(parent)
        except CommandSyntaxError as error:
            return _reply("none", cursor, cursor, [], diagnostics=[error.diagnostic()])
    if source[-1:].isspace():
        return attribute_reply("", cursor)
    return _reply("none", cursor, cursor, [])


def complete_command(source: str, cursor: int, catalog: Catalog, language: str = "FR", *, contexts=False,
                     matching="prefix", layout="azerty") -> dict:
    before = source[:cursor]
    if is_word_form(before):
        reply = _complete_words(before, cursor, catalog, language, contexts=contexts,
                                matching=matching, layout=layout)
        if reply["kind"] == "value":
            # A cursor inside a quoted choice replaces the complete token,
            # including its closing quote; adapters need no quote heuristics.
            for token in lex_words(source, partial=True):
                if token.kind == "string" and token.start == reply["replace"]["start"]:
                    reply["replace"]["end"] = token.end
                    break
        return reply
    segments = _segments(before)
    depth, fragment, start = segments[-1]
    if len(segments) == 1:
        name, value = _split_assignment(fragment)
        parts = name.split(".")
        if len(parts) == 1:
            apps = [SimpleNamespace(canonical=app, names=(winclean_vocabulary.app_label(app),),
                                    summary="", origin="catalog", languages=())
                    for app in catalog.apps()]
            return _reply("app", cursor - len(parts[0]), cursor,
                          _word_items(apps, parts[0], "app", matching=matching, layout=layout))
        if len(parts) == 2 and value is None:
            return _reply("verb", cursor - len(parts[1]), cursor,
                          _items(catalog.verbs(parts[0]), parts[1], "verb", preference=language),
                          {"app": parts[0]})
        app, verb_name = parts[:2]
        verb = catalog.resolve_verb(verb_name, app)
        if verb is None:
            return _reply("none", cursor, cursor, [], diagnostics=[
                {"line": 1, "column": 1, "message": f"verbe inconnu : {verb_name}"}])
        path = tuple(parts[2:-1])
        parent: tuple[str, ...] = ()
        for part in path:
            attr = catalog.resolve_attribute(verb, parent, part)
            if attr is None:
                return _reply("none", cursor, cursor, [])
            parent += (attr.canonical,)
        if value is None:
            return _reply("attribute", cursor - len(parts[-1]), cursor,
                          _items(catalog.attributes(verb, parent), parts[-1], "attribute", preference=language,
                                 stability=verb.stability),
                          {"app": app, "verb": verb.canonical, "parent": parent})
        attr = catalog.resolve_attribute(verb, parent, parts[-1])
        return _value_reply(catalog, verb, attr, language, value, cursor, {"app": app, "verb": verb.canonical})
    header = segments[0][1].split(".")
    if len(header) < 2:
        return _reply("none", cursor, cursor, [])
    verb = catalog.resolve_verb(header[1], header[0])
    if verb is None:
        return _reply("none", cursor, cursor, [])
    parents: dict[int, tuple[str, ...]] = {}
    used: dict[tuple[str, ...], set[str]] = {}
    for prior_depth, text, _ in segments[1:-1]:
        name, _ = _split_assignment(text)
        parent = parents.get(prior_depth - 1, ()) if prior_depth else ()
        path = parent
        for part in name.split("."):
            attr = catalog.resolve_attribute(verb, path, part)
            if attr is None:
                return _reply("none", cursor, cursor, [])
            used.setdefault(path, set()).add(attr.canonical)
            path += (attr.canonical,)
        parents[prior_depth] = path
    parent = parents.get(depth - 1, ()) if depth else ()
    name, value = _split_assignment(fragment)
    if value is not None:
        path = parent
        for part in name.split("."):
            attr = catalog.resolve_attribute(verb, path, part)
            if attr is None:
                return _reply("none", cursor, cursor, [])
            path += (attr.canonical,)
        return _value_reply(catalog, verb, attr, language, value, cursor, {"app": verb.app, "verb": verb.canonical})
    path = name.split(".")
    for part in path[:-1]:
        attr = catalog.resolve_attribute(verb, parent, part)
        if attr is None:
            return _reply("none", cursor, cursor, [])
        parent += (attr.canonical,)
    prefix = path[-1]
    options = [attr for attr in catalog.attributes(verb, parent)
               if attr.repeatable or attr.canonical not in used.get(parent, set())]
    return _reply("attribute", cursor - len(prefix), cursor,
                  _items(options, prefix, "attribute", preference=language,
                         stability=verb.stability),
                  {"app": verb.app, "verb": verb.canonical, "parent": parent})


def _value_reply(catalog: Catalog, verb, attr, language, value: str, cursor: int, context: dict) -> dict:
    if attr is None or (not attr.choices and not attr.value_provider) or value[:1] in "\"'":
        return _reply("none", cursor, cursor, [])
    prefix = value.lstrip()
    try:
        options = catalog.suggested_values(verb, attr, prefix, context, language)
    except Exception as error:
        return _reply("value", cursor, cursor, [], diagnostics=[
            {"line": 1, "column": cursor + 1, "message": f"suggestions de valeurs indisponibles : {error}"}])
    return _reply("value", cursor - len(prefix), cursor,
                  [{"canonical": choice, "kind": "value", "insert_text": choice,
                    "display_name": choice, "summary": "", "origin": "contract"}
                   for choice in options])


def format_arrows(source: str) -> str:
    """Confort visuel : place chaque chaîne de flèches sur sa propre ligne."""
    if is_word_form(source):
        return source
    segments = _segments(source)
    if len(segments) == 1:
        return source
    lines = [segments[0][1]]
    for depth, text, _ in segments[1:]:
        lines.append("\t" * depth + "->" * (depth + 1) + text)
    return "\n".join(lines)
