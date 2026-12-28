# SPDX-License-Identifier: MPL-2.0
"""Typed value predicates shared by script, command and gallery filters."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import operator
import re

from .boolean_expression import BooleanParser, OPERATORS, XOR_SUFFIXES, operator_choices
from .command_words import Token, _NUMBER, boolean_value, lex_words, read_value

NUMBERS = {"INTEGER", "NUMBER", "TAILLE"}
ORDER = {">": operator.gt, "<": operator.lt, "<=": operator.le, ">=": operator.ge}
DATES = {"AVANT": "<", "PLUS_ANCIEN": "<", "BEFORE": "<", "OLDER": "<",
         "APRES": ">", "PLUS_RECENT": ">", "AFTER": ">", "NEWER": ">"}
FIELDS = {"TYPE": "FILEKIND", "NAME": "STRING", "EXT": "EXT", "FILENAME": "STRING",
          "FILEPATH": "FILEPATH", "SIZE": "TAILLE", "CREATED_AT": "DATE",
          "WIDTH": "INTEGER", "HEIGHT": "INTEGER", "PIXEL_COUNT": "INTEGER", "DURATION": "NUMBER"}
TEXT_OPS = {"STARTSWITH", "ENDSWITH", "CONTAINS", "MATCHES"}
NUMERIC_OPS = {"GREATER_THAN", "GREATER_OR_EQUAL", "LESS_THAN", "LESS_OR_EQUAL"}
EQUALITY = {"EQUALS", "NOT_EQUALS"}
_SEARCH = {"SEARCH", "IMAGE", "VIDEO", "DOCUMENT", "SELECT"}
_PART = re.compile(r"[()<>]|[^()<>]+")
_DATE = re.compile(r"\d{4}-\d\d-\d\d|\d\d/\d\d/\d{4}")


class ExpressionSource(str):
    """Undecoded command fragment. Quoted command strings never carry this marker."""


def selector_kind(name, value, *, quoted=False):
    if name == "FIELD":
        from .vocabulary import ATTRIBUTES, spellings

        field = str(value).strip().strip('"\'').split(".")[-1].upper()
        return next((kind for key, kind in FIELDS.items() if field in spellings(key, ATTRIBUTES)[0]), None)
    if name == "VALUE":
        if quoted:
            return "STRING"
        if type(value) is bool:
            return "BOOLEAN"
        if str(value).startswith("%"):
            return "ANY"
        return scalar_kind(str(value))
    return None


def criterion_type(verb, path, selector=None):
    """Only inputs with a subject to compare are predicates."""
    if verb.app != "fauja" or not path:
        return None
    operation = verb.based_on or verb.canonical
    last = path[-1]
    if (operation in {"REGEX", "SEARCH"} and "PATTERN" in path and last in TEXT_OPS - {"MATCHES"}):
        return "STRING"
    if operation == "RESEAU.FTP.LISTER" and last == "EXT":
        return "EXT"
    if operation == "SOFTHUB.LIST" and last == "FILTER":
        return "STRING"
    if operation in {"LIST_AUDIO_PHRASES", "LECTURE"} and last == "LISTER_PHRASES":
        return "STRING"
    if (operation in _SEARCH or operation == "IF") and len(path) >= 2 and path[-2] == "TEST":
        if last in EQUALITY | TEXT_OPS | NUMERIC_OPS:
            return selector
    if operation not in _SEARCH:
        return None
    if path[0] == "CODE":
        return "STRING" if last in {"NAME", "DOCSTRING", "ARG_TYPE", "RETURN_TYPE"} else None
    if len(path) == 1 and operation in {"IMAGE", "VIDEO", "DOCUMENT"} and last in {"EXT", "FILENAME", "FILEPATH"}:
        return FIELDS[last]
    if path[0] != "FILE" and "FIELDS" not in path:
        return None
    if last in EQUALITY | TEXT_OPS | NUMERIC_OPS and len(path) > 1:
        return FIELDS.get(path[-2])
    return FIELDS.get(last)


def compatible_child(kind, name):
    if kind == "ANY":
        return name in EQUALITY
    if name in NUMERIC_OPS:
        return kind in NUMBERS
    if name in TEXT_OPS:
        return kind not in NUMBERS and kind not in {"DATE", "BOOLEAN"}
    return True


def _key(word):
    return word.upper().replace("É", "E").replace("È", "E")


def _parts(tokens, index=0):
    """Yield the spelling, token and next original index, keeping quotes opaque."""
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token.kind == "[":
            while index < len(tokens) and tokens[index].kind != "]":
                index += 1
            index = min(index + 1, len(tokens))
            yield "[]", token, index
        elif token.kind != "word":
            yield "", token, index
        else:
            for match in _PART.finditer(token.value):
                word = match[0]
                start = token.start + match.start()
                end = start + len(word)
                if (word in "<>" and index < len(tokens) and tokens[index].kind == "="
                        and tokens[index].start == end):
                    word += "="
                    end += 1
                    index += 1
                yield _key(word), Token("word", word, start, end), index


def expression_end(tokens, index):
    """Stop before a subsequent Modux parameter even after an incomplete condition."""
    end = index
    operand = True
    previous = ""
    for key, token, after in _parts(tokens, index):
        suffix = (previous == "OU" and key in XOR_SUFFIXES
                  or previous == "PLUS" and key in {"ANCIEN", "RECENT"})
        if (token.kind not in {"word", "string", "["}
                or (after < len(tokens) and tokens[after].kind == "=" and key not in ORDER)
                or (not operand and key not in OPERATORS and key != ")")):
            break
        operand = key in OPERATORS or key in ORDER or key in DATES or key in {"(", "PLUS"} or suffix
        previous = key
        end = after
    return end


def read_expression(tokens, index, source):
    first = tokens[index]
    if first.kind not in {"word", "string", "["}:
        return None
    end = expression_end(tokens, index)
    if end <= index:
        return None
    if first.kind == "[" and tokens[end - 1].kind == "]" and all(t.kind != "]" for t in tokens[index:end - 1]):
        return None
    if end == index + 1 and not (first.kind == "word" and (
            first.value.startswith(("(", "<", ">")) or _key(first.value) in OPERATORS.keys() | DATES.keys()
            or _DATE.fullmatch(first.value))):
        return None
    return ExpressionSource(source[first.start:tokens[end - 1].end]), end


def quoted_expression(value):
    tokens = lex_words(value, partial=True)
    return (len(tokens) > 1 and tokens[0].closed and tokens[1].kind == "word"
            and _key(tokens[1].value) in OPERATORS)


def is_expression(value, quoted=False):
    if isinstance(value, ExpressionSource):
        return True
    if quoted or not isinstance(value, str):
        return False
    # A single script value may be free text or a path containing parentheses.
    if value.startswith(("(", "<", ">", "==")):
        return True
    words = value.split()
    if not words:
        return False
    first = _key(words[0])
    return (first in DATES or first == "PLUS" and len(words) > 1 and _key(words[1]) in {"ANCIEN", "RECENT"}
            or any(_key(word) in OPERATORS for word in words))


def _date(value):
    text = str(value)
    try:
        if _DATE.fullmatch(text):
            return datetime.strptime(text, "%d/%m/%Y").date() if "/" in text else date.fromisoformat(text)
        if re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?", text):
            return datetime.fromisoformat(text)
    except ValueError:
        pass
    raise ValueError(f"date invalide : {text} (AAAA-MM-JJ, JJ/MM/AAAA ou date et heure ISO locales)")


@dataclass(frozen=True, slots=True)
class Condition:
    op: str
    expected: object

    def select(self, rows, lookup):
        """Reuse a domain's existing selector once per term, retaining inventory order."""
        from functools import lru_cache

        @lru_cache(maxsize=None)
        def selected(term):
            return frozenset(lookup(term))

        def included(row, term):
            return row in selected(term)

        return tuple(row for row in rows if self.matches(row, included))

    def matches(self, actual, compare=operator.eq):
        if self.op == "ET":
            return all(child.matches(actual, compare) for child in self.expected)
        if self.op == "OU":
            return any(child.matches(actual, compare) for child in self.expected)
        if self.op == "XOR":
            return sum(child.matches(actual, compare) for child in self.expected) == 1
        if self.op == "SANS":
            return not self.expected[0].matches(actual, compare)
        expected = self.expected
        if isinstance(expected, date):
            actual = _date(actual)
            if type(expected) is date and isinstance(actual, datetime):
                actual = actual.date()
        elif isinstance(expected, Decimal):
            if type(actual) not in (int, float, Decimal):
                raise ValueError("comparaison numérique sur une valeur non numérique")
            actual = Decimal(str(actual))
            if not actual.is_finite():
                raise ValueError("comparaison numérique non finie")
        elif isinstance(expected, bool) and type(actual) is not bool:
            raise ValueError("comparaison booléenne incompatible")
        elif compare is operator.eq and type(expected) is str and not isinstance(actual, str):
            raise ValueError("comparaison textuelle incompatible")
        return ORDER[self.op](actual, expected) if self.op else compare(actual, expected)


