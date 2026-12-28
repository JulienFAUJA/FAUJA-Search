# SPDX-License-Identifier: MPL-2.0
"""Position-based translation for Modux, including implicit contexts."""
from FaujaLang import Catalog
from FaujaLang.command_words import Token, lex_words, parse_words
from FaujaLang.commands import _WordContext
from FaujaLang.languages import check_language
from FaujaLang.translation import spelling, translated_option
from .command_pipeline import qualify, spans


def translate_command(source, language, catalog=None):
    catalog = catalog or Catalog()
    language = check_language(language)

    def rewrite(text):
        edits, signature = [], []
        for start, end in spans(text):
            segment, prefix = qualify(text[start:end], catalog)
            words = parse_words(segment, allow_contexts=True, retain_word_values=True)
            verb = catalog.resolve_verb(words.verb, words.app)
            if verb is None:
                raise ValueError(f"Verbe inconnu {words.verb}")
            offset = start - prefix
            token = lex_words(segment)[1]
            signature.append((verb.app, verb.canonical))
            if verb.origin in ("builtin", "extension") or verb.translated_names:
                edits.append((offset + token.start, offset + token.end, spelling(verb, language, token.value)))
            scope = _WordContext(catalog, verb, segment)
            for arg in words.arguments:
                parent, names, _, path = scope.parameter(arg.path, arg.start, arg.end)
                raw = segment[arg.start:arg.end].split("=", 1)[0].rstrip()
                if tuple(raw.upper().split(".")) != tuple(name.upper() for name in arg.path):
                    raise ValueError("Forme de paramètre ambiguë")
                labels = []
                for i, original in enumerate(raw.split("."), len(parent)):
                    field = catalog.resolve_attribute(verb, path[:i], path[i])
                    labels.append(spelling(field, language, original))
                edits.append((offset + arg.start, offset + arg.start + len(raw), ".".join(labels)))
                value = segment[arg.start + len(raw):arg.end]
                if isinstance(arg.value, Token) and arg.value.kind == "word" and (
                        choice := translated_option(catalog, verb, path, field, arg.value.value, language)):
                    value, local = choice
                    edits.append((offset + arg.value.start, offset + arg.value.end, local))
                if field.value_type == "NUDENET_CLASS":
                    from FaujaLang.nudenet_classes import translate_classes
                    edits.append((offset + arg.start + len(raw), offset + arg.end,
                                  translate_classes(value, language)))
                    value = translate_classes(value, "EN")
                signature.append((path, value))
                if arg.value is None:
                    scope.open(names, path, arg.start, arg.end)
                else:
                    scope.set_value(path)
        for start, end, name in reversed(edits):
            text = text[:start] + name + text[end:]
        return text, signature

    translated, before = rewrite(source)
    if rewrite(translated)[1] != before:
        raise ValueError("Traduction ambiguë, les paramètres résolus diffèrent")
    return translated
