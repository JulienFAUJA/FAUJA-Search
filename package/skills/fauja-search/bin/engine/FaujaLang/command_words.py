# SPDX-License-Identifier: MPL-2.0
"""Positioned, effect-free lexer/parser for the palette's word grammar.

Backslashes are literal, including before the closing quote. Double a quote
inside a string to include it. No shell expansion or Python evaluation occurs.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re

from ._accelerator import native
from .keyword_locales import ATTRIBUTE_NAMES, VERB_NAMES

def _labels(field, *aliases):
    return {field, *aliases, *(name for _, name in ATTRIBUTE_NAMES[field])}


_CLASS_WORDS = _labels("CLASS", "CLASSE")
_INTERVAL_WORDS = _labels("INTERVAL", "INTERVALLE")
_EXTENSION_WORDS = _labels("EXT", "EXTENSION")


class CommandSyntaxError(ValueError):
    """A command diagnostic with Python character offsets, shared by adapters."""

    def __init__(self, message: str, source: str, start: int, end: int):
        self.message = message
        self.start, self.end = start, end
        self.line = source.count("\n", 0, start) + 1
        self.column = start - source.rfind("\n", 0, start)
        super().__init__(f"{message} (ligne {self.line}, colonne {self.column})")

    def diagnostic(self) -> dict:
        return {"message": self.message, "start": self.start, "end": self.end,
                "line": self.line, "column": self.column}


class MissingCommandField(CommandSyntaxError):
    def __init__(self, field, source="", start=0, end=0, *, message=None):
        self.field = field
        super().__init__(message or f"paramètre obligatoire : {field}", source, start, end)


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    start: int
    end: int
    closed: bool = True


@dataclass(frozen=True)
class Argument:
    path: tuple[str, ...]
    value: object
    start: int
    end: int


@dataclass(frozen=True)
class WordCommand:
    app: str
    verb: str
    arguments: tuple[Argument, ...]


def lex_words(source: str, *, partial: bool = False, pipes: bool = False) -> tuple[Token, ...]:
    if native is not None and type(source) is str:
        result = native.lex_words(source, pipes, Token)
        if result and not result[-1].closed and not partial:
            raise CommandSyntaxError("chaîne non fermée : guillemet attendu", source,
                                     result[-1].start, result[-1].end)
        return result
    tokens = []
    index = 0
    punctuation = "=,[]{}|" if pipes else "=,[]{}"
    object_depth = 0
    while index < len(source):
        if source[index].isspace():
            index += 1
            continue
        start = index
        char = source[index]
        separators = punctuation + ":" if object_depth else punctuation
        if char in separators:
            tokens.append(Token(char, char, index, index + 1))
            index += 1
            if char == "{":
                object_depth += 1
            elif char == "}":
                object_depth = max(0, object_depth - 1)
        elif char in "\"'":
            quote, value = char, []
            index += 1
            closed = False
            while index < len(source):
                char = source[index]
                index += 1
                if char == quote:
                    if index < len(source) and source[index] == quote:
                        value.append(quote)
                        index += 1
                    else:
                        closed = True
                        break
                else:
                    value.append(char)
            if not closed and not partial:
                raise CommandSyntaxError("chaîne non fermée : guillemet attendu", source, start, index)
            tokens.append(Token("string", "".join(value), start, index, closed))
        else:
            while index < len(source) and not source[index].isspace() and source[index] not in separators + "\"'":
                index += 1
            tokens.append(Token("word", source[start:index], start, index))
    return tuple(tokens)


def name_path(token: Token, source: str) -> tuple[str, ...]:
    parts = tuple(token.value.split("."))
    if token.kind != "word" or not all(part.isidentifier() for part in parts):
        raise CommandSyntaxError("nom attendu", source, token.start, token.end)
    return parts


_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z", re.ASCII)
_EXTENSION = re.compile(r"\.?[A-Za-z0-9][A-Za-z0-9_-]*")


_BOOLEAN_WORDS = {
    "FR": ("VRAI", "FAUX", "OUI", "NON"), "EN": ("true", "false"),
    "ES": ("VERDADERO", "FALSO"), "JA": ("真", "偽"),
    "NL": ("WAAR", "ONWAAR"), "SV": ("SANT", "FALSKT"),
}
_BOOLEAN_VALUES = {word.casefold(): i % 2 == 0 for words in _BOOLEAN_WORDS.values()
                   for i, word in enumerate(words)}


def boolean_value(word: str) -> bool | None:
    return _BOOLEAN_VALUES.get(word.casefold())


def boolean_options(language: str, prefix: str) -> tuple[str, ...]:
    words = _BOOLEAN_WORDS.get(language.upper(), _BOOLEAN_WORDS["EN"])
    return tuple(word for word in words if word.casefold().startswith(prefix.casefold()))


def is_extension_constant(value: str) -> bool:
    return bool(_EXTENSION.fullmatch(value) and not _NUMBER.fullmatch(value))


def _read_object(tokens, index, source, depth):
    values = {}
    if index < len(tokens) and tokens[index].kind == "}":
        return values, index + 1
    while index < len(tokens):
        member = tokens[index]
        if member.kind != "string":
            raise CommandSyntaxError("clé d’objet citée attendue", source, member.start, member.end)
        if member.value in values:
            raise CommandSyntaxError("clé d’objet répétée", source, member.start, member.end)
        if index + 1 == len(tokens) or tokens[index + 1].kind != ":":
            raise CommandSyntaxError(": attendu après la clé d’objet", source, member.end, member.end)
        value, index = read_value(tokens, index + 2, source, depth + 1)
        values[member.value] = value
        if index == len(tokens):
            break
        after = tokens[index]
        if after.kind == "}":
            return values, index + 1
        if after.kind != ",":
            raise CommandSyntaxError("virgule ou } attendu", source, after.start, after.end)
        index += 1
    raise CommandSyntaxError("objet non fermé : } attendu", source, len(source), len(source))


def read_value(tokens: tuple[Token, ...], index: int, source: str, depth: int = 0, *,
               extension_constants: bool = False, enum_constants: bool = False):
    if index == len(tokens):
        raise CommandSyntaxError("valeur attendue", source, len(source), len(source))
    token = tokens[index]
    if token.kind == "string" and token.closed:
        return token.value, index + 1
    if token.kind == "{":
        if depth >= 32:
            raise CommandSyntaxError("objet trop imbriqué", source, token.start, token.end)
        return _read_object(tokens, index + 1, source, depth)
    if token.kind == "[":
        if depth >= 32:
            raise CommandSyntaxError("liste trop imbriquée", source, token.start, token.end)
        values, index = [], index + 1
        if index < len(tokens) and tokens[index].kind == "]":
            return values, index + 1
        while True:
            value, index = read_value(tokens, index, source, depth + 1,
                                      extension_constants=extension_constants and depth == 0,
                                      enum_constants=enum_constants and depth == 0)
            values.append(value)
            if index == len(tokens):
                raise CommandSyntaxError("liste non fermée : ] attendu", source, len(source), len(source))
            if tokens[index].kind == "]":
                return values, index + 1
            if tokens[index].kind != ",":
                raise CommandSyntaxError("virgule ou ] attendu", source, tokens[index].start, tokens[index].end)
            index += 1
    if token.kind == "word":
        if enum_constants and token.value.isidentifier():
            return token.value, index + 1
        if extension_constants and is_extension_constant(token.value):
            return token.value, index + 1
        if depth and token.value == "null":
            return None, index + 1
        boolean = boolean_value(token.value)
        if boolean is not None:
            return boolean, index + 1
        if _NUMBER.fullmatch(token.value):
            try:
                value = float(token.value) if any(c in token.value.lower() for c in ".e") else int(token.value)
            except ValueError as error:
                raise CommandSyntaxError("nombre hors limites", source, token.start, token.end) from error
            if isinstance(value, float) and not math.isfinite(value):
                raise CommandSyntaxError("nombre fini attendu", source, token.start, token.end)
            return value, index + 1
    raise CommandSyntaxError("valeur citée, nombre, booléen, liste ou objet attendu", source, token.start, token.end)


RULE_OPERATORS = {
    "<": "INFERIEUR", "<=": "INFERIEUR_OU_EGAL",
    ">": "SUPERIEUR", ">=": "SUPERIEUR_OU_EGAL",
    "==": "EGAL", "!=": "DIFFERENT",
}


@dataclass(frozen=True)
class RuleComparison:
    field: str
    operator: str
    value: object


def is_rule_condition(app, verb, path):
    return (app.casefold() == "fauja" and verb.upper() in {"REGLE", "RULE", *(word for _, word in VERB_NAMES["REGLE"])}
            and len(path) == 1 and path[0].upper() in _labels("SI"))


def rule_operator(tokens, index):
    first = tokens[index]
    op = first.value
    if (op in {"<", ">", "!", "="} and index + 1 < len(tokens)
            and tokens[index + 1].kind == "=" and tokens[index + 1].start == first.end):
        op += "="
        index += 1
    return op, index + 1


def read_rule_comparison(tokens, index, source):
    """Read one bounded SI comparison without changing ordinary Modux values."""
    if index + 1 >= len(tokens) or tokens[index].kind != "word":
        return None, index
    op, right = rule_operator(tokens, index + 1)
    from .value_expressions import expression_end, ExpressionSource, is_expression

    start = right if op in {"==", "!="} else index + 1
    end = expression_end(tokens, start)
    if end > start and (op not in RULE_OPERATORS or end > right + 1):
        raw = ExpressionSource(source[tokens[start].start:tokens[end - 1].end])
        if is_expression(str(raw)):
            field = ".".join(name_path(tokens[index], source)).upper()
            return RuleComparison(field, "DIFFERENT" if op == "!=" else "EGAL", raw), end
    if op not in RULE_OPERATORS:
        return None, index
    field = ".".join(name_path(tokens[index], source)).upper()
    if right >= len(tokens) or (right + 1 < len(tokens) and tokens[right + 1].kind == "="):
        raise MissingCommandField("SI", source, len(source), len(source),
                                  message="Valeur de comparaison attendue avant le paramètre suivant")
    value, end = read_value(tokens, right, source)
    if type(value) not in (str, bool, int, float):
        token = tokens[right]
        raise CommandSyntaxError("Valeur scalaire attendue sans accolades", source, token.start, tokens[end - 1].end)
    return RuleComparison(field, RULE_OPERATORS[op], value), end


def command_tokens(source, *, partial=False):
    """Expose SIZE>=4 and SIZE >= 4 as SIZE= >=4 without shifting offsets."""
    tokens = lex_words(source, partial=partial)
    if (len(tokens) < 3 or tokens[0].value.casefold() != "fauja"
            or tokens[1].value.upper() in {"REGLE", "RULE"} or not ("<" in source or ">" in source)):
        return tokens
    from .boolean_expression import OPERATORS, XOR_SUFFIXES

    result = list(tokens[:2])
    for token in tokens[2:]:
        if token.kind == "word":
            match = re.fullmatch(r"([\w.]+)([<>].*)", token.value)
            if match and result[-1].kind != "=":
                pos = token.start + len(match[1])
                result.append(Token("word", match[1], token.start, pos))
                token = Token("word", match[2], pos, token.end)
            previous = result[-1]
            if (token.value.startswith(("<", ">")) and previous.kind == "word"
                    and previous.value.upper() not in OPERATORS and previous.value.upper() not in XOR_SUFFIXES
                    and previous.value.split(".")[-1].isidentifier()):
                result.append(Token("=", "=", token.start, token.start))
        result.append(token)
    return tuple(result)


def parse_words(source: str, *, allow_contexts: bool = False, retain_word_values: bool = False) -> WordCommand:
    from .value_expressions import read_expression

    tokens = command_tokens(source)
    if len(tokens) < 2:
        raise CommandSyntaxError("logiciel et action attendus", source, len(source), len(source))
    app = name_path(tokens[0], source)
    verb = name_path(tokens[1], source)
    if len(app) != 1 or tokens[0].end == tokens[1].start:
        raise CommandSyntaxError("logiciel et action séparés par un espace attendus", source, 0, tokens[1].end)
    arguments, index = [], 2
    nudenet = False
    previous_end = tokens[1].end
    while index < len(tokens):
        token = tokens[index]
        if token.start == previous_end:
            raise CommandSyntaxError("espace attendu avant le paramètre", source, token.start, token.end)
        path = name_path(token, source)
        if app[0].casefold() == "fauja" and path[0].casefold() == "nudenet":
            nudenet = True
        index += 1
        if index == len(tokens) or tokens[index].kind != "=":
            if allow_contexts:
                arguments.append(Argument(path, None, token.start, token.end))
                previous_end = token.end
                continue
            raise MissingCommandField(".".join(path), source, token.end, token.end,
                                      message="= attendu après le paramètre")
        index += 1
        if index == len(tokens):
            raise MissingCommandField(".".join(path), source, len(source), len(source), message="valeur attendue")
        if is_rule_condition(app[0], ".".join(verb), path):
            comparison, end = read_rule_comparison(tokens, index, source)
            if comparison is not None:
                previous_end = tokens[end - 1].end
                arguments.append(Argument(path, comparison, token.start, previous_end))
                index = end
                continue
        if nudenet and path[-1].upper() in _CLASS_WORDS:
            from .nudenet_classes import read_class_value

            value, index = read_class_value(tokens, index, source)
        elif (nudenet and path[-1].upper() in _INTERVAL_WORDS
              and tokens[index].kind == "word" and not _NUMBER.fullmatch(tokens[index].value)):
            value, index = tokens[index].value, index + 1
        elif app[0].casefold() == "fauja" and (expression := read_expression(tokens, index, source)):
            value, index = expression
        elif retain_word_values and tokens[index].kind == "word":
            value, index = tokens[index], index + 1
        else:
            value, index = read_value(tokens, index, source,
                                      extension_constants=(app[0].casefold() == "fauja"
                                                           and path[-1].upper() in _EXTENSION_WORDS))
        previous_end = tokens[index - 1].end
        arguments.append(Argument(path, value, token.start, previous_end))
    return WordCommand(app[0], ".".join(verb), tuple(arguments))


def is_word_form(source: str) -> bool:
    """Keep the dotted prototype grammar unambiguously separate."""
    parts = source.lstrip().split(maxsplit=1)
    return bool(parts and "." not in parts[0] and any(char.isspace() for char in source.lstrip()))