def _group(op, children):
    return children[0] if len(children) == 1 and op != "SANS" else Condition(op, tuple(children))


def _literal(value, kind, quoted, op):
    if kind in NUMBERS:
        if quoted or not _NUMBER.fullmatch(value):
            raise ValueError("comparaison numérique invalide")
        try:
            value = Decimal(value)
        except ArithmeticError as error:
            raise ValueError("nombre hors limites") from error
        if not value.is_finite() or not -324 <= value.adjusted() <= 308:
            raise ValueError("nombre hors limites")
        if kind == "INTEGER" and value != value.to_integral_value():
            raise ValueError("entier attendu")
    elif kind == "DATE":
        value = _date(value)
    elif kind == "BOOLEAN":
        value = boolean_value(value)
        if quoted or value is None:
            raise ValueError("booléen attendu")
    elif kind == "EXT":
        value = value.lstrip(".").casefold()
    return Condition(op, value)


def _terms(source, kind, ordered):
    tokens = lex_words(source)
    parts = iter(_parts(tokens))
    for key, token, after in parts:
        if (key == "OU" and after < len(tokens) and tokens[after].kind == "word"
                and tokens[after].value.upper() in XOR_SUFFIXES):
            next(parts)
            yield "XOR"
            continue
        if key in OPERATORS or key in ("(", ")"):
            yield OPERATORS.get(key, key)
            continue
        if key == "PLUS":
            suffix, _, _ = next(parts, ("", None, None))
            key = "PLUS_" + suffix
            if key not in DATES:
                raise ValueError("PLUS RÉCENT ou PLUS ANCIEN attendu")
        op = ""
        if key in DATES or key in ORDER:
            compatible = kind == "DATE" if key in DATES else kind in NUMBERS
            if not ordered or not compatible:
                raise ValueError(f"opérateur {key} incompatible avec {kind}")
            op = DATES.get(key, key)
            key, token, after = next(parts, ("", None, None))
            if token is None or key in OPERATORS or key in ORDER or key in DATES or key in ("(", ")"):
                raise ValueError("valeur de comparaison attendue")
        if key == "[]" and kind == "EXT":
            fragment = source[token.start:]
            values, _ = read_value(lex_words(fragment), 0, fragment, extension_constants=True)
            if not values or not all(isinstance(item, str) for item in values):
                raise ValueError("liste d’extensions non vide attendue")
            yield _group("OU", [_literal(value, kind, True, "") for value in values])
        elif token.kind in {"word", "string"}:
            yield _literal(token.value, kind, token.kind == "string", op)
        else:
            raise ValueError("valeur attendue")


