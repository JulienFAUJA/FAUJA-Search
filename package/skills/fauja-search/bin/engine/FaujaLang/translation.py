# SPDX-License-Identifier: MPL-2.0
"""Translate resolved identifiers only. Never serialize user data again."""
from .catalog import Catalog
from .choice_locales import translate_choice
from .core import FaujaError, parse
from .languages import check_language, display_spelling
from .semantic import _register_function_declarations, execute_set
from .rule_locales import nested_name, rule_option


def spelling(definition, language, fallback=None):
    language = check_language(language)
    if language == "FR" and definition.canonical in {"EXTRAIRE", "ARRIERE_PLAN"}:
        return definition.canonical
    if (fallback and fallback.upper() == definition.canonical and language in {"FR", "EN"}
            and "und" in definition.languages and language not in definition.languages):
        return fallback
    if local := display_spelling(definition, language):
        return local
    return fallback if fallback is not None else definition.canonical


def translated_type(catalog, verb, value, language):
    """Translate only recognized enum values, never literal strings or user variables."""
    if not isinstance(value, str):
        return None
    if verb.canonical == "EXTRAIRE":
        from .languages import subject
        return subject(value, language)
    if catalog.extensions and verb.canonical == "SEARCH":
        return catalog.extensions.variant(verb.canonical, value, language)
    return None


def translated_option(catalog, verb, path, field, value, language):
    """Only unquoted, known constants are eligible for translation."""
    if not field or verb.origin != "builtin" or not isinstance(value, str):
        return None
    if path == ("TYPE",):
        if choice := translated_type(catalog, verb, value, language):
            return choice
    if field.value_type == "NUDENET_INTERVAL":
        from .choice_locales import interval_word, normal_interval
        if normal_interval(value):
            return "NORMAL", interval_word(language)
    if field.canonical == "FIELD" and (field.value_provider or "TEST" in path):
        from .return_values import selected_field_name
        if choice := selected_field_name(value, language):
            if field.value_provider or choice[0] not in {"DATE_CREATED", "DATE_MODIFIED"}:
                return choice
    if field.value_type == "BOOLEAN" and not field.choices:
        from .command_words import boolean_options, boolean_value
        flag = boolean_value(value)
        if flag is not None:
            return flag, boolean_options(language, "")[0 if flag else 1]
    return translate_choice(field, value, language)


def translate_script(source: str, language: str, catalog=None) -> str:
    """Check that both versions bind to the same verbs, paths and values."""
    catalog = catalog or Catalog()
    language = check_language(language)

    def rewrite(text):
        working = catalog.copy()
        program = parse(text)
        _register_function_declarations(working, program)
        lines = text.splitlines(keepends=True)
        signature = []

        def rename(line, original, definition):
            row = lines[line - 1]
            raw = row.partition(":")[0].lstrip(" \t.")
            # A syntactic wrapper may have been lowered to a different verb.
            if (raw.upper() == original or raw.upper() in definition.names) and (display_spelling(definition, language) or
                                            definition.canonical in {"EXTRAIRE", "ARRIERE_PLAN"}):
                offset = row.index(":") - len(raw)
                lines[line - 1] = row[:offset] + spelling(definition, language) + row[offset + len(raw):]

        def fields(verb, attributes, parent=(), dynamic=False):
            for attr in attributes:
                field = None if dynamic and parent else working.resolve_attribute(verb, parent, attr.name)
                if field is None and not dynamic:
                    raise FaujaError(attr.line, attr.column, f"Attribut inconnu .{attr.name}")
                path = parent + ((field.canonical if field else attr.name),)
                value = attr.value
                if field and field.value_type == "NUDENET_CLASS" and isinstance(value, str):
                    from .nudenet_classes import translate_classes
                    value = translate_classes(value, "EN")
                    head, sep, raw = lines[attr.line - 1].partition(":")
                    raw_value, comment, rest = raw.partition("#")
                    lines[attr.line - 1] = head + sep + translate_classes(raw_value, language) + comment + rest
                if dynamic and len(parent) == 1:
                    local = nested_name(verb.canonical, parent[0], attr.name, language)
                    if local:
                        head, sep, raw = lines[attr.line - 1].partition(":")
                        word = head.lstrip(" \t.")
                        if nested_name(verb.canonical, parent[0], word.upper()) == attr.name:
                            lines[attr.line - 1] = head[:-len(word)] + local + sep + raw
                if not attr.quoted:
                    choice = (rule_option(verb.canonical, path, value, language) if dynamic else
                              translated_option(working, verb, path, field, value, language))
                    if choice:
                        value, local = choice
                        head, sep, raw = lines[attr.line - 1].partition(":")
                        lines[attr.line - 1] = head + sep + raw.replace(raw.strip(), local, 1)
                signature.append((attr.line, path, attr.quoted, value))
                if field:
                    rename(attr.line, attr.name, field)
                # Parameters, alias presets and arbitrary mappings are data.
                keep = dynamic or (verb.canonical == "SET" and path in {
                    ("PARAMETERS",), ("HIDDEN",), ("ARGS",)})
                fields(verb, attr.children, path, keep)
                for child in attr.instructions:
                    visit(child)

        def visit(item):
            verb = working.resolve_verb(item.verb)
            if verb is None:
                raise FaujaError(item.line, 1, f"Verbe inconnu {item.verb}")
            signature.append((item.line, verb.app, verb.canonical))
            if verb.origin in ("builtin", "extension") or verb.translated_names:
                rename(item.line, item.verb, verb)
            from .core import RULE_VERBS
            fields(verb, item.attributes, dynamic=item.verb in RULE_VERBS)
            if verb.canonical == "SET":
                execute_set(item, working)

        for item in program:
            visit(item)
        return "".join(lines), signature

    translated, before = rewrite(source)
    if rewrite(translated)[1] != before:
        raise ValueError("Traduction ambiguë, les opérations résolues diffèrent")
    return translated