def scalar_kind(source):
    """Infer an untyped observation from the first literal, never from a quoted number."""
    for key, token, _ in _parts(lex_words(source, partial=True)):
        if key in OPERATORS or key == "(":
            continue
        if token.kind == "word":
            if key in ORDER or _NUMBER.fullmatch(token.value):
                return "NUMBER"
            if key in DATES or key == "PLUS":
                return "DATE"
            if boolean_value(key) is not None:
                return "BOOLEAN"
        break
    return "STRING"


def compile_value(value, kind, *, ordered=True, quoted=False):
    if kind == "ANY":
        kind = scalar_kind(value)
    if quoted or not isinstance(value, str) or not is_expression(value):
        return _literal(str(value), kind, quoted, "")
    return BooleanParser(_terms(value, kind, ordered), _group, kind, "valeur attendue").parse()


def continuations(prefix, kind, language, *, ordered):
    """Return only the editable fragment and choices valid at this grammar position."""
    parts = list(_parts(lex_words(prefix, partial=True)))
    fragment = ""
    if parts and not parts[-1][1].closed:
        return None
    if parts and not prefix[-1].isspace():
        key, token, _ = parts[-1]
        if token.kind != "word" or key == ")":
            return None
        if key != "(":
            fragment = token.value
            parts.pop()
    keys = [part[0] for part in parts]
    previous = keys[-1] if keys else "("
    depth = keys.count("(") - keys.count(")")
    suffix = len(keys) >= 2 and keys[-2] == "OU" and previous in XOR_SUFFIXES
    if previous == "PLUS" and kind == "DATE":
        choices = ("RECENT", "ANCIEN")
        operand = True
    elif previous in ORDER or previous in DATES or (len(keys) >= 2 and keys[-2] == "PLUS"
                                                   and previous in {"RECENT", "ANCIEN"}):
        return fragment, (), False, False
    elif previous in OPERATORS or previous == "(" or suffix:
        operand = True
        choices = () if OPERATORS.get(previous) == "SANS" else operator_choices(language, unary=True)
        if ordered and kind in NUMBERS:
            choices += tuple(ORDER)
        elif ordered and kind == "DATE":
            choices += (("BEFORE", "AFTER", "NEWER", "OLDER") if language == "EN" else
                        ("AVANT", "APRES", "PLUS_RECENT", "PLUS_ANCIEN"))
        if previous == "OU" and language != "EN":
            choices += XOR_SUFFIXES
    else:
        operand = False
        choices = operator_choices(language, fragment)
    return fragment, tuple(name for name in choices if name.startswith(_key(fragment))), operand, (
        not operand and depth == 0)
